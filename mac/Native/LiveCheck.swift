import AppKit
import WebKit

/// Optional one-frame diagnostics. No actions, persistent web storage or telemetry export.
final class LiveCheck: NSObject, WKNavigationDelegate {
  private var view: WKWebView?
  private var input: Data?
  private let verifyCommand = CommandLine.arguments.contains("--verify-command")
  private var pending = CommandLine.arguments.contains("--verify-views")

  func observe(_ frame: [String: Any], data: Data?, base: URL) {
    guard pending, let data, frame["processScanValid"] as? Bool == true,
          let history = frame["history130"] as? [String: Any],
          history["status"] as? String == "ready",
          let clock = frame["ts"] as? Double, abs(clock - Date().timeIntervalSince1970) <= 10
    else { return }
    if let wire = frame["historyWire"] as? [String: Any], wire["full"] as? Bool != true { return }
    if verifyCommand {
      guard let downloads = frame["downloads85"] as? [String: Any],
            let report = downloads["ledger14"] as? [String: Any],
            let commands = report["commands"] as? [[String: Any]],
            commands.contains(where: { $0["verified"] as? Bool == true }),
            let connections = frame["connections131"] as? [String: Any],
            let coverage = connections["coverage"] as? [String: Any],
            coverage["seconds"] is NSNumber,
            let status = connections["state"] as? String,
            ["observing", "partial"].contains(status)
      else { return }
    }
    pending = false
    let config = WKWebViewConfiguration()
    config.websiteDataStore = .nonPersistent()
    let page = WKWebView(frame: NSRect(x: 0, y: 0, width: 1440, height: 900), configuration: config)
    page.navigationDelegate = self
    input = data
    view = page
    let file = base.appendingPathComponent("index.html")
    page.loadFileURL(file, allowingReadAccessTo: file)
    DispatchQueue.main.asyncAfter(deadline: .now() + 45) { [weak self] in self?.finish(false) }
  }

  private func finish(_ passed: Bool) {
    guard let page = view else { return }
    page.stopLoading()
    page.navigationDelegate = nil
    view = nil
    input = nil
    let status = passed ? "passed" : "failed"
    if verifyCommand && passed {
      FileHandle.standardOutput.write(Data("Verified command visible in both palettes and inspector opened by ID. Network and Downloads comparison visible\n".utf8))
    }
    FileHandle.standardOutput.write(Data("Live view check \(status) · 16 views, 4 tabs, inspector, 2 themes\n".utf8))
  }

  func webView(_ page: WKWebView, didFinish navigation: WKNavigation!) {
    guard let input else { return }
    page.evaluateJavaScript("""
      (() => {
        const payload = '\(input.base64EncodedString())'
        const views = Object.keys(pages)
        if (views.length !== 16 || window.webkit?.messageHandlers?.pulse) return false
        for (const light of [true, false]) {
          theme101(light, false)
          receive(payload, false, false)
          if (!s.processScanValid || !s.history.length || !s.cost130) return false
          for (const key of views) {
            go(key)
            if (!$(key).classList.contains('show') || !$(key).getBoundingClientRect().height) return false
          }
          go('downloads')
          if (\(verifyCommand ? "true" : "false")) {
            for (const key of ['network', 'downloads']) {
              go(key)
              const panel = $(key).querySelector('.capture134')
              if (!panel?.getBoundingClientRect().height || !panel.innerText.includes('New TCP pairs')) return false
            }
            const item = s.downloads85?.ledger14?.commands?.find(row => row.verified && row.state === 'Exit 0')
            const button = [...$('commandRows133').children].find(b => b.dataset.key === item?.id)
            if (!item || !button?.getBoundingClientRect().height || !button.innerText.includes(item.name) ||
                !button.innerText.includes('Archive verified')) return false
            button.click()
            if (!$('connections131').open || $('trace131').hidden ||
                !$('traceLabel131').textContent.includes(item.name)) return false
            $('back131').click()
            $('connections131').close()
          }
          $('outbound131').click()
          if (!$('connections131').open || !$('coverage131').textContent) return false
          if (!$('query131').hidden && $('kind131').value !== 'review') return false
          $('connections131').close()
          go('overview')
          $('inspect130').click()
          const signals = $('grid153')
          const selector = $('peakKey130')
          if (!$('sample130').open || selector.options.length !== 8 ||
              signals.querySelectorAll('button[data-index]').length !== 8) return false
          // Each selection redraws the grid. Check the new button and its detail reading.
          const start = selector.selectedIndex
          for (let step = 1; step <= 8; step++) {
            const index = (start + step) % 8
            signals.children[index].click()
            const active = signals.querySelectorAll('button[aria-pressed="true"]')
            if (active.length !== 1 || active[0] !== signals.children[index] ||
                !active[0].getBoundingClientRect().height || selector.selectedIndex !== index ||
                $('metric153').textContent !== selector.options[index].text ||
                !$('reading153').textContent ||
                $('reading153').textContent !== active[0].querySelector('strong').textContent) return false
          }
          $('sample130').close()
          receive(payload, false, true)
          const tabs = [...document.querySelectorAll('#miniTabs button')]
          if (tabs.length !== 4) return false
          for (const b of tabs) {
            b.click()
            if (b.getAttribute('aria-pressed') !== 'true' || !$('miniBody').innerText.trim()) return false
          }
        }
        return true
      })()
      """) { [weak self] result, error in self?.finish(error == nil && result as? Bool == true) }
  }
}
