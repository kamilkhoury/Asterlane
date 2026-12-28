import Darwin
import Foundation

/// A private, opt-in LuLu list. A successful save verifies the file only.
struct OutboundList {
  let directory: URL
  private let name = "LuLu-Block.txt"
  var url: URL { directory.appendingPathComponent(name) }
  private enum Failure: Error { case unsafe, changed, invalid, write, readback }

  // Accept exact canonical public literals. Exclude IANA special-purpose space,
  // including protocol assignments that may also be globally reachable.
  static func valid(_ ip: String) -> Bool {
    guard (1...39).contains(ip.utf8.count), !ip.utf8.contains(0) else { return false }
    let family = ip.contains(":") ? AF_INET6 : AF_INET
    var bytes = [UInt8](repeating: 0, count: 16)
    var text = [CChar](repeating: 0, count: Int(INET6_ADDRSTRLEN))
    guard inet_pton(family, ip, &bytes) == 1,
      inet_ntop(family, bytes, &text, socklen_t(INET6_ADDRSTRLEN)) != nil,
      String(cString: text) == ip
    else { return false }
    let (a, b, c) = (bytes[0], bytes[1], bytes[2])
    if family == AF_INET {
      switch (a, b, c) {
      case (0, _, _), (10, _, _), (100, 64...127, _), (127, _, _), (169, 254, _),
        (172, 16...31, _), (192, 0, 0), (192, 0, 2), (192, 31, 196), (192, 52, 193),
        (192, 88, 99), (192, 168, _), (192, 175, 48), (198, 18...19, _), (198, 51, 100),
        (203, 0, 113), (224..., _, _): return false
      default: return true
      }
    }
    guard a & 0xe0 == 0x20 else { return false }
    switch (a, b, c) {
    case (0x20, 1, 0...1), (0x20, 2, _), (0x3f, 0xff, 0...15): return false
    case (0x20, 1, 0x0d): return bytes[3] != 0xb8
    case (0x26, 0x20, 0): return bytes[3...5] != [0x4f, 0x80, 0]
    default: return true
    }
  }

  private func encode(_ entries: [String]) throws -> Data {
    guard entries.count <= 1024, entries.allSatisfy(Self.valid),
      Set(entries).count == entries.count
    else { throw Failure.invalid }
    return Data(entries.map { $0 + "\n" }.joined().utf8)
  }

  // Lock the directory, since atomic replacement changes the file's inode.
  private func locked<T>(_ mode: Int32, _ operation: (Int32) throws -> T) throws -> T {
    guard directory.isFileURL else { throw Failure.unsafe }
    let dir = open(directory.path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW_ANY | O_CLOEXEC)
    guard dir >= 0 else { throw Failure.unsafe }
    defer { close(dir) }
    var info = stat()
    guard fstat(dir, &info) == 0, info.st_uid == getuid(), info.st_mode & 0o7777 == 0o700,
      flock(dir, mode | LOCK_NB) == 0
    else { throw Failure.unsafe }
    return try operation(dir)
  }

  private func load(_ dir: Int32) throws -> (entries: [String], info: stat)? {
    let file = openat(dir, name, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)
    if file < 0 && errno == ENOENT { return nil }
    guard file >= 0 else { throw Failure.unsafe }
    defer { close(file) }
    var info = stat()
    guard fstat(file, &info) == 0, info.st_uid == getuid(), info.st_nlink == 1,
      info.st_mode == S_IFREG | 0o600, (0...40960).contains(info.st_size)
    else { throw Failure.unsafe }
    var data = Data(count: Int(info.st_size) + 1)
    let count = data.withUnsafeMutableBytes { Darwin.read(file, $0.baseAddress, $0.count) }
    guard count == info.st_size else { throw Failure.changed }
    data.removeLast()
    let entries = String(decoding: data, as: UTF8.self).split(separator: "\n").map(String.init)
    guard try encode(entries) == data else { throw Failure.invalid }
    return (entries, info)
  }

  func read() throws -> [String]? {
    try locked(LOCK_SH) { try load($0)?.entries }
  }

  func save(_ entries: [String], expected: [String]?) throws {
    let data = try encode(entries)
    try locked(LOCK_EX) { dir in
      let prior = try load(dir)
      guard prior?.entries == expected else { throw Failure.changed }
      if entries == expected { return }
      let temp = ".LuLu-" + UUID().uuidString
      let fd = openat(dir, temp, O_CREAT | O_EXCL | O_WRONLY | O_NOFOLLOW | O_CLOEXEC, 0o600)
      guard fd >= 0 else { throw Failure.write }
      defer { close(fd); unlinkat(dir, temp, 0) }
      if !data.isEmpty {
        let count = data.withUnsafeBytes { Darwin.write(fd, $0.baseAddress, $0.count) }
        guard count == data.count else { throw Failure.write }
      }
      // LuLu checks for a strictly newer modification date on the next flow.
      if let previous = prior?.info.st_mtimespec {
        var now = timespec()
        guard clock_gettime(CLOCK_REALTIME, &now) == 0 else { throw Failure.write }
        let tick = previous.tv_nsec + 1_000_000
        let next = timespec(tv_sec: previous.tv_sec + tick / 1_000_000_000,
                            tv_nsec: tick % 1_000_000_000)
        if (now.tv_sec, now.tv_nsec) < (next.tv_sec, next.tv_nsec) { now = next }
        guard futimens(fd, [now, now]) == 0 else { throw Failure.write }
      }
      guard fsync(fd) == 0, try load(dir)?.entries == expected else { throw Failure.changed }
      let flags = prior == nil ? UInt32(RENAME_EXCL) : 0
      guard renameatx_np(dir, temp, dir, name, flags) == 0 else { throw Failure.write }
      guard try load(dir)?.entries == entries else { throw Failure.readback }
    }
  }
}
