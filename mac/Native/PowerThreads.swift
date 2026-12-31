import AppKit
import Darwin
import WebKit

// CPU time only. These counters never sample stacks or suspend the target.
enum PowerThreads {
  private static let queue = DispatchQueue(label: "Asterlane.ThreadTime", qos: .utility)
  private static var nextStart = 0.0

  static func read(_ target: TaskIdentity) -> [UInt64: UInt64]? {
    guard TaskIdentity.read(target.pid) == target else { return nil }
    // PROC_PIDLISTTHREADIDS. Unknown selectors fail closed. Never return Mach ports.
    var ids = [UInt64](repeating: 0, count: 513)
    let count = ids.withUnsafeMutableBytes {
      proc_pidinfo(target.pid, 28, 0, $0.baseAddress, Int32($0.count))
    }
    guard count > 0, count % 8 == 0, count < 513 * 8 else { return nil }
    var times = [UInt64: UInt64]()
    for id in ids.prefix(Int(count) / 8) where id > 0 {
      var item = proc_threadinfo()
      let size = Int32(MemoryLayout.size(ofValue: item))
      if proc_pidinfo(target.pid, PROC_PIDTHREADID64INFO, id, &item, size) == size {
        times[id] = item.pth_user_time + item.pth_system_time
      }
    }
    guard !times.isEmpty, TaskIdentity.read(target.pid) == target else { return nil }
    return times
  }

  static func measure(_ target: TaskIdentity, done: @escaping ([String: String]) -> Void) {
    queue.async {
      let start = ProcessInfo.processInfo.systemUptime
      guard start >= nextStart else { return done([:]) }
      nextStart = start + 2
      guard let before = read(target) else { return done([:]) }
      queue.asyncAfter(deadline: .now() + 0.75) {
        guard let after = read(target) else { return done([:]) }
        let duration = ProcessInfo.processInfo.systemUptime - start
        guard (0.70...2.5).contains(duration) else { return done([:]) }
        let paired = after.compactMap { id, total -> (UInt64, UInt64)? in
          guard let prior = before[id], total >= prior else { return nil }
          return (id, total - prior)
        }.sorted { $0.1 > $1.1 }
        guard !paired.isEmpty else { return done([:]) }
        done(["ms": String(Int(duration * 1000)), "paired": String(paired.count),
              "rows": paired.prefix(5).map { "\($0.0)/\($0.1)" }.joined(separator: ",")])
      }
    }
  }
}

extension Asterlane {
  func inspectPowerThreads143(_ value: String) {
    let parts = value.split(separator: "/", omittingEmptySubsequences: false)
    guard win.isVisible, win.occlusionState.contains(.visible), !mini,
      value.utf8.count <= 64, parts.count == 3, let pid = pid_t(parts[0]),
      let birth = UInt64(parts[1]), let request = UInt64(parts[2]),
      let target = TaskIdentity.read(pid), target.birth == birth else { return }
    PowerThreads.measure(target) { [weak self] result in
      DispatchQueue.main.async {
        guard let self, self.win.isVisible, !self.mini else { return }
        var payload = result
        payload["request"] = String(request)
        self.processFeedback("powerWork143.receive", payload)
      }
    }
  }
}
