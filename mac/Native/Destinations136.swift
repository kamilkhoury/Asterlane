import AppKit
import Darwin

/// Only the receipt ID crosses the dashboard command boundary.
struct DestinationRequest136: Equatable {
  let id: String
  let model: String?
  let drive: String
  let revision: String

  static func hex(_ text: String, _ length: Int) -> Bool {
    text.utf8.count == length && text.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
  }

  static func history(_ frame: Data?, now: Double) -> [[String: Any]]? {
    guard let frame, let state = try? JSONSerialization.jsonObject(with: frame) as? [String: Any],
      let stamp = state["ts"] as? Double, (0...15).contains(now - stamp),
      let downloads = state["downloads85"] as? [String: Any],
      let ledger = downloads["ledger14"] as? [String: Any],
      let sampled = ledger["ts"] as? Double, (0...15).contains(now - sampled),
      let rows = ledger["history"] as? [[String: Any]], rows.count <= 256
    else { return nil }
    return rows
  }

  init?(_ id: String, rows: [[String: Any]]) {
    guard Self.hex(id, 32) else { return nil }
    let hits = rows.filter { $0["id"] as? String == id }
    guard hits.count == 1, let row = hits.first, let allowed = row["location136"] as? NSNumber,
      CFGetTypeID(allowed) == CFBooleanGetTypeID(), allowed.boolValue,
      let source = row["source"] as? String
    else { return nil }
    self.id = id
    if source == "Model worker" {
      guard let key = row["modelKey136"] as? String, !key.isEmpty, key.utf8.count <= 255,
        !key.hasPrefix("."), key.rangeOfCharacter(from: .controlCharacters) == nil,
        !key.contains("/"), !key.contains("\\"), !key.contains(":"),
        let drive = row["drive136"] as? String, ["Drive 1", "Drive 2"].contains(drive),
        let sha = row["modelRevision136"] as? String, Self.hex(sha, 40) || Self.hex(sha, 64)
      else { return nil }
      self.model = key
      self.drive = drive
      revision = sha
    } else {
      guard ["Managed HTTPS", "Managed CLI", "File queue", "File observation"].contains(source)
      else { return nil }
      model = nil
      drive = ""
      revision = ""
    }
  }
}

struct DestinationStore136 {
  let root: URL
  private let marker = "remember-destinations136"
  private let folder = "DownloadLocations136"
  private let enabled = Data("on\n".utf8)
  private enum Failure: Error { case unsafe, cleanup }

  struct Receipt: Decodable, Equatable {
    let id, path, host: String
    let ts, dev, size, mtime: Int64
    let ino: UInt64
    let directory: Bool

    var valid: Bool {
      let age = Date().timeIntervalSince1970 - Double(ts)
      let components = path.dropFirst().split(separator: "/", omittingEmptySubsequences: false)
      return (0..<604800).contains(age) && size >= 0 && ino > 0 && path.hasPrefix("/")
        && path.utf8.count <= 4096 && path.count > 1 && !path.hasSuffix("/")
        && components.allSatisfy { !$0.isEmpty && $0 != "." && $0 != ".." }
        && path.rangeOfCharacter(from: .controlCharacters) == nil
        && !path.contains("?") && !path.contains("\\") && !path.contains("://")
        && host.utf8.count <= 255 && host.rangeOfCharacter(from: .controlCharacters) == nil
        && host.rangeOfCharacter(from: CharacterSet(charactersIn: "/@?#")) == nil
    }
  }

  private func directory(_ parent: Int32, _ path: String) throws -> Int32 {
    let fd = openat(parent, path, O_RDONLY | O_NOFOLLOW_ANY | O_DIRECTORY | O_CLOEXEC)
    guard fd >= 0 else { throw Failure.unsafe }
    var info = stat()
    guard fstat(fd, &info) == 0, info.st_uid == getuid(), info.st_mode & 0o7777 == 0o700
    else { close(fd); throw Failure.unsafe }
    return fd
  }

  private func read(_ dir: Int32, _ name: String) throws -> Data? {
    let fd = openat(dir, name, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)
    if fd < 0 && errno == ENOENT { return nil }
    guard fd >= 0 else { throw Failure.unsafe }
    defer { close(fd) }
    var info = stat()
    guard fstat(fd, &info) == 0, info.st_uid == getuid(), info.st_nlink == 1,
      info.st_mode == S_IFREG | 0o600, (1...16384).contains(info.st_size)
    else { throw Failure.unsafe }
    var bytes = Data(count: Int(info.st_size) + 1)
    let n = bytes.withUnsafeMutableBytes { Darwin.read(fd, $0.baseAddress, $0.count) }
    guard n == info.st_size else { throw Failure.unsafe }
    bytes.removeLast()
    return bytes
  }

  func receipt(_ id: String) throws -> Receipt {
    guard DestinationRequest136.hex(id, 32) else { throw Failure.unsafe }
    let app = try directory(AT_FDCWD, root.path)
    defer { close(app) }
    guard try read(app, marker) == enabled else { throw Failure.unsafe }
    let dir = try directory(app, folder)
    defer { close(dir) }
    guard let bytes = try read(dir, id + ".json") else { throw Failure.unsafe }
    let result = try JSONDecoder().decode(Receipt.self, from: bytes)
    guard result.id == id, result.valid else { throw Failure.unsafe }
    return result
  }

  func remember(_ enable: Bool) throws {
    let app = try directory(AT_FDCWD, root.path)
    defer { close(app) }
    guard flock(app, LOCK_EX | LOCK_NB) == 0 else { throw Failure.unsafe }
    let prior = try read(app, marker)
    guard prior == nil || prior == enabled else { throw Failure.unsafe }
    if enable {
      guard prior == nil else { return }
      let fd = openat(app, marker, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0o600)
      guard fd >= 0 else { throw Failure.unsafe }
      defer { close(fd) }
      let n = enabled.withUnsafeBytes { Darwin.write(fd, $0.baseAddress, $0.count) }
      guard n == enabled.count, fsync(fd) == 0, try read(app, marker) == enabled else {
        unlinkat(app, marker, 0)
        throw Failure.unsafe
      }
    } else {
      guard prior == nil || unlinkat(app, marker, 0) == 0, try read(app, marker) == nil
      else { throw Failure.unsafe }
      try clear(app)
    }
  }

  // The worker holds this same lock while writing. Never recursively delete the folder.
  private func clear(_ app: Int32) throws {
    var info = stat()
    if fstatat(app, folder, &info, AT_SYMLINK_NOFOLLOW) != 0 && errno == ENOENT { return }
    let dir = try directory(app, folder)
    for attempt in 0...8 {
      if flock(dir, LOCK_EX | LOCK_NB) == 0 { break }
      guard errno == EWOULDBLOCK, attempt < 8 else { close(dir); throw Failure.cleanup }
      usleep(25000)
    }
    guard let entries = fdopendir(dir) else { close(dir); throw Failure.cleanup }
    defer { closedir(entries) }
    var names = [String]()
    var failed = false
    for index in 0...512 {
      errno = 0
      guard let entry = readdir(entries) else {
        if errno != 0 { failed = true }
        break
      }
      if index == 512 { failed = true }
      let name = withUnsafeBytes(of: entry.pointee.d_name) {
        String(decoding: $0.prefix { $0 != 0 }, as: UTF8.self)
      }
      guard name.hasSuffix(".json") else { continue }
      let id = String(name.dropLast(5))
      guard DestinationRequest136.hex(id, 32) else { continue }
      guard names.count < 256, let data = try? read(dir, name),
        let record = try? JSONDecoder().decode(Receipt.self, from: data), record.id == id
      else { failed = true; continue }
      names.append(name)
    }
    for name in names {
      if unlinkat(dir, name, 0) != 0 { failed = true }
    }
    if failed { throw Failure.cleanup }
  }

  // O_EVTONLY checks identity without opening the content for reading or executing it.
  static func matches(_ record: Receipt) -> Bool {
    let fd = open(record.path, O_EVTONLY | O_NONBLOCK | O_NOFOLLOW_ANY | O_CLOEXEC)
    guard fd >= 0 else { return false }
    defer { close(fd) }
    var info = stat()
    guard fstat(fd, &info) == 0, Int64(info.st_dev) == record.dev, info.st_ino == record.ino,
      info.st_mtimespec.tv_sec == record.mtime, info.st_size == record.size,
      access(record.path, R_OK | (record.directory ? X_OK : 0)) == 0
    else { return false }
    return record.directory ? info.st_mode & S_IFMT == S_IFDIR :
      info.st_mode & S_IFMT == S_IFREG && info.st_nlink == 1
  }
}

extension Asterlane {
  private static var destinationBusy136 = false
  private var destinationStore136: DestinationStore136 {
    DestinationStore136(root: URL.applicationSupportDirectory.appendingPathComponent("Asterlane"))
  }

  private func destinationNote136(_ text: String) {
    processFeedback("destinationFeedback136", ["message": text])
  }

  private func currentHistory136() -> [[String: Any]]? {
    guard !exiting, win.isKeyWindow, win.isVisible, !win.isMiniaturized,
      win.occlusionState.contains(.visible), win.attachedSheet == nil, NSApp.modalWindow == nil
    else { return nil }
    return DestinationRequest136.history(latest, now: Date().timeIntervalSince1970)
  }

  func destinationCommand136(_ op: String, _ value: String) {
    guard !Self.destinationBusy136, let rows = currentHistory136() else {
      destinationNote136("Return to the active window and wait for a fresh history reading.")
      return
    }
    if op == "remember136" {
      guard value == "on" || value == "off" else { return }
      let enable = value == "on"
      let sheet = NSAlert()
      sheet.messageText = enable ? "Remember future download locations?" : "Forget download locations?"
      sheet.informativeText = enable
        ? "Keep up to 256 file paths, identities and available source hosts privately on this Mac for seven days. Other users of this account could see these details."
        : "Stop recording and remove saved locations. Downloaded files, redacted history and verified model archive receipts stay intact."
      sheet.addButton(withTitle: "Cancel")
      sheet.addButton(withTitle: enable ? "Remember locations" : "Forget locations")
      sheet.beginSheetModal(for: win) { answer in
        DispatchQueue.main.async {
          guard answer == .alertSecondButtonReturn, self.currentHistory136() != nil else {
            self.destinationNote136("Location setting unchanged.")
            return
          }
          self.changeRetention136(enable)
        }
      }
    } else if let request = DestinationRequest136(value, rows: rows) {
      reviewDestination136(request)
    } else {
      destinationNote136("No current, unambiguous location record for this transfer.")
    }
  }

  private func changeRetention136(_ enabled: Bool) {
    let store = destinationStore136
    Self.destinationBusy136 = true
    DispatchQueue.global(qos: .utility).async {
      let success = (try? store.remember(enabled)) != nil
      DispatchQueue.main.async {
        Self.destinationBusy136 = false
        self.send(["op": "refresh106"])
        self.destinationNote136(success
          ? (enabled ? "Remembering new locations." : "Location recording off. Saved locations removed.")
          : "Could not confirm the location setting or cleanup. Check folder permissions and retry.")
      }
    }
  }

  private struct Preview136 {
    let url: URL
    let receipt: DestinationStore136.Receipt?
    let available: Bool
    var directory: Bool { receipt?.directory ?? true }
    var host: String { receipt?.host ?? "" }
  }

  private func reviewDestination136(_ request: DestinationRequest136,
                                    confirming expected: Preview136? = nil) {
    guard !Self.destinationBusy136, let rows = currentHistory136(),
      DestinationRequest136(request.id, rows: rows) == request
    else {
      destinationNote136("Wait for an active window and a fresh record, then try again.")
      return
    }
    let store = destinationStore136
    Self.destinationBusy136 = true
    destinationNote136("Checking the recorded destination…")
    DispatchQueue.global(qos: .utility).async {
      let preview: Preview136?
      if let key = request.model,
        let url = ModelArchive136.locate(key: key, drive: request.drive, revision: request.revision) {
        preview = Preview136(url: url, receipt: nil, available: true)
      } else if request.model == nil, let record = try? store.receipt(request.id) {
        let matches = DestinationStore136.matches(record)
        preview = (try? store.receipt(request.id)) == record
          ? Preview136(url: URL(fileURLWithPath: record.path, isDirectory: record.directory),
                       receipt: record, available: matches)
          : nil
      } else {
        preview = nil
      }
      DispatchQueue.main.async {
        Self.destinationBusy136 = false
        guard let rows = self.currentHistory136(), DestinationRequest136(request.id, rows: rows) == request,
          let item = preview
        else {
          self.destinationNote136("Location unavailable. Check the drive, permissions or receipt age.")
          return
        }
        if let expected {
          guard item.available, item.url == expected.url, item.receipt == expected.receipt else {
            self.destinationNote136("Destination changed or is unavailable. Nothing selected.")
            return
          }
          NSWorkspace.shared.activateFileViewerSelecting([item.url])
          self.destinationNote136("Selection requested in Finder.")
          return
        }
        let sheet = NSAlert()
        sheet.messageText = request.model == nil ? "Recorded destination" : "Verified model folder"
        var fields = [
          (item.directory ? "Folder" : "File") + "\n" + item.url.lastPathComponent,
          "Parent folder\n" + item.url.deletingLastPathComponent().path,
        ]
        if request.model != nil {
          fields.append(request.drive + " · Revision " + request.revision)
        } else {
          fields.append("Source host\n" + (item.host.isEmpty ? "Unknown" : item.host))
        }
        if !item.available {
          fields.append("Unavailable, moved or changed. Finder selection is disabled.")
        }
        sheet.informativeText = fields.joined(separator: "\n\n")
        sheet.addButton(withTitle: "Close")
        if item.available {
          sheet.addButton(withTitle: item.directory ? "Select folder in Finder" : "Show in Finder")
        }
        self.destinationNote136(item.available ? "Location checked." : "Original location only.")
        sheet.beginSheetModal(for: self.win) { answer in
          guard answer == .alertSecondButtonReturn else { return }
          DispatchQueue.main.async {
            self.reviewDestination136(request, confirming: item)
          }
        }
      }
    }
  }
}
