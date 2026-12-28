import AppKit

extension Asterlane {
  private func outboundNotice(_ title: String, _ detail: String) {
    let note = NSAlert()
    note.messageText = title
    note.informativeText = detail
    note.runModal()
  }

  // LuLu reads one address per line from a file selected by its user.
  // Only local readback is observable here. The filter may be disabled or use another profile.
  func reviewOutbound(_ requested: String) {
    guard win.isVisible, !win.isMiniaturized, win.occlusionState.contains(.visible),
      NSApp.modalWindow == nil, requested.utf8.count <= 45 else { return }
    let store = OutboundList(directory: URL.applicationSupportDirectory.appendingPathComponent("Asterlane"))
    let scope = "All apps and ports on this Mac. New outbound connections only. Existing sessions may continue."
    let setup = "In LuLu → Settings → Lists, select LuLu-Block.txt as the active profile’s Block List. Preserve any existing list. Filter status unverified."
    do {
      let prior = try store.read()
      let saved = prior ?? []
      let observations = OutboundPeer.observed(latest)
      let options = NSPopUpButton(frame: NSRect(x: 0, y: 0, width: 404, height: 30), pullsDown: false)
      options.setAccessibilityLabel("LuLu destination and action")
      options.addItem(withTitle: "Choose a destination…")
      var additions = [OutboundPeer]()
      var known = Set(saved)
      for row in observations where known.insert(row.ip).inserted {
        additions.append(row)
        let title = row.task.title.unicodeScalars.filter { !CharacterSet.controlCharacters.contains($0) }
        options.addItem(withTitle: "Block  " + row.ip + "   ·   " + String(String(title).prefix(32)))
      }
      for ip in saved { options.addItem(withTitle: "Remove  " + ip) }
      let match = (additions.map(\.ip) + saved).firstIndex(of: requested)
      if let i = match { options.selectItem(at: i + 1) }
      let alert = NSAlert()
      alert.messageText = "LuLu   ·   Outbound destinations"
      let summary = "\(additions.count) recent public IPs   ·   \(saved.count) on this list"
      let hint = !requested.isEmpty && match == nil
        ? "Selected IP unavailable. It needs a recent public connection from an identifiable local process."
        : "Choose a public IP to add, or remove a saved entry."
      alert.informativeText = [summary, hint, scope, setup].joined(separator: "\n\n")
      alert.accessoryView = options
      alert.addButton(withTitle: "Close")
      alert.addButton(withTitle: "Review")
      alert.addButton(withTitle: prior == nil ? "Prepare list" : "Show in Finder")
      alert.window.initialFirstResponder = options
      let choice = alert.runModal()
      if choice == .alertThirdButtonReturn {
        if prior == nil { try store.save([], expected: nil) }
        NSWorkspace.shared.activateFileViewerSelecting([store.url])
        return
      }
      guard choice == .alertSecondButtonReturn else { return }
      let n = options.indexOfSelectedItem - 1
      guard n >= 0 else {
        outboundNotice("No destination selected", "Nothing changed. Select an observed public IP or a saved entry.")
        return
      }
      if n < additions.count {
        let row = additions[n]
        let preview = "Observed with PID \(row.task.pid). This shared destination may also serve downloads, remote work and other apps.\n\n" + scope + "\n\nThe entry persists until removed. " + setup
        guard confirm("Add \(row.ip) to the LuLu block list?", preview, "Add address") else { return }
        guard win.isVisible, !win.isMiniaturized, OutboundPeer.observed(latest).contains(row) else {
          outboundNotice("Connection changed", "Nothing saved. Reopen LuLu controls for a fresh observation.")
          return
        }
        try store.save(saved + [row.ip], expected: prior)
        outboundNotice("Saved \(row.ip) to the list", "File verified. Enforcement unverified. " + setup + "\n\nTo undo, choose LuLu → Remove for this address.")
      } else {
        let ip = saved[n - additions.count]
        guard confirm("Remove \(ip) from the LuLu list?", "This removes the entry for all apps and ports. Other firewall rules still apply.", "Remove address") else { return }
        try store.save(saved.filter { $0 != ip }, expected: prior)
        outboundNotice("Removed \(ip) from the list", "File verified. Network access remains unconfirmed.")
      }
    } catch {
      outboundNotice("Unable to verify the LuLu list", "The file may have changed or its permissions or format may be unsafe. Inspect LuLu-Block.txt before trying again. No filter result is confirmed.")
    }
  }
}
