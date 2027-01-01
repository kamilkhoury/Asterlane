import AppKit
import CoreWLAN
import Darwin
import Foundation
import Network
import ServiceManagement
import UniformTypeIdentifiers
import WebKit

extension Asterlane {
  func processFeedback(_ callback: String, _ values: [String: String]) {
    guard let json = try? JSONSerialization.data(withJSONObject: values) else { return }
    web.evaluateJavaScript(
      "\(callback)(JSON.parse(new TextDecoder().decode(Uint8Array.from(atob('\(json.base64EncodedString())'),c=>c.charCodeAt(0)))))"
    )
  }
  private func queueTarget(_ command: [String: String]) -> [String: Any]? {
    let id = command["value"] ?? ""
    let now = Date().timeIntervalSince1970
    guard win.isVisible && !mini, let observed = Double(command["observed"] ?? ""),
      (0...15).contains(now - observed), let revision = command["revision126"],
      revision.count == 32, revision.allSatisfy({ $0.isHexDigit })
    else { return nil }
    guard id.count == 16, id.allSatisfy({ $0.isHexDigit }), let data = latest,
      let state = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
      let stamp = state["ts"] as? Double,
      (0...15).contains(Date().timeIntervalSince1970 - stamp),
      let rows = state["queue"] as? [[String: Any]]
    else { return nil }
    let matches = rows.filter { $0["id"] as? String == id }
    guard matches.count == 1, let row = matches.first, let status = row["state"] as? String,
      ["Running", "Paused", "Queued", "Waiting", "Retry"].contains(status),
      row["revision126"] as? String == revision,
      let pin = row["pin"] as? Double
    else { return nil }
    let target: String
    switch command["op"] {
    case "pause" where status != "Paused": target = "Paused"
    case "continue" where status == "Paused": target = "Queued"
    case "pin": target = pin > now ? "Unpinned" : "Pinned"
    case "cancel": target = "Canceled"
    default: return nil
    }
    return command["desired"] == target ? row : nil
  }

  func userContentController(
    _ userContentController: WKUserContentController, didReceive message: WKScriptMessage
  ) {
    guard message.frameInfo.isMainFrame, let a = message.body as? [String: String], let op = a["op"]
    else { return }
    let v = a["value"] ?? ""
    switch op {
    case "side80", "overview80", "trace80":
      if let width = Int(v), (0...10000).contains(width) { prefs.set(width, forKey: op) }
    case "ready": if let n = Int(v) { recordReadiness(n) }
    case "gateway53", "mark53", "replay53": send(a)
    case "assetsQuery": send(a)
    case "assets":
      let panel = NSOpenPanel()
      panel.allowedContentTypes = [.json]
      panel.allowsMultipleSelection = false
      if panel.runModal() == .OK, let url = panel.url,
        confirm(
          "Replace site registry?",
          url.lastPathComponent
            + " will replace the local device registry after validation. Your source file is unchanged.",
          "Import registry")
      {
        send(["op": "assetsLoad", "value": url.path])
        web.evaluateJavaScript("$('source51').selectedIndex=4;$('search51').value='';choose51()")
      }
    case "deny":
      guard win.isVisible && !mini else { return }
      let picker = NSOpenPanel()
      picker.canChooseFiles = true
      picker.canChooseDirectories = false
      picker.allowsMultipleSelection = false
      picker.prompt = "Review executable"
      if picker.runModal() == .OK, let u = picker.url {
        let exe = (Bundle(url: u)?.executableURL ?? u).resolvingSymlinksInPath()
        if FileManager.default.isExecutableFile(atPath: exe.path)
          && confirm(
            "Block future supervised launches?",
            exe.path
              + "\nAsterlane’s command wrapper will deny this path and matching executable bytes. Existing processes and launches outside the wrapper are unaffected.",
            "Block in supervisor")
        {
          send(["op": "deny", "value": exe.path])
        }
      }
    case "allow":
      if win.isVisible && !mini, let key = Int(v), let data = latest,
        let state = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let security = state["security"] as? [String: Any],
        let rules = security["rules"] as? [[Any]],
        let row = rules.first(where: { ($0.first as? Int) == key }), row.count >= 3,
        let path = row[1] as? String, let digest = row[2] as? String,
        confirm("Remove this supervised launch rule?", path + "\nSHA-256 " + digest, "Remove rule")
      {
        send(a)
      }
    case "powerThreads143": inspectPowerThreads143(v)
    case "study":
      let parts = v.split(separator: "/")
      if win.isVisible && !mini && parts.count == 2, let pid = pid_t(parts[0]),
        let birth = UInt64(parts[1]),
        let target = TaskIdentity.read(pid), recovery.problem(pid, birth) == nil,
        confirm(
          "Check waits for " + target.title + " · PID " + String(pid) + "?",
          "Two brief stack samples may temporarily slow this process. Only wait categories are kept in the app. No automatic termination.",
          "Check waits"),
        TaskIdentity.read(pid) == target, recovery.problem(pid, birth) == nil
      {
        send(a)
      }
    case "recovery": if win.isVisible { recovery.handle(v) }
    case "toggle": toggle()
    case "appearance101":
      if ["light", "dark"].contains(v) {
        prefs.set(v, forKey: op)
        applyTheme101(v == "light")
      }
    case "pinWindow": changePin10()
    case "hide": win.orderOut(nil)
    case "quit": quit()
    case "outboundList": reviewOutbound(v)
    case "lookup119":
      guard win.isVisible, !win.isMiniaturized, !mini, win.occlusionState.contains(.visible),
        v.range(of: #"^[0-9]{1,16}/[A-Fa-f0-9:.]{2,45}$"#, options: .regularExpression) != nil,
        let peer = v.split(separator: "/").last
      else { return }
      let approved = confirm(
        "Look up the owner of " + String(peer) + "?",
        "This sends that IP address to your DNS resolver and a regional network registry. A registration identifies a network allocation and may belong to a hosting provider.",
        "Look up")
      send(["op": approved ? "lookup119" : "decline119", "value": v])
    case "sockets125":
      let enabled =
        v == "on" && win.isVisible && !win.isMiniaturized && !mini
        && win.occlusionState.contains(.visible)
      send(["op": op, "value": enabled ? "on" : "off"])
    case "network90":
      if let epoch = Int(v), epoch >= 0 { send(["op": "network90", "value": epoch]) }
    case "csv10":
      guard win.isVisible && !mini else { return }
      let panel = NSOpenPanel()
      panel.allowedContentTypes = [.commaSeparatedText]
      panel.allowsMultipleSelection = false
      panel.prompt = "Follow receiver export"
      if panel.runModal() == .OK, let url = panel.url {
        send(["op": "spectrum10", "value": url.path])
      }
    case "closeRF": send(["op": "spectrum10", "value": ""])
    case "radio10": if win.isVisible && !mini { radio10.start() }
    case "import10":
      guard win.isVisible && !mini else { return }
      let panel = NSOpenPanel()
      panel.allowedContentTypes = [.json]
      panel.allowsMultipleSelection = false
      panel.prompt = "Inspect profile"
      guard panel.runModal() == .OK, let url = panel.url,
        let size = try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize, size <= 65536,
        let data = try? Data(contentsOf: url),
        let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let name = obj["id"] as? String, let kind = obj["kind"] as? String
      else { return }
      let endpoint =
        kind == "node"
        ? "Private HTTPS at " + (obj["ip"] as? String ?? "?") + ":"
          + String(obj["port"] as? Int ?? 0)
        : kind == "serial"
          ? "Read serial at 115200. Opening can reset the board. Close other serial readers first. Port "
            + (obj["port"] as? String ?? "?")
          : kind == "mqtt"
            ? "Local MQTT ingestion on 127.0.0.1:" + String(obj["port"] as? Int ?? 0)
            : "Local export in Field10"
      let controls =
        (kind == "node" && obj["control"] as? Bool == true)
        ? "Individual indicator commands require confirmation." : "Read only."
      guard
        confirm(
          "Enroll " + name + "?",
          endpoint + "\n" + controls
            + " The profile and any credentials stay in your local Asterlane folder until removed. Only enroll profiles from a trusted sender.",
          "Enroll")
      else { return }
      send(["op": "import10", "value": data.base64EncodedString()])
    case "field10":
      let parts = v.components(separatedBy: "|")
      guard win.isVisible && !mini, parts.count == 3, let data = latest,
        let snap = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let field = snap["field10"] as? [String: Any],
        let rows = field["devices"] as? [[String: Any]],
        let row = rows.first(where: {
          $0["id"] as? String == parts[0] && $0["uid"] as? String == parts[1]
        })
      else { return }
      let action = parts[2]
      if action.hasPrefix("history:") || action.hasPrefix("ack:") {
        send(["op": op, "value": v])
        return
      }
      if action == "forget" {
        if confirm(
          "Disconnect " + parts[0] + "?",
          "Remove this profile and its saved credentials. Historical readings remain. Revoke remote access on the device separately.",
          "Disconnect")
        {
          send(["op": op, "value": v])
        }
      } else if action == "0" || action == "1", let level = row["indicator"] as? Int,
        String(level) == action, let ip = row["ip"] as? String,
        confirm(
          "Turn the indicator " + (level == 0 ? "on" : "off") + "?",
          parts[0] + " · " + ip
            + "\nAsterlane will compare the prior value and check the indicator state afterward.",
          "Apply")
      {
        send(["op": op, "value": v])
      }
    case "connect96":
      guard win.isVisible && !mini else { return }
      let dialog = NSAlert()
      dialog.messageText = "Connect Home Assistant"
      dialog.informativeText =
        "Enter your trusted local HTTPS address and a dedicated non-admin token. Never use an address based only on an advertisement. The token stays in this session. Asterlane reads entity states and asks before every light command."
      let box = NSView(frame: NSRect(x: 0, y: 0, width: 360, height: 64))
      let url = NSTextField(frame: NSRect(x: 0, y: 36, width: 360, height: 25))
      let token = NSSecureTextField(frame: NSRect(x: 0, y: 0, width: 360, height: 25))
      url.placeholderString = "https://hub.example.org:8123"
      token.placeholderString = "Home Assistant access token"
      box.addSubview(url)
      box.addSubview(token)
      url.nextKeyView = token
      dialog.accessoryView = box
      dialog.window.initialFirstResponder = url
      dialog.addButton(withTitle: "Cancel")
      dialog.addButton(withTitle: "Connect")
      if dialog.runModal() == .alertSecondButtonReturn {
        send(["op": op, "url": url.stringValue, "token": token.stringValue])
      }
      token.stringValue = ""
    case "forget96": if win.isVisible && !mini { send(["op": op]) }
    case "light96":
      let parts = v.components(separatedBy: "|")
      guard win.isVisible && !mini, parts.count == 4,
        parts[1].range(of: "^light[.][a-z0-9_]{1,128}$", options: .regularExpression) != nil,
        ["on", "off"].contains(parts[3]), let data = latest,
        let state = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let iot = state["devices96"] as? [String: Any], iot["online"] as? Bool == true,
        iot["session"] as? String == parts[0], let host = iot["host"] as? String
      else { return }
      if confirm(
        "Turn " + parts[3] + " " + parts[1] + "?",
        host
          + " · This changes real equipment. Check that the entity represents one intended light. The hub will be queried again before and after the command.",
        "Turn " + parts[3])
      {
        send(["op": op, "value": v])
      }
    case "connections131":
      guard v.utf8.count <= 1024,
            v == "close" || v == "local-stop" || (win.isVisible && !win.isMiniaturized &&
              win.occlusionState.contains(.visible)) else { return }
      send(["op": op, "value": v])
    case "history130":
      if v == "reset" { send(["op": op, "value": v]) }
    case "timeline88": send(["op": "timeline88"])
    case "permission121":
      let panes = [
        "files": "Privacy_FilesAndFolders", "bluetooth": "Privacy_Bluetooth",
        "network": "Privacy_LocalNetwork",
      ]
      if win.isVisible, let pane = panes[v],
        let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?" + pane)
      {
        NSWorkspace.shared.open(url)
      }
    case "ack121":
      if win.isVisible && v.count == 32 { send(["op": op, "value": v]) }
    case "policy121":
      guard win.isVisible else { return }
      let options = [
        "auto":
          "During a verified critical resource incident, defer new coordinated background jobs once for 60 seconds. Active work continues.",
        "test":
          "Send one diagnostic category to local Qwen when capacity permits within 150 seconds. This can load the model.",
        "read":
          "Local processes running as you can read redacted resource metrics and incident changes.",
        "guard":
          "Local processes running as you can also request a 60-second hold on new coordinated background jobs once per eligible critical incident.",
        "direct":
          "Send a critical incident category and severity to the configured local llama.cpp server for advice. It may load the local model. No commands are executed.",
      ]
      if ["off", "manual", "check", "observe"].contains(v)
        || (options[v] != nil && confirm(
          v == "test" ? "Run one inference test?" : "Change local assistance?",
          options[v] ?? "", v == "test" ? "Run one test" : "Enable"))
      {
        send(["op": op, "value": v])
      }
    case "band110":
      if win.isVisible && ["Auto", "Conserve", "Observe"].contains(v) {
        send(["op": op, "value": v])
      }
    case "pickFolder14", "clearFolders14":
      guard win.isVisible && !mini else { return }
      let key = "downloadFolders14"
      var saved = prefs.array(forKey: key) as? [Data] ?? []
      if op == "clearFolders14" {
        guard confirm("Stop watching extra folders?",
          "Remove all additional folder bookmarks. Downloads stays monitored. Files are unchanged.", "Remove bookmarks")
        else { return }
        prefs.removeObject(forKey: key)
      } else {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.canCreateDirectories = false
        panel.prompt = "Watch folder"
        panel.message = "Show direct file names and sizes locally for this folder. Keep the bookmark on this Mac. No file contents are read by discovery."
        guard panel.runModal() == .OK, let url = panel.url else { return }
        guard saved.count < 4, browser90.canAdd(url),
          let data = try? url.bookmarkData(options: .minimalBookmark, includingResourceValuesForKeys: nil, relativeTo: nil)
        else {
          let alert = NSAlert()
          alert.messageText = "Select a new local folder. Up to four additional folders are supported."
          alert.runModal()
          return
        }
        saved.append(data)
        prefs.set(saved, forKey: key)
      }
      startDiscovery14()
      send(browser90.report())
      send(["op": "rescanFolders14"])
    case "resume120":
      guard win.isVisible && !mini else { return }
      browser90.resume120(v) { name in
        self.confirm(
          "Resume this paused transfer?",
          name + " · Ask the owning app to continue. Confirm this was not deliberately paused.",
          "Resume")
      }
    case "powerDiagnostic":
      if v.isEmpty { inspectComponentPower() }
    case "batterySettings":
      if win.isVisible && !win.isMiniaturized,
        let url = URL(string: "x-apple.systempreferences:com.apple.Battery-Settings.extension")
      {
        NSWorkspace.shared.open(url)
      }
    case "updates120":
      if win.isVisible && !mini,
        let u = URL(
          string: "x-apple.systempreferences:com.apple.Software-Update-Settings.extension")
      {
        NSWorkspace.shared.open(u)
      }
    case "link110":
      guard win.isVisible && !mini else { return }
      let dialog = NSAlert()
      dialog.messageText = "Download a public HTTPS link"
      dialog.informativeText =
        "Use a direct URL without tokens. For a publisher checksum use the Terminal tool."
      let input = NSTextField(frame: NSRect(x: 0, y: 0, width: 420, height: 26))
      dialog.accessoryView = input
      dialog.window.initialFirstResponder = input
      dialog.addButton(withTitle: "Choose destination")
      dialog.addButton(withTitle: "Cancel")
      if dialog.runModal() == .alertFirstButtonReturn { save110(input.stringValue) }
    case "files111":
      guard win.isVisible && !mini else { return }
      let panel = NSOpenPanel()
      panel.canChooseFiles = true
      panel.canChooseDirectories = false
      panel.allowsMultipleSelection = true
      panel.prompt = "Select files"
      panel.message = "Select up to 12 regular files for verified copy"
      if panel.runModal() == .OK && !queueFiles111(panel.urls) {
        let a = NSAlert()
        a.messageText = "Select 1 to 12 regular files."
        a.runModal()
      }
    case "remember136", "destination136":
      guard message.webView === web,
        message.frameInfo.request.url?.standardizedFileURL == base.appendingPathComponent("index.html").standardizedFileURL
      else { return }
      destinationCommand136(op, v)
    case "tools110":
      if let r = Bundle.main.resourceURL {
        NSWorkspace.shared.activateFileViewerSelecting([
          r.appendingPathComponent("Transfer107/Asterlane.command")
        ])
      }
    case "sensors14":
      if win.isVisible && (v == "on" || v == "off") { send(["op": op, "value": v]) }
    case "refresh106": if win.isVisible { send(["op": op]) }
    case "desk105":
      if v == "close" || (v == "open" && win.isVisible && !mini) { send(["op": op, "value": v]) }
    case "resolve105":
      guard win.isVisible && !mini, v.utf8.count < 40000, let data = v.data(using: .utf8),
        let request = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let action = request["action"] as? String, let ids = request["ids"] as? [String],
        (1...500).contains(ids.count), Set(ids).count == ids.count,
        ids.allSatisfy({ $0.count == 64 && $0.allSatisfy({ $0.isHexDigit }) }),
        let verb = [
          "deleteConfirmed": "Confirm intentional deletion", "acknowledge": "Acknowledge change",
          "reopen": "Reopen review",
        ][action]
      else { return }
      if confirm(
        verb + " for " + String(ids.count) + (ids.count == 1 ? " notice?" : " notices?"),
        "This adds a signed journal entry. Original fingerprints and copy restrictions stay in place. No files will be deleted or modified.",
        verb)
      {
        send(["op": op, "value": v])
      }
    case "verifyNotice86":
      if win.isVisible && !mini { send(["op": op]) }
    case "audit86":
      if win.isVisible
        && confirm(
          "Schedule another full check?",
          "Re-read recorded downloads and weights. Large libraries can take days. Existing baselines are retained.",
          "Schedule check")
      {
        send(["op": "audit86"])
      }
    case "record85", "compare85": receipt85(op == "compare85")
    case "folder", "file":
      let panel = NSOpenPanel()
      panel.canChooseDirectories = op == "folder"
      panel.canChooseFiles = op == "file"
      panel.allowsMultipleSelection = true
      panel.prompt = op == "file" ? "Queue SHA-256" : "Queue scan"
      if panel.runModal() == .OK { for u in panel.urls { send(["op": "add", "value": u.path]) } }
    case "hold":
      if confirm(
        "Pause local inference?",
        "Suspends only the local Qwen router and worker. Active requests may time out. Memory remains allocated. Recovery will be held until you resume from Asterlane.",
        "Pause Qwen")
      {
        send(a)
      }
    case "resume":
      if confirm(
        "Resume local inference?",
        "Only processes held by Asterlane with matching start times can be resumed. Restore the guard and allow incoming work.",
        "Resume Qwen")
      {
        send(a)
      }
    case "recheck85":
      if v.range(of: "^[0-9a-f]{16}$", options: .regularExpression) != nil
        && confirm(
          "Retry read-only check?",
          "Run the original check for job " + v
            + " again. This reads its source and uses disk bandwidth. Copy and backup jobs are excluded.",
          "Retry check")
      {
        send(a)
      }
    case "mode":
      if v == "Observe"
        || confirm(
          "Enable adaptive scheduling for this session?",
          "Only scans and hash checks you queue in Asterlane can be slowed, deferred or resumed. Manual pauses stay in place. System scheduling is managed separately.",
          "Enable for this session")
      {
        send(a)
      }
    case "testAlarm": alarms.test(sound: v == "sound")
    case "copy", "duplicates", "snapshot", "database":
      let source = NSOpenPanel()
      source.canChooseDirectories = op == "duplicates"
      source.canChooseFiles = op != "duplicates"
      source.allowsMultipleSelection = false
      source.prompt = op == "duplicates" ? "Check duplicates" : "Choose source"
      guard source.runModal() == .OK, let u = source.url else { return }
      if op == "duplicates" {
        send(["op": "enqueue", "kind": "Duplicates", "value": u.path])
        return
      }
      let dest = NSOpenPanel()
      dest.canChooseDirectories = true
      dest.canChooseFiles = false
      dest.canCreateDirectories = true
      dest.prompt = "Choose destination"
      if dest.runModal() == .OK, let target = dest.url {
        let kind = op == "copy" ? "Verified copy" : op == "database" ? "SQLite backup" : "Snapshot"
        send(["op": "enqueue", "kind": kind, "value": u.path, "dest": target.path])
      }
    case "router":
      if v == "off"
        || confirm(
          "Start the local queue?",
          "Listen on 127.0.0.1 port 11449 for authenticated chat clients. Existing clients keep their current endpoint. The queue ends on app exit or collector restart.",
          "Start local queue")
      {
        send(a)
      }
    case "waveControl":
      guard win.isVisible, !mini, let action = a["action"],
        ["pause", "resume", "stop"].contains(action),
        let revision = a["revision"], !revision.isEmpty,
        let observed = Double(a["observed"] ?? ""),
        (0...15).contains(Date().timeIntervalSince1970 - observed),
        let data = latest, let frame = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let ts = frame["ts"] as? Double, (0...15).contains(Date().timeIntervalSince1970 - ts),
        let waves = frame["waves"] as? [String: Any], waves["available"] as? Bool == true,
        let rows = waves["jobs"] as? [[String: Any]],
        rows.contains(where: { $0["job"] as? String == v && $0["revision"] as? String == revision })
      else { return }
      if action == "stop" && !confirm("Stop batch \(v.prefix(10))?",
        "The current wave may finish. Verified output stays on disk. This job cannot resume after stopping.",
        "Stop batch") { return }
      send(a)
    case "pause", "continue", "pin", "cancel":
      func reject(_ message: String) {
        processFeedback("queueFeedback126", ["revision126": a["revision126"] ?? "", "message": message])
      }
      guard let job = queueTarget(a) else {
        reject("Queue target expired · review the latest state")
        return
      }
      if op == "cancel" {
        let kind = job["kind"] as? String ?? "Task"
        let name = job["name"] as? String ?? "Unnamed"
        let progress = (job["size"] as? NSNumber).map { "\($0) bytes processed" } ?? "Progress unavailable"
        guard confirm("Cancel this queue entry?",
          "\(kind) · \(name)\nID \(v) · \(progress)\n\nThis ends the selected job. Originals and any retained partial copies stay in place. Queue a new task to start again.",
          "Cancel job") else {
          reject("Cancellation withdrawn")
          return
        }
        guard queueTarget(a) != nil else {
          reject("Cancellation expired · review the latest state")
          return
        }
      }
      send(a)
    case "finishQueue", "signature", "target", "advice", "profile", "thresholds", "govern",
      "protect", "prefer", "range":
      send(a)
    case "importPeer":
      let panel = NSOpenPanel()
      panel.allowsMultipleSelection = true
      panel.allowedContentTypes = [.json]
      if panel.runModal() == .OK {
        for url in panel.urls.prefix(20) {
          if let size = try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize, size < 2_000_000,
            let data = try? Data(contentsOf: url)
          {
            web.evaluateJavaScript(
              "peer(new TextDecoder().decode(Uint8Array.from(atob('" + data.base64EncodedString()
                + "'),c=>c.charCodeAt(0))))")
          }
        }
      }
    case "export":
      if let data = latest,
        var d = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
      {
        // Explicit summary schema. New collectors are private by default.
        let summaryKeys: Set<String> = [
          "ts", "cpu", "gpu", "ram", "cores", "gpuCount", "thermal", "pressure",
        ]
        var allowed = d.filter {
          summaryKeys.contains($0.key) && ($0.value is NSNumber || $0.value is String)
        }
        if let disk = d["local"] as? [NSNumber], disk.count == 2 { allowed["local"] = disk }
        if let power = d["power"] as? [String: Any], let level = power["level"] as? NSNumber {
          allowed["power"] = ["level": level]
        }
        d = allowed
        let p = NSSavePanel()
        p.nameFieldStringValue = "Asterlane-summary.json"
        if p.runModal() == .OK, let u = p.url {
          do {
            try JSONSerialization.data(withJSONObject: d, options: [.prettyPrinted, .sortedKeys])
              .write(to: u, options: .atomic)
          } catch { NSAlert(error: error).runModal() }
        }
      }
    default: break
    }
  }
}
