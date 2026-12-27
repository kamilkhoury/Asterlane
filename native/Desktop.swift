import AppKit
import UserNotifications
import WebKit

// Receive the capability only through the private launcher pipe.
func session(_ input: String) -> URL? {
    guard input.range(of: #"^http://127\.0\.0\.1:[1-9][0-9]{3,4}/#[A-Za-z0-9_-]{43}$"#,
                      options: .regularExpression) != nil,
          let url = URL(string: input), let port = url.port,
          (1024...65535).contains(port) else { return nil }
    return url
}

extension NSScreen {
    var displayKey: String? {
        let key = NSDeviceDescriptionKey("NSScreenNumber")
        guard let number = deviceDescription[key] as? NSNumber,
              let uuid = CGDisplayCreateUUIDFromDisplayID(number.uint32Value) else { return nil }
        return CFUUIDCreateString(nil, uuid.takeRetainedValue()) as String
    }
}

func fit(_ rect: NSRect, inside bounds: NSRect) -> NSRect {
    let width = min(bounds.width, rect.width)
    let height = min(bounds.height, rect.height)
    return NSRect(x: min(max(bounds.minX, rect.minX), bounds.maxX - width),
                  y: min(max(bounds.minY, rect.minY), bounds.maxY - height),
                  width: width, height: height)
}

@MainActor
final class Desktop: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, UNUserNotificationCenterDelegate {
    let testing = CommandLine.arguments.dropFirst().first == "--self-test"
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1120, height: 760),
                          styleMask: [.titled, .resizable, .miniaturizable, .closable],
                          backing: .buffered, defer: false)
    let page: WKWebView = {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        return WKWebView(frame: .zero, configuration: config)
    }()
    let menu = NSMenu()
    var status: NSStatusItem?
    var pin: NSMenuItem!
    var notify: NSMenuItem!
    var compact = false
    var requestedPort = 0
    var initialNavigation = true
    var launcher: DispatchSourceProcess?
    let started = ProcessInfo.processInfo.systemUptime
    var testStage = 0
    var lastStamp = ""
    var lastUpdate = ProcessInfo.processInfo.systemUptime
    var pending = false
    var announced = Set<String>()
    var target: String?
    var expanded = NSRect.zero

    private var collector: Process?
    private var lease: Pipe?

    func applicationDidFinishLaunching(_ note: Notification) {
        var info = stat()
        if fstat(STDIN_FILENO, &info) == 0, info.st_mode & S_IFMT == S_IFIFO {
            let parent = getppid()
            guard parent > 1 else { fail(); return }
            launcher = DispatchSource.makeProcessSource(identifier: parent, eventMask: .exit, queue: .main)
            launcher?.setEventHandler { [weak self] in self?.quit() }
            launcher?.resume()
            guard getppid() == parent else { fail(); return }
            receiveSession(.standardInput)
        } else {
            startCollector()
        }
    }

    private func startCollector() {
        guard let root = Bundle.main.resourceURL else { fail(); return }
        let process = Process(), input = Pipe(), output = Pipe()
        process.executableURL = root.appendingPathComponent("python/bin/python3.12")
        process.arguments = ["-IBS", root.appendingPathComponent("client/collector.py").path]
        process.currentDirectoryURL = root
        process.environment = ["PATH": "/usr/bin:/bin:/usr/sbin:/sbin"]
        process.standardInput = input
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        process.terminationHandler = { [weak self] _ in
            DispatchQueue.main.async {
                guard let self, self.collector != nil else { return }
                self.fail()
            }
        }
        do { try process.run() } catch { fail(); return }
        collector = process
        lease = input
        receiveSession(output.fileHandleForReading)
    }

    private func receiveSession(_ pipe: FileHandle) {
        // Each launcher sends a single atomic write. Reject partial and oversized messages.
        DispatchQueue.global(qos: .userInitiated).async {
            var descriptor = pollfd(fd: pipe.fileDescriptor, events: Int16(POLLIN), revents: 0)
            var line = ""
            if poll(&descriptor, 1, 10000) > 0 {
                // The embedded collector keeps stdout open throughout its lifetime.
                var bytes = [UInt8](repeating: 0, count: 128)
                let count = Darwin.read(pipe.fileDescriptor, &bytes, 128)
                if count > 0, bytes[count - 1] == 10 {
                    line = String(decoding: bytes.prefix(count - 1), as: UTF8.self)
                }
            }
            DispatchQueue.main.async { [line] in self.openSession(line) }
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        collector = nil
        try? lease?.fileHandleForWriting.close()
    }

    private func openSession(_ line: String) {
        guard let url = session(line), let port = url.port else { fail(); return }
        requestedPort = port
        window.title = "Asterlane"
        window.minSize = NSSize(width: 390, height: 440)
        window.isReleasedWhenClosed = false
        window.contentView = page
        window.center()
        window.delegate = self
        page.navigationDelegate = self
        configureMenu()
        if !testing {
            UNUserNotificationCenter.current().delegate = self
            target = UserDefaults.standard.string(forKey: "display")
            pin.state = target == nil ? .off : .on
            status?.menu?.item(at: 2)?.state = pin.state
            show()
        }
        page.load(URLRequest(url: url))
        Timer.scheduledTimer(timeInterval: testing ? 0.35 : 2, target: self,
                             selector: #selector(sample), userInfo: nil, repeats: true)
    }

    func configureMenu() {
        for (label, selector, key) in [
            ("Show Asterlane", #selector(show), "1"),
            ("Toggle Compact View", #selector(toggleCompact), "2"),
            ("Pin to This Display", #selector(togglePin), "p"),
            ("Warning Notifications", #selector(toggleNotifications), ""),
            ("Test Warning Notification", #selector(testWarning), ""),
            ("Quit Asterlane", #selector(quit), "q")
        ] {
            menu.addItem(withTitle: label, action: selector, keyEquivalent: key).target = self
        }
        pin = menu.item(at: 2)
        notify = menu.item(at: 3)
        guard !testing else { return }
        let bar = NSMenu()
        let item = NSMenuItem()
        item.submenu = menu
        bar.addItem(item)
        NSApp.mainMenu = bar
        status = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        status?.button?.title = "Asterlane"
        status?.menu = menu.copy() as? NSMenu
    }

    @objc func show() {
        restore()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc func quit() { NSApp.terminate(nil) }

    func fail() {
        collector = nil
        try? lease?.fileHandleForWriting.close()
        if !testing {
            let alert = NSAlert()
            alert.messageText = "Asterlane could not keep a local session open."
            let bundled = Bundle.main.url(forResource: "collector", withExtension: "py", subdirectory: "client")
            alert.informativeText = bundled == nil
                ? "This client requires the Python launcher. Follow the desktop setup guide or use the standalone build."
                : "Quit and reopen Asterlane. If this continues, verify the application bundle before rebuilding."
            alert.runModal()
        }
        FileHandle.standardError.write(Data("Desktop session could not start. Restart the launcher.\n".utf8))
        exit(1)
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        guard requestedPort > 0 else { return false }
        show()
        return true
    }

    // An absent pinned display must not be replaced by the temporary fallback.
    @objc func togglePin() {
        target = target == nil ? window.screen?.displayKey : nil
        pin.state = target == nil ? .off : .on
        status?.menu?.item(at: 2)?.state = pin.state
        if !testing {
            UserDefaults.standard.set(target, forKey: "display")
            remember()
        }
    }

    var frameKey: String { compact ? "compactFrame" : "mainFrame" }

    func remember() {
        guard !testing, !window.isMiniaturized, !window.styleMask.contains(.fullScreen),
              let screen = window.screen, let target, screen.displayKey == target else { return }
        let area = screen.visibleFrame
        let relative = window.frame.offsetBy(dx: -area.minX, dy: -area.minY)
        UserDefaults.standard.set(NSStringFromRect(relative), forKey: target + frameKey)
    }

    func restore() {
        guard !window.styleMask.contains(.fullScreen),
              let display = NSScreen.screens.first(where: { $0.displayKey == target && target != nil })
                  ?? window.screen ?? NSScreen.main else { return }
        let area = display.visibleFrame
        var rect = window.frame
        if let target, target == display.displayKey, !testing,
           let saved = UserDefaults.standard.string(forKey: target + frameKey) {
            let offset = NSRectFromString(saved)
            if offset.width >= 390 && offset.height >= 440 {
                rect = offset.offsetBy(dx: area.minX, dy: area.minY)
            }
        }
        let next = fit(rect, inside: area)
        if window.frame != next { window.setFrame(next, display: true) }
    }

    @objc func settle() {
        if NSEvent.pressedMouseButtons != 0 { schedule(); return }
        if window.screen?.displayKey == target { remember() } else { restore() }
    }

    func schedule() {
        NSObject.cancelPreviousPerformRequests(withTarget: self, selector: #selector(settle), object: nil)
        perform(#selector(settle), with: nil, afterDelay: 0.35)
    }

    func windowDidMove(_ note: Notification) { schedule() }
    func windowDidEndLiveResize(_ note: Notification) { schedule() }
    func windowDidExitFullScreen(_ note: Notification) { restore() }
    func applicationDidChangeScreenParameters(_ note: Notification) { restore() }

    @objc func toggleCompact() {
        if !testing { show() }
        page.evaluateJavaScript("document.getElementById('compact').click()")
    }

    func resize(_ small: Bool) {
        guard small != compact, !window.styleMask.contains(.fullScreen) else { return }
        remember()
        compact = small
        if small { expanded = window.frame }
        let rect = small ? NSRect(x: expanded.minX, y: expanded.maxY - 590, width: 440, height: 590) : expanded
        window.setFrame(rect, display: true)
        restore()
    }

    @objc func toggleNotifications() {
        guard !testing else { return }
        if notify.state == .on { enable(false); return }
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert]) { allowed, _ in
            DispatchQueue.main.async { self.enable(allowed) }
        }
    }

    func enable(_ value: Bool) {
        notify.state = value ? .on : .off
        status?.menu?.item(at: 3)?.state = notify.state
        announced.removeAll()
    }

    @objc func testWarning() {
        guard !testing else { return }
        guard notify.state == .on else {
            let alert = NSAlert()
            alert.messageText = "Enable Warning Notifications before testing delivery."
            alert.beginSheetModal(for: window)
            return
        }
        let message = UNMutableNotificationContent()
        message.title = "Asterlane · Test"
        message.body = "Notification test only. No incident was recorded."
        deliver(message, id: "warning-preview")
    }

    nonisolated func userNotificationCenter(_ center: UNUserNotificationCenter,
        willPresent notification: UNNotification,
        withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([.banner, .list])
    }

    func deliver(_ message: UNNotificationContent, id: String) {
        let request = UNNotificationRequest(identifier: id, content: message, trigger: nil)
        UNUserNotificationCenter.current().add(request) { [weak self] error in
            let label = error == nil ? "Warning Notifications" : "Warning Notifications · Request failed"
            DispatchQueue.main.async {
                self?.notify.title = label
                self?.status?.menu?.item(at: 3)?.title = label
            }
        }
    }

    func report(_ alarms: Set<String>) {
        guard notify.state == .on else { return }
        let fresh = alarms.subtracting(announced)
        announced = alarms
        guard !fresh.isEmpty else { return }
        let message = UNMutableNotificationContent()
        message.title = "Asterlane"
        message.body = "New resource warning. Open Signals to review."
        deliver(message, id: "resource-warning")
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard initialNavigation, action.targetFrame?.isMainFrame == true,
              let raw = action.request.url?.absoluteString, let url = session(raw),
              url.port == requestedPort else { decisionHandler(.cancel); return }
        initialNavigation = false
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                 withError error: Error) { fail() }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!,
                 withError error: Error) { fail() }
    func webView(_ webView: WKWebView,
                 didReceiveServerRedirectForProvisionalNavigation navigation: WKNavigation!) {
        webView.stopLoading()
        fail()
    }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { fail() }

    @objc func sample() {
        let now = ProcessInfo.processInfo.systemUptime
        if now - lastUpdate > 8 { status?.button?.title = "Asterlane · Stale" }
        if testing && now - started > 20 { fail(); return }
        guard !pending else { return }
        pending = true
        let script = """
        (() => ({
          state: document.getElementById('state')?.textContent,
          stamp: document.getElementById('stamp')?.textContent,
          cpu: document.querySelector('#resources b')?.textContent,
          compact: document.body?.classList.contains('compact'),
          alarms: Array.from(document.querySelectorAll('#alerts p:has(button)'), p => p.firstChild.textContent)
        }))()
        """
        page.evaluateJavaScript(script, in: nil, in: .defaultClient) { result in
            self.pending = false
            guard case .success(let object) = result, let values = object as? [String: Any],
                  let small = values["compact"] as? Bool, let state = values["state"] as? String else { return }
            self.resize(small)
            guard state == "Live", let stamp = values["stamp"] as? String,
                  let cpu = values["cpu"] as? String, let alarms = values["alarms"] as? [String] else {
                self.status?.button?.title = "Asterlane · " + state
                return
            }
            if self.lastStamp != stamp { self.lastStamp = stamp; self.lastUpdate = now }
            guard now - self.lastUpdate <= 8 else { return }
            self.status?.button?.title = "CPU " + cpu + (alarms.isEmpty ? "" : " · !")
            self.report(Set(alarms))
            if self.testing { self.verify() }
        }
    }

    func verify() {
        if testStage == 0 {
            guard let current = page.url, current.host == "127.0.0.1", current.fragment == nil,
                  current.port == requestedPort, menu.items.count == 6 else { fail(); return }
            precondition(session("http://localhost:2048/#" + String(repeating: "a", count: 43)) == nil)
            precondition(session("http://127.0.0.1:2048/redirect") == nil)
            precondition(session("http://127.0.0.1:99999/#" + String(repeating: "a", count: 43)) == nil)
            for screen in NSScreen.screens {
                let area = screen.visibleFrame
                precondition(screen.displayKey != nil && fit(area.insetBy(dx: -100, dy: -100), inside: area) == area)
            }
            precondition(window.screen != nil && !NSScreen.screens.isEmpty)
            togglePin()
            precondition(target != nil)
            togglePin()
            testStage = 1
            toggleCompact()
        } else if testStage == 1 && compact {
            testStage = 2
            toggleCompact()
        } else if testStage == 2 && !compact {
            print("PASS live dashboard, display geometry (\(NSScreen.screens.count)), pin toggle, compact round trip")
            quit()
        }
    }
}

@main
struct Launcher {
    @MainActor static func main() {
        let app = NSApplication.shared
        let desktop = Desktop()
        app.setActivationPolicy(desktop.testing ? .prohibited : .regular)
        app.delegate = desktop
        withExtendedLifetime(desktop) { app.run() }
    }
}
