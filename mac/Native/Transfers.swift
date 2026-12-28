import AppKit
import CoreWLAN
import Darwin
import Foundation
import Network
import ServiceManagement
import UniformTypeIdentifiers
import WebKit

extension Asterlane {
  @objc func link110(
    _ pb: NSPasteboard, userData: String?, error: AutoreleasingUnsafeMutablePointer<NSString?>
  ) {
    save110(pb.string(forType: .URL) ?? pb.string(forType: .string) ?? "")
  }
  func save110(_ text: String) {
    guard let u = URL(string: text.trimmingCharacters(in: .whitespacesAndNewlines)),
      u.scheme?.lowercased() == "https", let host = u.host, u.user == nil, u.password == nil
    else {
      let a = NSAlert()
      a.messageText = "Choose a public HTTPS link without credentials."
      a.runModal()
      return
    }
    let panel = NSSavePanel()
    panel.message =
      "Public download from " + host
      + " · No browser cookies. Records a local SHA-256 only. Choose a new file."
    let restart = NSButton(
      checkboxWithTitle: "Save public URL and destination locally for automatic restart",
      target: nil, action: nil)
    restart.state = .off
    restart.isEnabled = u.query == nil && u.fragment == nil && u.absoluteString.utf8.count <= 4096
    restart.toolTip =
      "Public links only. Never save private links or tokens. Resume requires a strong server validator."
    restart.sizeToFit()
    panel.accessoryView = restart
    panel.nameFieldStringValue = u.lastPathComponent.isEmpty ? "download" : u.lastPathComponent
    guard panel.runModal() == .OK, let dest = panel.url else { return }
    if FileManager.default.fileExists(atPath: dest.path) {
      let a = NSAlert()
      a.messageText = "File already exists. Nothing was replaced."
      a.runModal()
      return
    }
    send([
      "op": "web110", "value": u.absoluteString, "dest": dest.path,
      "restart113": restart.state == .on,
    ])
  }
  @objc func files110(
    _ pb: NSPasteboard, userData: String?, error: AutoreleasingUnsafeMutablePointer<NSString?>
  ) {
    let items =
      pb.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL]
      ?? []
    let names =
      pb.propertyList(forType: NSPasteboard.PasteboardType("NSFilenamesPboardType")) as? [String]
      ?? []
    if !queueFiles111(items.isEmpty ? names.map { URL(fileURLWithPath: $0) } : items) {
      error.pointee = "Select 1 to 12 regular files." as NSString
    }
  }
  func queueFiles111(_ urls: [URL]) -> Bool {
    guard (1...12).contains(urls.count),
      urls.allSatisfy({ u in
        guard u.isFileURL else { return false }
        guard let attrs = try? FileManager.default.attributesOfItem(atPath: u.path) else {
          return false
        }
        return attrs[.type] as? FileAttributeType == .typeRegular
      })
    else { return false }
    let dest = NSOpenPanel()
    dest.canChooseFiles = false
    dest.canChooseDirectories = true
    dest.prompt = "Queue verified copies"
    dest.message = "Copy and verify \(urls.count) files"
    if dest.runModal() == .OK, let target = dest.url {
      for u in urls {
        send(["op": "enqueue", "kind": "Verified copy", "value": u.path, "dest": target.path])
      }
    }
    return true
  }
  func receipt85(_ verify: Bool) {
    guard win.isVisible && !scanning85 else { return }
    scanning85 = true
    let picker = NSOpenPanel()
    picker.canChooseDirectories = true
    picker.canChooseFiles = true
    picker.prompt = verify ? "Choose content to recheck" : "Choose completed download"
    guard picker.runModal() == .OK, let url = picker.url else {
      scanning85 = false
      return
    }
    let dialog = NSAlert()
    let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 490, height: 26))
    dialog.messageText =
      verify ? "Enter the independently saved receipt ID" : "Record current content?"
    dialog.informativeText =
      "Reads all selected files, including hidden files. Network or cloud files may be downloaded. Allow time for large weights. Keep Asterlane open."
    if verify {
      dialog.accessoryView = field
      dialog.window.initialFirstResponder = field
    }
    dialog.addButton(withTitle: "Cancel")
    dialog.addButton(withTitle: verify ? "Compare" : "Record")
    let ok = dialog.runModal() == .alertSecondButtonReturn
    let pin = field.stringValue.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    guard ok && (!verify || (pin.count == 64 && pin.allSatisfy({ $0.isHexDigit }))) else {
      scanning85 = false
      if ok {
        let a = NSAlert()
        a.messageText = "Expected a 64-character hexadecimal ID"
        a.runModal()
      }
      return
    }
    let py = base.appendingPathComponent("python/bin/python3.12")
    let script = base.appendingPathComponent("integrity85.py")
    web.evaluateJavaScript("status85(true)")
    DispatchQueue.global(qos: .utility).async {
      let task = Process()
      let output = Pipe()
      let input = Pipe()
      task.executableURL = py
      task.arguments = ["-IB", script.path, url.path]
      task.standardOutput = output
      task.standardInput = input
      var message = "INCOMPLETE · Receipt worker unavailable"
      do {
        try task.run()
        try input.fileHandleForWriting.write(contentsOf: Data((pin + "\n").utf8))
        try input.fileHandleForWriting.close()
        let data = output.fileHandleForReading.readDataToEndOfFile()
        task.waitUntilExit()
        if let text = String(data: data, encoding: .utf8),
          !text.isEmpty && task.terminationStatus == 0 || text.hasPrefix("INCOMPLETE")
        {
          message = text
        }
      } catch {}
      let result = message
      DispatchQueue.main.async {
        self.scanning85 = false
        self.web.evaluateJavaScript("status85(false)")
        let a = NSAlert()
        a.messageText = url.lastPathComponent
        a.informativeText = result
        if result.hasPrefix("RECORDED") {
          field.stringValue = String(result.split(separator: "\n").last ?? "")
          field.isEditable = false
          field.isSelectable = true
          field.font = NSFont.monospacedSystemFont(ofSize: 11, weight: .regular)
          a.accessoryView = field
        }
        a.runModal()
      }
    }
  }

}
