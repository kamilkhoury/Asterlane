import Foundation
import Darwin
import Security

/// Only the provisioned companion in the signed application can publish topology.
final class Topology {
  private static let entitlement = "com.apple.developer.networking.topology-observation"
  private var pending = false
  private var last = -Double.infinity
  private var value: [String: Any] = ["authorized": true]

  private static func trustedParent(_ pid: pid_t) -> Bool {
    guard getuid() != 0, pid > 1, let task = SecTaskCreateFromSelf(nil),
      SecTaskCopyValueForEntitlement(task, entitlement as CFString, nil) as? Bool == true,
      let team = SecTaskCopyValueForEntitlement(
        task, "com.apple.developer.team-identifier" as CFString, nil) as? String,
      team.range(of: "^[A-Z0-9]{10}$", options: .regularExpression) != nil else { return false }
    let contents = Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent()
    var info = proc_bsdinfo()
    var path = [CChar](repeating: 0, count: 4096)
    let size = Int32(MemoryLayout<proc_bsdinfo>.size)
    guard proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, size) == size,
      info.pbi_uid == getuid(), proc_pidpath(pid, &path, 4096) > 0,
      String(cString: path) == contents.appendingPathComponent("Resources/python/bin/python3.12").path,
      proc_pidpath(pid_t(info.pbi_ppid), &path, 4096) > 0,
      String(cString: path) == contents.appendingPathComponent("MacOS/Asterlane").path else { return false }
    var code: SecCode?
    var req: SecRequirement?
    let attrs = [kSecGuestAttributePid as String: info.pbi_ppid] as CFDictionary
    let rule = "anchor apple generic and identifier \"local.asterlane.monitor\" and certificate leaf[subject.OU] = \"\(team)\""
    return SecCodeCopyGuestWithAttributes(nil, attrs, [], &code) == errSecSuccess &&
      SecRequirementCreateWithString(rule as CFString, [], &req) == errSecSuccess &&
      code != nil && req != nil && SecCodeCheckValidity(code!, [], req) == errSecSuccess
  }

  private let authorized = trustedParent(getppid())
  func snapshot() -> [String: Any] {
    guard authorized else { return ["authorized": false] }
    let now = ProcessInfo.processInfo.systemUptime
    if !pending && now - last >= 2.5 {
      last = now
      pending = true
      DispatchQueue.global(qos: .utility).async {
        let sample = Self.measure()
        DispatchQueue.main.async {
          self.value = sample
          self.pending = false
        }
      }
    }
    if let t = value["ts"] as? Double, Date().timeIntervalSince1970 - t > 5 {
      value = ["authorized": true]
    }
    return value
  }

  private static func measure() -> [String: Any] {
    var sample: [String: Any] = ["authorized": true, "ts": Date().timeIntervalSince1970]
    if let arp = neighbors() { sample["arp"] = arp }
    if let tcp = sockets() { sample["tcp"] = tcp }
    return sample
  }

  private static func neighbors() -> String? {
    var query: [Int32] = [CTL_NET, PF_ROUTE, 0, AF_INET, NET_RT_FLAGS, RTF_LLINFO]
    var size = 0
    guard sysctl(&query, 6, nil, &size, nil, 0) == 0, size > 0, size <= 2_097_152 else { return nil }
    var data = Data(count: size)
    guard data.withUnsafeMutableBytes({ sysctl(&query, 6, $0.baseAddress, &size, nil, 0) }) == 0,
      size <= data.count else { return nil }
    return parse(data.prefix(size))
  }

  // Darwin routing messages have a variable-length sockaddr vector aligned to 4 bytes.
  static func parse(_ data: Data) -> String? {
    let header = MemoryLayout<rt_msghdr>.size
    var lines = [String]()
    var offset = 0
    while offset < data.count {
      guard data.count - offset >= header else { return nil }
      let h = data.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: offset, as: rt_msghdr.self) }
      let end = offset + Int(h.rtm_msglen)
      guard end >= offset + header, end <= data.count, h.rtm_version == RTM_VERSION else { return nil }
      defer { offset = end }
      guard h.rtm_addrs & (RTA_DST | RTA_GATEWAY) == (RTA_DST | RTA_GATEWAY) else { continue }
      let dst = offset + header
      guard dst + 8 <= end, data[dst] >= 8, data[dst+1] == AF_INET else { continue }
      let gw = dst + ((Int(data[dst]) + 3) & ~3)
      guard gw + 8 <= end, data[gw+1] == AF_LINK, gw + Int(data[gw]) <= end else { continue }
      let mac = gw + 8 + Int(data[gw+5])
      guard data[gw+6] == 6, mac + 6 <= gw + Int(data[gw]) else { continue }
      var name = [CChar](repeating: 0, count: Int(IF_NAMESIZE))
      guard if_indextoname(UInt32(h.rtm_index), &name) != nil else { continue }
      let ip = data[dst+4..<dst+8].map(String.init).joined(separator: ".")
      let address = data[mac..<mac+6].map { String(format: "%02x", $0) }.joined(separator: ":")
      lines.append("? (\(ip)) at \(address) on \(String(cString: name))")
      if lines.count > 1024 { return nil }
    }
    return lines.isEmpty ? nil : lines.joined(separator: "\n")
  }

  // A system tool returning success without a table is still unavailable.
  private static func sockets() -> String? {
    let task = Process(), pipe = Pipe()
    task.executableURL = URL(fileURLWithPath: "/usr/sbin/netstat")
    task.arguments = ["-anWvl", "-p", "tcp"]
    task.environment = ["LC_ALL": "C", "PATH": "/usr/bin:/usr/sbin:/bin:/sbin"]
    task.standardInput = FileHandle.nullDevice
    task.standardError = FileHandle.nullDevice
    task.standardOutput = pipe
    do { try task.run() } catch { return nil }
    let reader = pipe.fileHandleForReading
    defer {
      try? reader.close()
      if task.isRunning { task.terminate() }
    }
    var data = Data()
    let limit = ProcessInfo.processInfo.systemUptime + 0.8
    var fd = pollfd(fd: reader.fileDescriptor, events: Int16(POLLIN), revents: 0)
    while data.count < 2_097_152 && ProcessInfo.processInfo.systemUptime < limit {
      let n = poll(&fd, 1, 80)
      if n == 0 { continue }
      guard n > 0 else { return nil }
      let bytes = reader.availableData
      if bytes.isEmpty {
        guard !data.isEmpty else { return nil }
        while task.isRunning && ProcessInfo.processInfo.systemUptime < limit { usleep(1000) }
        guard !task.isRunning, task.terminationStatus == 0 else { return nil }
        return minimalTCP(String(decoding: data, as: UTF8.self))
      }
      data.append(bytes)
    }
    return nil
  }

  // Retain only the fields needed for LAN counts. Never include process details.
  static func minimalTCP(_ raw: String) -> String? {
    var lines = [String]()
    var listener = false
    for line in raw.split(separator: "\n") {
      let fields = line.split(whereSeparator: { $0.isWhitespace })
      guard fields.count >= 6, fields[0].hasPrefix("tcp") else { continue }
      if fields[5] != "ESTABLISHED" {
        guard !listener, fields[5] == "LISTEN" else { continue }
        listener = true
      }
      lines.append(fields.prefix(6).joined(separator: " "))
      if lines.count > 1024 { return nil }
    }
    let text = lines.joined(separator: "\n")
    return !text.isEmpty && text.utf8.count <= 131072 ? text : nil
  }
}
