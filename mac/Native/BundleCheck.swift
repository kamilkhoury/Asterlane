import AppKit
import CryptoKit
import WebKit

/// Exercises the packaged dashboard without a worker, application delegate or command bridge.
final class BundleCheck: NSObject, WKNavigationDelegate {
  private let view: WKWebView

  override init() {
    let config = WKWebViewConfiguration()
    config.websiteDataStore = .nonPersistent()
    view = WKWebView(frame: NSRect(x: 0, y: 0, width: 1350, height: 860), configuration: config)
    super.init()
    view.navigationDelegate = self
  }

  private static func fail(_ reason: String) -> Never {
    FileHandle.standardError.write(Data(("Self-test failed: " + reason + "\n").utf8))
    exit(1)
  }

  static func run() -> Never {
    guard let base = Bundle.main.resourceURL else { fail("Missing resources") }
    let helper = Bundle.main.bundleURL.appendingPathComponent("Contents/Helpers/Asterlane Sensors.app")
    guard let bundle = Bundle(url: helper), let executable = bundle.executableURL,
          let bytes = try? Data(contentsOf: executable),
          let pin = try? String(contentsOf: base.appendingPathComponent("sensors.sha256"), encoding: .utf8),
          SHA256.hash(data: bytes).map({ String(format: "%02x", $0) }).joined() + "\n" == pin
    else { fail("Sensor digest mismatch") }
    for key in ["CFBundleVersion", "CFBundleShortVersionString", "AsterlaneVersion"] {
      guard let expected = Bundle.main.infoDictionary?[key] as? String,
            !expected.isEmpty, bundle.infoDictionary?[key] as? String == expected
      else { fail("Sensor version mismatch") }
    }
    let runtime = Process()
    runtime.executableURL = base.appendingPathComponent("python/bin/python3.12")
    runtime.environment = ["PATH": "/usr/bin:/bin"]
    runtime.currentDirectoryURL = base
    runtime.arguments = ["-IBS", "-c", """
      import ast, ctypes, hashlib, os, sqlite3, ssl, sys
      from pathlib import Path
      assert sys.version_info[:3] == (3, 12, 16) and os.cpu_count() and os.cpu_count() > 0
      for required in ('pulse.py', 'index.html', 'LICENSE', 'THIRD_PARTY.md', 'python/lib/python3.12/LICENSE.txt'):
          assert Path(required).stat().st_size > 0
      for folder in ('.', 'asterlane_core', 'Transfer107'):
          for path in Path(folder).glob('*.py'):
              ast.parse(path.read_bytes(), filename=path.name)
      """]
    do { try runtime.run() } catch { fail("Cannot start bundled Python") }
    runtime.waitUntilExit()
    guard runtime.terminationStatus == 0 else { fail("Bundled Python check") }
    let app = NSApplication.shared
    app.setActivationPolicy(.prohibited)
    let check = BundleCheck()
    let file = base.appendingPathComponent("index.html")
    check.view.loadFileURL(file, allowingReadAccessTo: file)
    DispatchQueue.main.asyncAfter(deadline: .now() + 25) { fail("WebKit timeout") }
    withExtendedLifetime(check) { app.run() }
    fail("WebKit stopped")
  }

  func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
    view.evaluateJavaScript("""
      (() => {
        const views = Object.keys(pages);
        if (views.length !== 17 || typeof receive !== "function") return false;
        for (const id of views) {
          go(id);
          if (!document.getElementById(id)?.classList.contains("show") ||
              document.getElementById("nav" + id)?.getAttribute("aria-current") !== "page") return false;
        }
        go("overview");
        document.body.classList.add("mini");
        const tabs = [...document.querySelectorAll("#miniTabs button")];
        return tabs.length === 4 && tabs.every(t => t.textContent.trim() && t.getBoundingClientRect().height > 0);
      })()
      """) { result, error in
      guard error == nil, result as? Bool == true else { Self.fail("Dashboard navigation") }
      print("PASS bundled Python, sensor digest and version, 17 routes, 4 compact tab controls")
      exit(0)
    }
  }
}
