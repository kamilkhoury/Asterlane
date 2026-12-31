import AppKit
import CoreWLAN
import Darwin
import Foundation
import Network
import ServiceManagement
import UniformTypeIdentifiers
import WebKit

final class Asterlane: NSObject, NSApplicationDelegate, WKScriptMessageHandler,
  WKNavigationDelegate, NSWindowDelegate
{
  let status = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
  var win: NSWindow!, web: WKWebView!, proc: Process?, input: FileHandle?, timer: Timer?
  var ready = false, mini = false, exiting = false, held = false, alerted = false, latest: Data?,
    lastTick = Date.distantPast
  let liveCheck = LiveCheck()
  let shareReconnect = ShareReconnect()
  let radio10 = Radio10()
  let base = Bundle.main.resourceURL!
  let path94 = NWPathMonitor()
  let radio94 = NWPathMonitor(requiredInterfaceType: .wifi)
  var costs94 = [String: [String: Bool]]()
  func watch94(_ m: NWPathMonitor, _ key: String) {
    m.pathUpdateHandler = { [weak self] path in
      let sample = [
        "available": path.status == .satisfied, "expensive": path.isExpensive,
        "constrained": path.isConstrained, "wifi": path.usesInterfaceType(.wifi),
      ]
      DispatchQueue.main.async { self?.costs94[key] = sample }
    }
    m.start(queue: DispatchQueue(label: "local.asterlane." + key))
  }
  let composition = CompositionMonitor()
  var trialAck = 0, lastRedraw = Date.distantPast
  func windowDidChangeOcclusionState(_ notification: Notification) {
    if win?.occlusionState.contains(.visible) == true { refresh() }
  }
  func windowDidBecomeKey(_ notification: Notification) { refresh() }
  let alarms = Alarms()
  let recovery = RecoveryActions()
  let prefs = UserDefaults.standard
  var launched = Date(), lastRecovery = Date.distantPast
  var routingBusy = false
  var checkingPower = false
  var pending10: DispatchWorkItem?, rearranging10 = false, transition10 = false
  var bigFrame = NSRect.zero
  func loginTitle122() -> String {
    switch SMAppService.mainApp.status {
    case .enabled: return "Start Asterlane at Login ✓"
    case .requiresApproval: return "Approve Login in System Settings…"
    default: return "Start Asterlane at Login…"
    }
  }
  @objc func login122(_ item: NSMenuItem) {
    let service = SMAppService.mainApp
    do {
      if service.status == .requiresApproval {
        SMAppService.openSystemSettingsLoginItems()
      } else if service.status == .enabled {
        try service.unregister()
      } else if confirm(
        "Start at login?",
        "When local assistance is enabled, Asterlane can start the configured Qwen server for eligible requests.",
        "Register")
      {
        try service.register()
      }
    } catch { NSAlert(error: error).runModal() }
    item.title = loginTitle122()
  }
  func applicationDidFinishLaunching(_ note: Notification) {
    NSApp.servicesProvider = self
    let center = NSWorkspace.shared.notificationCenter
    for name in [
      NSWorkspace.sessionDidResignActiveNotification, NSWorkspace.screensDidSleepNotification,
    ] {
      center.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
        self?.send(["op": "sockets125", "value": "off"])
        self?.web.evaluateJavaScript("window.closeSockets125?.()")
      }
    }
    watch94(path94, "default")
    watch94(radio94, "wireless")
    recovery.confirm = { [weak self] title, body, action in
      self?.confirm(title, body, action) ?? false
    }
    recovery.notify = { [weak self] in self?.processFeedback("taskDetails", $0) }
    recovery.report = { [weak self] in self?.processFeedback("taskReport", $0) }
    alarms.inspect = { [weak self] in
      self?.openBig()
      self?.web.evaluateJavaScript("go('signals')")
    }
    let cfg = WKWebViewConfiguration()
    cfg.websiteDataStore = .nonPersistent()
    cfg.userContentController.add(self, name: "pulse")
    web = WKWebView(frame: .zero, configuration: cfg)
    web.navigationDelegate = self
    win = NSWindow(
      contentRect: NSMakeRect(0, 0, 1110, 765),
      styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false
    )
    win.title = "Asterlane"
    win.minSize = NSMakeSize(405, 410)
    win.contentView = web
    win.delegate = self
    win.isReleasedWhenClosed = false
    win.appearance = NSAppearance(named: .darkAqua)
    win.backgroundColor = NSColor(calibratedRed: 0.045, green: 0.078, blue: 0.105, alpha: 1)
    win.center()
    win.setFrameAutosaveName("AsterlaneMonitorV1")
    mini =
      prefs.object(forKey: "compact101") == nil
      ? win.frame.width < 600 : prefs.bool(forKey: "compact101")
    configure10()
    let f = base.appendingPathComponent("index.html")
    web.loadFileURL(f, allowingReadAccessTo: f)
    if let b = status.button {
      b.title = "Asterlane"
      b.imagePosition = .imageLeading
      b.image = liveBadge
      b.target = self
      b.action = #selector(click)
      b.sendAction(on: [.leftMouseUp, .rightMouseUp])
      b.font = NSFont.monospacedDigitSystemFont(ofSize: 12, weight: .medium)
    }
    NSApp.setActivationPolicy(.regular)
    let menu = NSMenu()
    let root = menu.addItem(withTitle: "Asterlane", action: nil, keyEquivalent: "")
    let actions = quick101()
    if let version = Bundle.main.infoDictionary?["AsterlaneVersion"] as? String,
       let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String {
      actions.insertItem(withTitle: "Asterlane \(version) · Build \(build)", action: nil, keyEquivalent: "", at: 0)
    }
    if CommandLine.arguments.contains("--enable-login122")
      && [.notRegistered, .notFound].contains(SMAppService.mainApp.status)
    {
      do { try SMAppService.mainApp.register() } catch {
        NSLog("Login registration failed %ld", (error as NSError).code)
      }
    }
    shareReconnect.start(actions)
    actions.addItem(withTitle: loginTitle122(), action: #selector(login122(_:)), keyEquivalent: "")
      .target = self
    actions.addItem(.separator())
    actions.addItem(
      withTitle: "Close Window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
    actions.addItem(
      withTitle: "Hide Asterlane", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
    actions.addItem(withTitle: "Quit Asterlane", action: #selector(quit), keyEquivalent: "q")
      .target = self
    root.submenu = actions
    let edit = menu.addItem(withTitle: "Edit", action: nil, keyEquivalent: "")
    let edits = NSMenu(title: "Edit")
    for (title, action, key) in [
      ("Undo", "undo:", "z"), ("Cut", "cut:", "x"), ("Copy", "copy:", "c"),
      ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a"),
    ] { edits.addItem(withTitle: title, action: NSSelectorFromString(action), keyEquivalent: key) }
    edit.submenu = edits
    NSApp.mainMenu = menu
    if CommandLine.arguments.contains("--restore-background") {
      restore10()
      win.orderFront(nil)
    } else if !CommandLine.arguments.contains("--hidden") { show() }
    startDiscovery14()
    timer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in self?.tick()
    }
    launch()
  }
  private func badge84(_ name: String) -> NSImage? {
    guard let image = NSImage(contentsOf: base.appendingPathComponent(name + ".png")) else {
      return nil
    }
    image.size = NSSize(width: 17, height: 17)
    image.isTemplate = true
    return image
  }
  lazy var liveBadge = badge84("MenuLive")
  private lazy var oldBadge = badge84("MenuStale")
  func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool
  {
    show()
    return true
  }
  func windowShouldClose(_ sender: NSWindow) -> Bool {
    sender.orderOut(nil)
    tick()
    return false
  }
  func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
    for key in ["side80", "overview80", "trace80"] {
      w.evaluateJavaScript("restore80('\(key)',\(prefs.integer(forKey:key)))")
    }
    applyTheme101(prefs.string(forKey: "appearance101") != "dark")
    ready = true
    refresh()
  }
  func webViewWebContentProcessDidTerminate(_ w: WKWebView) {
    ready = false
    w.reload()
  }
  func webView(
    _ w: WKWebView, decidePolicyFor a: WKNavigationAction,
    decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
  ) {
    let ok =
      a.request.url?.standardizedFileURL
      == base.appendingPathComponent("index.html").standardizedFileURL
    decisionHandler(ok ? .allow : .cancel)
  }
  func confirm(_ title: String, _ message: String, _ button: String) -> Bool {
    let a = NSAlert()
    a.messageText = title
    a.informativeText = message
    a.addButton(withTitle: button == "Cancel job" ? "Keep job" : "Cancel")
    a.addButton(withTitle: button)
    return a.runModal() == .alertSecondButtonReturn
  }
  @objc func quit() { NSApp.terminate(nil) }
  func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
    if recovery.busy { return .terminateCancel }
    if routingBusy
      && !confirm(
        "Active local inference", "Quitting interrupts requests routed through Asterlane.",
        "Quit anyway")
    {
      return .terminateCancel
    }
    if held
      && !confirm(
        "Keep Qwen paused?",
        "Quitting leaves the hold in place. Reopen Asterlane to resume the same processes.",
        "Quit and keep paused")
    {
      return .terminateCancel
    }
    return .terminateNow
  }
  func applicationWillTerminate(_ note: Notification) {
    exiting = true
    shareReconnect.stop()
    path94.cancel()
    radio94.cancel()
    recovery.restorePauses()
    timer?.invalidate()
    try? input?.close()
    proc?.terminate()
  }
  var browser90 = BrowserProgress90()
  func startDiscovery14() {
    browser90.start(extra: prefs.array(forKey: "downloadFolders14") as? [Data] ?? []) { [weak self] in
      self?.send(["op": "rescanFolders14"])
    }
  }
  func tick() {
    send(browser90.report())
    let names = ["Nominal", "Fair", "Serious", "Critical"]
    let n = ProcessInfo.processInfo.thermalState.rawValue
    let workspace = NSWorkspace.shared
    let apps = workspace.runningApplications.filter { $0.activationPolicy == .regular }.map {
      $0.processIdentifier
    }
    var wifi = [String: Any]()
    if let w = CWWiFiClient.shared().interface(), w.powerOn(), w.rssiValue() < 0 {
      wifi = [
        "signal": w.rssiValue(), "noise": w.noiseMeasurement(),
        "channel": w.wlanChannel()?.channelNumber ?? 0, "speed": w.transmitRate(),
        "name": w.interfaceName ?? "Wi-Fi",
      ]
    }
    wifi["paths94"] = costs94
    send([
      "op": "env",
      "drawing": [
        "ack": trialAck,
        "background": win.isVisible && win.occlusionState.contains(.visible) && !win.isKeyWindow
          && !win.isMiniaturized,
      ], "wifi": wifi, "front": workspace.frontmostApplication?.processIdentifier ?? 0,
      "apps": apps, "thermal": names.indices.contains(n) ? names[n] : "Unknown",
      "lowPower": ProcessInfo.processInfo.isLowPowerModeEnabled,
      "lowPowerAt": Int(Date().timeIntervalSince1970),
      "focus": NSWorkspace.shared.frontmostApplication?.localizedName ?? "Unknown",
      "visible": win.isVisible && !win.isMiniaturized,
    ])
    let age = Date().timeIntervalSince(max(lastTick, launched))
    if age > 18 {
      status.button?.image = oldBadge
      status.button?.title = "Asterlane · stale"
      status.button?.toolTip = "Live readings delayed. Priority readback unavailable."
    }
    if age > 60 && Date().timeIntervalSince(lastRecovery) > 180 && !routingBusy, let p = proc,
      p.isRunning
    {
      lastRecovery = Date()
      p.terminate()
    }
  }
  var scanning85 = false
  // Replace the receipt only after the complete private file is on disk.
  func recordReadiness(_ count: Int) {
    let folder = URL(fileURLWithPath: NSHomeDirectory() + "/Library/Application Support/Asterlane")
    let target = folder.appendingPathComponent("ui-ready.txt")
    let tmp = folder.appendingPathComponent(".ready-" + UUID().uuidString)
    let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "unknown"
    let receipt = "\(Date()) processes \(count) build \(build) pid \(getpid())"
    guard
      FileManager.default.createFile(
        atPath: tmp.path, contents: Data(receipt.utf8),
        attributes: [.posixPermissions: 0o600])
    else { return }
    if rename(tmp.path, target.path) != 0 { try? FileManager.default.removeItem(at: tmp) }
  }
  func refresh() {
    guard ready, let data = latest else { return }
    let pin = win.level == .floating ? "true" : "false"
    web.evaluateJavaScript("receive('\(data.base64EncodedString())',\(pin),\(mini))")
  }

}
signal(SIGPIPE, SIG_IGN)
if Array(CommandLine.arguments.dropFirst()) == ["--prefer-wired"] { exit(WiredPreference.run()) }
if let code = ShareProfile.command(Array(CommandLine.arguments.dropFirst())) { exit(code) }
if CommandLine.arguments.contains("--self-test") { BundleCheck.run() }
if CommandLine.arguments.contains("--radio-check") {
  Radio10.hardwareCheck()
}
// A second desktop must not restore the same worker queue or claim an active ledger.
if let identifier = Bundle.main.bundleIdentifier,
   NSRunningApplication.runningApplications(withBundleIdentifier: identifier).contains(where: {
     $0.processIdentifier != getpid() && !$0.isTerminated
   }) {
  FileHandle.standardError.write(Data("Another Asterlane desktop is already running.\n".utf8))
  exit(1)
}
let app = NSApplication.shared
let delegate = Asterlane()
app.delegate = delegate
app.run()
