import Foundation

final class BrowserProgress90: @unchecked Sendable {
  private let lock = NSLock()
  private var tasks = [UUID: Progress]()
  private var tokens = [Any]()
  private var ended = [[Any]]()
  private var dropped = 0
  private var watchers = [DispatchSourceFileSystemObject]()
  private let root: URL

  init(root: URL = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first!) {
    self.root = root.standardizedFileURL
  }
  private var roots = [URL]()
  private var missing = 0
  private var approved = [[Any]]()
  private var refresh: (() -> Void)?
  private var lastEvent: TimeInterval = 0
  private var generation = UUID()

  func start(extra: [Data] = [], refresh: (() -> Void)? = nil) {
    self.refresh = refresh
    // Removing a subscriber can invoke old callbacks synchronously.
    let current = UUID()
    lock.lock()
    generation = current
    tasks.removeAll()
    lock.unlock()
    for token in tokens { Progress.removeSubscriber(token) }
    tokens.removeAll()
    for watcher in watchers { watcher.cancel() }
    watchers.removeAll()
    roots = [root.standardizedFileURL]
    approved.removeAll()
    missing = 0
    for bookmark in extra.prefix(4) {
      var stale = false
      guard let url = try? URL(resolvingBookmarkData: bookmark, options: [.withoutUI, .withoutMounting],
                               relativeTo: nil, bookmarkDataIsStale: &stale),
        !stale, Self.localFolder(url), !roots.contains(url.standardizedFileURL)
      else { missing += 1; continue }
      var info = stat()
      guard lstat(url.path, &info) == 0 else { missing += 1; continue }
      approved.append([url.standardizedFileURL.path, info.st_dev, info.st_ino])
      roots.append(url.standardizedFileURL)
    }
    for directory in roots {
      let token = Progress.addSubscriber(forFileURL: directory) { [weak self] p in
        guard let self = self, p.kind == .file else { return nil }
        let id = UUID()
        let start = Int64(Date().timeIntervalSince1970 * 1000)
        self.lock.lock()
        if self.generation == current { self.tasks[id] = p }
        self.lock.unlock()
        return { [weak self] in
          self?.finish(id, generation: current, start: start)
        }
      }
      tokens.append(token)
      // Directory events accelerate reconciliation. The periodic sweep covers missed events.
      let fd = open(directory.path, O_EVTONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
      guard fd >= 0 else { continue }
      let watcher = DispatchSource.makeFileSystemObjectSource(
        fileDescriptor: fd, eventMask: [.write, .rename, .delete, .revoke], queue: .main)
      watcher.setCancelHandler { close(fd) }
      watcher.setEventHandler { [weak self] in
        guard let self else { return }
        let now = ProcessInfo.processInfo.systemUptime
        if now - self.lastEvent > 0.5 {
          self.lastEvent = now
          self.refresh?()
        }
      }
      watcher.resume()
      watchers.append(watcher)
    }
  }

  private func finish(_ id: UUID, generation current: UUID, start: Int64) {
    lock.lock()
    let progress = tasks.removeValue(forKey: id)
    lock.unlock()
    guard let progress else { return }
    // Unpublication can also mean a process exit. Do not infer saved bytes.
    let state = progress.isCancelled ? "Canceled" :
      (progress.isFinished && progress.totalUnitCount > 0 ? "Published" : "Publisher ended")
    let now = Int64(Date().timeIntervalSince1970 * 1000)
    lock.lock()
    defer { lock.unlock() }
    guard generation == current else { return }
    ended.removeAll { now - ($0[2] as? Int64 ?? 0) >= 30000 }
    if ended.count >= 64 { ended.removeFirst(); dropped += 1 }
    let token = id.uuidString.lowercased().replacingOccurrences(of: "-", with: "")
    ended.append([token, start, now, "File publisher", "progress", state])
  }

  func canAdd(_ url: URL) -> Bool {
    Self.localFolder(url) && !roots.contains(url.standardizedFileURL)
  }

  static func localFolder(_ url: URL) -> Bool {
    guard url.isFileURL, url.path != "/",
      let info = try? url.resourceValues(forKeys: [.volumeIsLocalKey, .isDirectoryKey, .isSymbolicLinkKey])
    else { return false }
    return info.volumeIsLocal == true && info.isDirectory == true && info.isSymbolicLink != true
  }

  func report() -> [String: Any] {
    lock.lock()
    let copy = tasks
    let now = Int64(Date().timeIntervalSince1970 * 1000)
    let outcomes = ended.filter { now - ($0[2] as? Int64 ?? 0) < 30000 }
    let overflow = dropped
    lock.unlock()
    let dirs = roots.isEmpty ? [root.standardizedFileURL] : roots
    var entries = [(Int, String, String, UUID, Progress)]()
    var seen = Set<String>()
    var conflicts = Set<String>()
    for (id, p) in copy {
      guard !p.isCancelled, let u = p.userInfo[.fileURLKey] as? URL, u.isFileURL,
        let index = dirs.firstIndex(of: u.deletingLastPathComponent().standardizedFileURL)
      else { continue }
      let name = u.lastPathComponent
      let key = String(index) + "/" + name.lowercased()
      if !seen.insert(key).inserted { conflicts.insert(key) }
      entries.append((index, key, name, id, p))
    }
    var publishers = [[Any]]()
    var rows = [String: [Int64]]()
    for (index, key, name, id, p) in entries.sorted(by: { ($0.1, $0.3) < ($1.1, $1.3) }) {
      let total = p.totalUnitCount
      let done = p.completedUnitCount
      let ambiguous = conflicts.contains(key)
      if publishers.count < 1024 {
        publishers.append([index, name, id.uuidString, done, total, ambiguous, p.isPaused])
      }
      if rows.count < 150 && index == 0 && !ambiguous && total > 0 && done >= 0 && done <= total {
        rows[name] = [done, total]
      }
    }
    return ["op": "browser90", "rows": rows, "publishers": publishers,
            "publisherCount": entries.count, "folders": approved,
            "endedOperations": outcomes, "endedOverflow": overflow,
            "missing": missing, "watchers": watchers.count]
  }

  func snapshot() -> [String: [Int64]] { report()["rows"] as? [String: [Int64]] ?? [:] }
  // Validate against every publisher before applying the display limit.
  private func candidates120() -> [(UUID, Progress, String)] {
    lock.lock()
    let copy = tasks
    lock.unlock()
    var groups = [String: [(UUID, Progress, String)]]()
    for (id, p) in copy {
      guard !p.isCancelled, !p.isFinished, let u = p.userInfo[.fileURLKey] as? URL, u.isFileURL,
        u.deletingLastPathComponent().standardizedFileURL == root.standardizedFileURL
      else { continue }
      let name = u.lastPathComponent
      groups[name.lowercased(), default: []].append((id, p, name))
    }
    return groups.values.compactMap { rows in
      guard rows.count == 1, let r = rows.first, r.1.isPausable, r.1.isPaused else { return nil }
      return r
    }.sorted { $0.2 < $1.2 }
  }
  func paused120() -> [[String: String]] {
    candidates120().prefix(150).map { ["id": $0.0.uuidString, "name": $0.2] }
  }
  private var receipts120 = [(UUID, String)]()
  var outcome120: String { receipts120.map { $0.1 }.joined(separator: "\n") }
  func resume120(_ key: String, approve: (String) -> Bool) {
    let request = UUID()
    receipts120.insert((request, ""), at: 0)
    if receipts120.count > 12 { receipts120.removeLast() }
    let record: (String) -> Void = { [weak self] text in
      guard let self = self, let i = self.receipts120.firstIndex(where: { $0.0 == request }) else {
        return
      }
      self.receipts120[i].1 = text
    }
    guard let id = UUID(uuidString: key),
      let (_, p, name) = candidates120().first(where: { $0.0 == id })
    else {
      record("Task unavailable or ambiguous. Check the owning app.")
      return
    }
    let label = name + " · " + String(request.uuidString.prefix(6)) + " · "
    guard approve(name) else {
      record(label + "No request sent.")
      return
    }
    guard candidates120().contains(where: { $0.0 == id && $0.1 === p && $0.2 == name }) else {
      record(label + "Task changed. No request sent.")
      return
    }
    let count = p.completedUnitCount
    p.resume()
    record(label + "Resume requested. Waiting for the owner.")
    DispatchQueue.main.asyncAfter(deadline: .now() + 5) { [weak self, weak p] in
      guard let self = self else { return }
      self.lock.lock()
      let current = self.tasks[id]
      self.lock.unlock()
      guard let p = p, current === p,
        (p.userInfo[.fileURLKey] as? URL)?.standardizedFileURL
          == self.root.appendingPathComponent(name).standardizedFileURL
      else {
        record(label + "Task no longer published. Check the owning app.")
        return
      }
      record(
        label
          + (p.isCancelled
            ? "Canceled by owner."
            : p.isPaused
              ? "Task is still paused."
              : p.completedUnitCount > count
                ? "Progress confirmed." : "No new bytes confirmed. Check the owning app."))
    }
  }
  #if TEST120
    func simulate120(_ copy: [UUID: Progress]) { tasks = copy }
  #endif
  deinit {
    for token in tokens { Progress.removeSubscriber(token) }
    for watcher in watchers { watcher.cancel() }
  }
}
