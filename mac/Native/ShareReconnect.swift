import AppKit
import CryptoKit
import Darwin
import Foundation
import NetFS
import Network
import SystemConfiguration

/// Only Finder-mounted, owner-selected siblings of the primary verification share.
struct ShareProfile: Codable, Equatable {
  let server: String
  let shares: [String]
  let network: String

  struct Mount {
    let path: String
    let origin: String
    let ownedSMB: Bool
    let isSMB: Bool

    var endpoint: String? {
      guard ownedSMB, origin.hasPrefix("//"),
            let at = origin.lastIndex(of: "@"), at > origin.index(origin.startIndex, offsetBy: 2)
      else { return nil }
      return String(origin[origin.index(after: at)...])
    }
  }

  enum Status { case connected, absent, conflict }

  static let storage = URL.applicationSupportDirectory.appendingPathComponent("Asterlane")
  static let file = storage.appendingPathComponent("reconnect-shares.json")

  static func digest(_ bytes: Data) -> String {
    SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
  }

  static func localNetwork() -> String? {
    networkState()?.signature
  }

  static func networkState() -> (signature: String, primary: String?)? {
    guard let store = SCDynamicStoreCreate(nil, "Asterlane" as CFString, nil, nil),
      let global = SCDynamicStoreCopyValue(store, "State:/Network/Global/IPv4" as CFString)
        as? [String: Any], let service = global["PrimaryService"] as? String,
      let route = global["Router"] as? String, let address = octets(route),
      let link = SCDynamicStoreCopyValue(store, "State:/Network/Service/\(service)/IPv4" as CFString)
        as? [String: Any], link["Router"] as? String == route,
      let signature = link["NetworkSignatureHash"] as? Data, signature.count >= 16,
      address[0] == 10 || (address[0] == 172 && (16...31).contains(address[1])) ||
        (address[0] == 192 && address[1] == 168)
    else { return nil }
    let primary = global["PrimaryInterface"] as? String
    return (digest(signature), primary == link["InterfaceName"] as? String ? primary : nil)
  }

  private static func octets(_ value: String) -> [UInt8]? {
    let parts = value.split(separator: ".", omittingEmptySubsequences: false)
    let numbers = parts.compactMap { UInt8($0) }
    return parts.count == 4 && numbers.count == 4 ? numbers : nil
  }

  static func mounts() -> [Mount]? {
    func string<T>(_ bytes: T) -> String {
      withUnsafeBytes(of: bytes) { String(decoding: $0.prefix { $0 != 0 }, as: UTF8.self) }
    }
    let count = getfsstat(nil, 0, MNT_NOWAIT)
    guard count > 0 && count <= 4096 else { return nil }
    var rows = Array(repeating: statfs(), count: Int(count) + 2)
    let bytes = Int32(rows.count * MemoryLayout<statfs>.stride)
    let found = getfsstat(&rows, bytes, MNT_NOWAIT)
    guard found > 0 && found < rows.count else { return nil }
    return rows.prefix(Int(found)).map {
      let smb = string($0.f_fstypename) == "smbfs"
      return Mount(path: string($0.f_mntonname), origin: string($0.f_mntfromname),
                   ownedSMB: $0.f_owner == getuid() && smb, isSMB: smb)
    }
  }

  func status(_ share: String, _ mounts: [Mount]) -> Status {
    let path = "/Volumes/" + share
    let endpoint = server + "/" + share
    let matches = mounts.filter {
      $0.path.lowercased() == path.lowercased() ||
        $0.endpoint?.lowercased() == endpoint.lowercased()
    }
    guard !matches.isEmpty else { return .absent }
    guard matches.count == 1, matches[0].path == path, let source = matches[0].endpoint,
          source.lowercased() == endpoint.lowercased(), source.hasSuffix("/" + share)
    else { return .conflict }
    return .connected
  }

  private static func read(_ path: String, privateFile: Bool = true) -> Data? {
    let fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW_ANY)
    guard fd >= 0 else { return nil }
    defer { close(fd) }
    var st = stat()
    guard fstat(fd, &st) == 0, st.st_mode & S_IFMT == S_IFREG, st.st_nlink == 1,
      !privateFile || (st.st_uid == getuid() && st.st_mode & 0o077 == 0),
      (1...16384).contains(st.st_size) else { return nil }
    var bytes = Data(count: Int(st.st_size))
    let n = bytes.withUnsafeMutableBytes { Darwin.read(fd, $0.baseAddress, $0.count) }
    return n == st.st_size ? bytes : nil
  }

  static func binding() -> [String: String]? {
    var st = stat()
    guard lstat(storage.path, &st) == 0, st.st_uid == getuid(), st.st_mode == S_IFDIR | 0o700,
      let data = read(storage.appendingPathComponent("verification-scope.json").path),
      let item = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
      let scope = item["mount"] as? [String: String],
      let key = read(storage.appendingPathComponent("Integrity86/public.pem").path, privateFile: false),
      digest(key) == scope["key"] else { return nil }
    return scope
  }

  func valid(_ binding: [String: String]) -> Bool {
    guard let first = shares.first, shares.count <= 8, first == binding["name"],
      server.range(of: #"\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.local\z"#,
                   options: .regularExpression) != nil,
      shares.allSatisfy({ $0.range(of: #"\A[A-Za-z0-9][A-Za-z0-9_-]{0,62}\z"#,
                                    options: .regularExpression) != nil }),
      Set(shares.map { $0.lowercased() }).count == shares.count,
      network.count == 64, network.allSatisfy({ $0.isHexDigit }) else { return false }
    return Self.digest(Data((server + "/" + first).utf8)) == binding["endpoint"]
  }

  static func load() -> ShareProfile? {
    guard let data = read(file.path), let binding = binding(),
          let profile = try? JSONDecoder().decode(Self.self, from: data),
          profile.valid(binding) else { return nil }
    return profile
  }

  static func enroll(_ paths: [String]) -> Bool {
    guard (1...8).contains(paths.count), let first = paths.first, let scope = binding(),
          let network = localNetwork(), let rows = mounts(),
          let server = rows.first(where: { $0.path == first })?.endpoint?.split(separator: "/").first
    else { return false }
    let names = paths.map { URL(fileURLWithPath: $0).lastPathComponent }
    let profile = Self(server: server.lowercased(), shares: names, network: network)
    guard profile.valid(scope), names.map({ "/Volumes/" + $0 }) == paths,
          names.allSatisfy({ profile.status($0, rows) == .connected }),
          let key = read(first + "/Verification/Asterlane-86/public.pem", privateFile: false),
          digest(key) == scope["key"], let bytes = try? JSONEncoder().encode(profile)
    else { return false }
    let tmp = storage.appendingPathComponent(UUID().uuidString).path
    let fd = open(tmp, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW_ANY | O_CLOEXEC, 0o600)
    guard fd >= 0 else { return false }
    defer { close(fd); unlink(tmp) }
    guard bytes.withUnsafeBytes({ Darwin.write(fd, $0.baseAddress, $0.count) }) == bytes.count,
          fsync(fd) == 0, rename(tmp, file.path) == 0 else { return false }
    return load() == profile
  }

  static func command(_ args: [String]) -> Int32? {
    switch args.first {
    case "--remember-shares":
      guard enroll(Array(args.dropFirst())) else {
        print("Check the attached primary share, additional shares and private network.")
        return 1
      }
      print("Saved approved shares on this private network.")
    case "--forget-shares":
      guard args.count == 1, binding() != nil, unlink(file.path) == 0 || errno == ENOENT else { return 1 }
      print("Automatic reconnection disabled. Existing mounts stay connected.")
    case "--check-shares":
      guard args.count == 1, let profile = load(), let rows = mounts() else {
        print("No valid approved shares.")
        return 1
      }
      let n = profile.shares.filter { profile.status($0, rows) == .connected }.count
      let here = localNetwork() == profile.network
      print("Connected \(n)/\(profile.shares.count). Approved network match: \(here).")
      return n == profile.shares.count && here ? 0 : 1
    default: return nil
    }
    return 0
  }
}

/// One outstanding request. The next kernel mount snapshot, not the callback,
/// confirms a connection. An explicit Finder eject wins for this app session.
final class ShareReconnect: NSObject {
  private var timer: Timer?
  private var request: AsyncRequestID?
  private var active: String?
  private var serial = 0
  private var prior: ShareProfile?
  private var attempts: [String: Int] = [:]
  private var after: [String: TimeInterval] = [:]
  private var ejects = Set<String>()
  private var paused = false
  private var monitor: NWPathMonitor?
  private var pathRevision = 0

  func start(_ menu: NSMenu) {
    let item = menu.addItem(withTitle: "Pause Share Reconnection Until Quit",
                            action: #selector(toggle(_:)), keyEquivalent: "")
    item.target = self
    let events = NSWorkspace.shared.notificationCenter
    events.addObserver(self, selector: #selector(willUnmount(_:)),
                       name: NSWorkspace.willUnmountNotification, object: nil)
    events.addObserver(self, selector: #selector(didMount(_:)),
                       name: NSWorkspace.didMountNotification, object: nil)
    events.addObserver(self, selector: #selector(wake), name: NSWorkspace.didWakeNotification, object: nil)
    events.addObserver(self, selector: #selector(sleeping), name: NSWorkspace.willSleepNotification, object: nil)
    timer = Timer.scheduledTimer(withTimeInterval: 15, repeats: true) { [weak self] _ in self?.check() }
    timer?.tolerance = 2
    check()
  }

  @objc private func toggle(_ item: NSMenuItem) {
    paused.toggle()
    item.title = paused ? "Resume Share Reconnection" : "Pause Share Reconnection Until Quit"
    if paused { cancel() } else { wake() }
  }

  @objc private func wake() {
    if monitor != nil { cancel() }
    attempts.removeAll()
    after.removeAll()
    check()
  }

  @objc private func sleeping() {
    if monitor != nil { cancel() }
  }

  @objc private func willUnmount(_ note: Notification) {
    guard let volume = note.userInfo?[NSWorkspace.volumeURLUserInfoKey] as? URL,
          let share = prior?.shares.first(where: { volume.path == "/Volumes/" + $0 }) else { return }
    ejects.insert(share)
    if active == share { cancel() }
  }

  @objc private func didMount(_ note: Notification) {
    guard let volume = note.userInfo?[NSWorkspace.volumeURLUserInfoKey] as? URL,
          let profile = prior, let rows = ShareProfile.mounts(),
          let share = profile.shares.first(where: { volume.path == "/Volumes/" + $0 }),
          profile.status(share, rows) == .connected else { return }
    ejects.remove(share)
  }

  func stop() {
    paused = true
    timer?.invalidate()
    NSWorkspace.shared.notificationCenter.removeObserver(self)
    cancel()
  }

  private func cancel() {
    serial += 1
    monitor?.cancel()
    monitor = nil
    if let request { _ = NetFSMountURLCancel(request) }
    request = nil
    active = nil
  }

  private func check() {
    guard !paused else { return }
    let candidate = ShareProfile.load()
    if candidate != prior {
      cancel()
      attempts.removeAll()
      after.removeAll()
      prior = candidate
    }
    guard let profile = candidate, let rows = ShareProfile.mounts() else { return }
    let now = ProcessInfo.processInfo.systemUptime
    var ready: String?
    for share in profile.shares {
      switch profile.status(share, rows) {
      case .connected:
        attempts.removeValue(forKey: share)
        after.removeValue(forKey: share)
      case .conflict: continue
      case .absent:
        if after[share] == nil { after[share] = now + 12 }
        if !ejects.contains(share), attempts[share, default: 0] < 3,
           now >= after[share, default: now], ready == nil { ready = share }
      }
    }
    if let active, profile.status(active, rows) == .conflict { cancel() }
    guard active != nil || ready != nil else { return }
    guard ShareProfile.localNetwork() == profile.network else { cancel(); return }
    guard active == nil, let share = ready else { return }
    serial += 1
    active = share
    if canPreferEthernet(profile, rows) {
      waitForEthernet(profile, share, serial)
    } else {
      connect(profile, share, serial, wired: nil)
    }
  }

  // The same server may be mounted under another name or by another user.
  // Never request a separate session while any SMB share is mounted.
  private func canPreferEthernet(_ profile: ShareProfile, _ rows: [ShareProfile.Mount]) -> Bool {
    attempts.isEmpty && ejects.isEmpty && !rows.contains(where: { $0.isSMB }) &&
      profile.shares.allSatisfy { profile.status($0, rows) == .absent }
  }

  // A passive default-path check avoids a separate Bonjour lookup or TCP probe.
  // Give Ethernet a short window to settle on launch or wake. No polling when mounted.
  private func waitForEthernet(_ profile: ShareProfile, _ share: String, _ token: Int) {
    let observer = NWPathMonitor()
    monitor = observer
    let deadline = DispatchTime.now() + 4
    observer.pathUpdateHandler = { [weak self] path in
      guard let self, self.serial == token, self.monitor != nil else { return }
      self.pathRevision += 1
      let revision = self.pathRevision
      guard path.status == .satisfied, path.usesInterfaceType(.wiredEthernet),
            !path.usesInterfaceType(.wifi), !path.usesInterfaceType(.cellular),
            !path.usesInterfaceType(.other), !path.usesInterfaceType(.loopback) else { return }
      DispatchQueue.main.asyncAfter(deadline: .now() + 0.75) { [weak self] in
        guard let self, self.serial == token, self.pathRevision == revision,
              self.monitor?.currentPath == path, DispatchTime.now() < deadline else { return }
        self.connect(profile, share, token, wired: path)
      }
    }
    observer.start(queue: .main)
    DispatchQueue.main.asyncAfter(deadline: deadline) { [weak self] in
      guard let self, self.serial == token, self.monitor != nil else { return }
      self.connect(profile, share, token, wired: nil)
    }
  }

  private func connect(_ profile: ShareProfile, _ share: String, _ token: Int, wired: NWPath?) {
    guard serial == token, active == share, request == nil else { return }
    monitor?.cancel()
    monitor = nil
    var st = stat()
    guard !paused, !ejects.contains(share), ShareProfile.load() == profile,
          let network = ShareProfile.networkState(), network.signature == profile.network,
          let rows = ShareProfile.mounts(), profile.status(share, rows) == .absent,
          lstat("/Volumes/" + share, &st) != 0, errno == ENOENT,
          let url = URL(string: "smb://" + profile.server + "/" + share)
    else { cancel(); return }
    let attempt = attempts[share, default: 0]
    guard attempt < 3 else { cancel(); return }
    let options = NSMutableDictionary(dictionary: [
      kNAUIOptionKey: kNAUIOptionNoUI, kNetFSUseGuestKey: false,
      kNetFSAllowLoopbackKey: false
    ] as [String: Any])
    // Ask SMB to negotiate afresh instead of reusing a cached session.
    // NetFS still resolves the enrolled name and chooses the actual adapter.
    if let wired, let primary = network.primary, canPreferEthernet(profile, rows),
       wired.availableInterfaces.contains(where: { $0.name == primary && $0.type == .wiredEthernet }) {
      options[kNetFSForceNewSessionKey] = true
    }
    attempts[share] = attempt + 1
    after[share] = ProcessInfo.processInfo.systemUptime + [30.0, 90.0, 300.0][attempt]
    let result = NetFSMountURLAsync(url as CFURL, nil, nil, nil, options, nil,
                                    &request, .main) { [weak self] _, _, _ in
      guard let self, token == self.serial else { return }
      self.active = nil
      self.request = nil
    }
    if result != 0 {
      active = nil
      request = nil
    } else {
      DispatchQueue.main.asyncAfter(deadline: .now() + 20) { [weak self] in
        if self?.serial == token && self?.active != nil { self?.cancel() }
      }
    }
  }
}
