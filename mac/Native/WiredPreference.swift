import Darwin
import Foundation

/// Explicit, per-user SMB Multichannel preference. Never edit an existing policy.
enum WiredPreference {
  static func policy(_ host: String) -> Data {
    let names = Set([host, host.lowercased(), host.uppercased()])
    let sections = names.sorted().map { "[\($0)]\nmc_prefer_wired=yes\n" }
    return Data(("# Asterlane SMB preference\n" + sections.joined()).utf8)
  }

  static func install(_ data: Data, in folder: URL) -> Bool {
    let directory = open(folder.path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW_ANY | O_CLOEXEC)
    guard directory >= 0 else { return false }
    defer { close(directory) }
    var st = stat()
    guard fstat(directory, &st) == 0, st.st_uid == getuid(), st.st_mode & 0o022 == 0
    else { return false }

    let name = UUID().uuidString
    let fd = openat(directory, name, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0o600)
    guard fd >= 0 else { return false }
    defer {
      close(fd)
      unlinkat(directory, name, 0)
    }
    guard data.withUnsafeBytes({ Darwin.write(fd, $0.baseAddress, $0.count) }) == data.count,
          fsync(fd) == 0 else { return false }
    // A competing writer wins. Readers only see a complete file.
    return linkat(directory, name, directory, "nsmb.conf", 0) == 0
  }

  static func run() -> Int32 {
    guard let profile = ShareProfile.load(), ShareProfile.localNetwork() == profile.network,
          let rows = ShareProfile.mounts(),
          profile.shares.allSatisfy({ profile.status($0, rows) == .connected }),
          let origin = rows.first(where: { $0.path == "/Volumes/" + profile.shares[0] })?.endpoint,
          let host = origin.split(separator: "/").first.map(String.init),
          host.utf8.allSatisfy({ $0 < 128 }), host.lowercased() == profile.server else {
      print("Connect all approved shares on their trusted network first.")
      return 1
    }
    let directory = FileManager.default.homeDirectoryForCurrentUser
      .appendingPathComponent("Library/Preferences")
    var st = stat()
    guard lstat("/etc/nsmb.conf", &st) == -1, errno == ENOENT,
          install(policy(host), in: directory) else {
      print("Could not create the preference. Check existing SMB policies and folder access.")
      return 1
    }
    print("Saved a wired preference for future SMB Multichannel sessions. Existing connections stay active.")
    return 0
  }
}
