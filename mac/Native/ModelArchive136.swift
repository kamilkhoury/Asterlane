import Darwin
import Foundation

/// Resolve a catalog receipt on a share already mounted by the current user.
/// This is a location and size check. It does not renew the stored integrity result.
enum ModelArchive136 {
  private static func inventory() -> [String: Any]? {
    let library = URL.applicationSupportDirectory.appendingPathComponent("Model Library")
    let state = library.appendingPathComponent("state")
    for folder in [library, state] {
      var info = stat()
      guard lstat(folder.path, &info) == 0, info.st_uid == getuid(),
        info.st_mode == S_IFDIR | 0o700 else { return nil }
    }
    let path = state.appendingPathComponent("inventory.json").path
    let fd = open(path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW_ANY | O_CLOEXEC)
    guard fd >= 0 else { return nil }
    defer { close(fd) }
    var before = stat(), after = stat()
    guard fstat(fd, &before) == 0, before.st_uid == getuid(), before.st_nlink == 1,
      before.st_mode == S_IFREG | 0o600, (1...8 * 1024 * 1024).contains(before.st_size)
    else { return nil }
    var bytes = Data(count: Int(before.st_size))
    let n = bytes.withUnsafeMutableBytes { Darwin.read(fd, $0.baseAddress, $0.count) }
    guard n == before.st_size, lstat(path, &after) == 0, before.st_dev == after.st_dev,
      before.st_ino == after.st_ino, before.st_size == after.st_size,
      before.st_ctimespec.tv_sec == after.st_ctimespec.tv_sec,
      before.st_ctimespec.tv_nsec == after.st_ctimespec.tv_nsec,
      let data = try? JSONSerialization.jsonObject(with: bytes) as? [String: Any]
    else { return nil }
    return data["models"] as? [String: Any]
  }

  private static func leaf(_ name: String) -> Bool {
    name.utf8.count <= 255 && name.range(
      of: #"\A[A-Za-z0-9][A-Za-z0-9_ .-]*\z"#, options: .regularExpression) != nil
  }

  private static func representative(_ models: [String: Any], _ key: String,
                                     _ number: Int, _ revision: String) -> (String, Int64)? {
    let matches = models.values.compactMap { $0 as? [String: Any] }.filter {
      $0["key"] as? String == key && $0["drive"] as? Int == number
    }
    guard matches.count == 1, let model = matches.first, model["rev"] as? String == revision,
      let report = model["report"] as? [String: Any], report["label"] as? String == "Receipt matched",
      let entries = model["items"] as? [[Any]], model["n"] as? Int == entries.count
    else { return nil }
    var largest: (String, Int64)?
    for entry in entries {
      guard entry.count == 3, let name = entry[0] as? String,
        let size = entry[1] as? Int64, size >= 0 else { return nil }
      guard !name.contains("/"), name.hasSuffix(".safetensors") || name.hasSuffix(".gguf")
      else { continue }
      guard leaf(name), size > 0, let digest = entry[2] as? String,
        digest.utf8.count == 64, digest.allSatisfy({ $0.isHexDigit }) else { return nil }
      if size > (largest?.1 ?? 0) { largest = (name, size) }
    }
    return largest
  }

  private static func string<T>(_ value: T) -> String {
    withUnsafeBytes(of: value) { String(decoding: $0.prefix { $0 != 0 }, as: UTF8.self) }
  }

  // Consult the kernel's mount table before walking any network path. A local
  // lookalike folder or a suffixed, conflicting mount must never be substituted.
  private static func mounted(_ path: String, _ share: String) -> fsid_t? {
    let count = getfsstat(nil, 0, MNT_NOWAIT)
    guard count > 0, count <= 4096 else { return nil }
    var mounts = Array<statfs>(repeating: statfs(), count: Int(count) + 1)
    let length = Int32(mounts.count * MemoryLayout<statfs>.stride)
    let found = getfsstat(&mounts, length, MNT_NOWAIT)
    guard found > 0, found <= mounts.count else { return nil }
    let rows = mounts.prefix(Int(found)).filter { string($0.f_mntonname) == path }
    guard rows.count == 1, let row = rows.first, row.f_owner == getuid(),
      string(row.f_fstypename) == "smbfs", string(row.f_mntfromname).hasSuffix("/" + share)
    else { return nil }
    return row.f_fsid
  }

  static func locate(key: String, drive: String, revision: String) -> URL? {
    guard let number = ["Drive 1": 1, "Drive 2": 2][drive], leaf(key),
      [40, 64].contains(revision.utf8.count), revision.allSatisfy({ $0.isHexDigit }),
      let models = inventory(), let (name, size) = representative(models, key, number, revision)
    else { return nil }
    let share = "Drive" + String(number)
    let volume = URL(fileURLWithPath: "/", isDirectory: true)
      .appendingPathComponent("Volumes", isDirectory: true).appendingPathComponent(share, isDirectory: true)
    guard let expected = mounted(volume.path, share) else { return nil }
    let folder = volume.appendingPathComponent("AI", isDirectory: true)
      .appendingPathComponent("Weights", isDirectory: true).appendingPathComponent(key, isDirectory: true)
    let fd = open(folder.path, O_DIRECTORY | O_NOFOLLOW_ANY | O_CLOEXEC | O_RDONLY | O_NONBLOCK)
    guard fd >= 0 else { return nil }
    defer { close(fd) }
    var fs = statfs(), directory = stat(), sample = stat(), current = stat()
    guard fstatfs(fd, &fs) == 0, fs.f_fsid.val == expected.val,
      fstat(fd, &directory) == 0, fstatat(fd, name, &sample, AT_SYMLINK_NOFOLLOW) == 0,
      sample.st_mode & S_IFMT == S_IFREG, sample.st_nlink == 1, sample.st_size == size,
      sample.st_dev == directory.st_dev, lstat(folder.path, &current) == 0,
      current.st_dev == directory.st_dev, current.st_ino == directory.st_ino,
      let actual = mounted(volume.path, share), actual.val == expected.val
    else { return nil }
    return folder
  }
}
