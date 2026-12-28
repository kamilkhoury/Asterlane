import AppKit
import Darwin

// Run only as a supervised helper. Never emit an inventory to a terminal or regular file.
let parent = getppid()
let output = STDOUT_FILENO
var descriptor = stat()
guard CommandLine.arguments.dropFirst() == ["--observe"], parent > 1,
      fstat(output, &descriptor) == 0, descriptor.st_mode & S_IFMT == S_IFIFO,
      fcntl(output, F_SETFL, O_NONBLOCK) == 0 else { exit(64) }
signal(SIGPIPE, SIG_IGN)

func send(_ record: [String: Any]) {
  guard var data = try? JSONSerialization.data(withJSONObject: record) else { exit(65) }
  data.append(0x0a)
  data.withUnsafeBytes { bytes in
    var offset = 0
    while offset < bytes.count {
      guard getppid() == parent else { exit(0) }
      let n = Darwin.write(output, bytes.baseAddress!.advanced(by: offset), bytes.count - offset)
      if n > 0 {
        offset += n
      } else if n < 0 && errno == EAGAIN {
        // A wedged reader must not leave a blocked helper behind.
        var pipe = pollfd(fd: output, events: Int16(POLLOUT), revents: 0)
        guard poll(&pipe, 1, 500) == 1, pipe.revents & Int16(POLLOUT) != 0 else { exit(0) }
      } else if n == 0 || errno != EINTR {
        exit(0)
      }
    }
  }
}

func describeApp(_ app: NSRunningApplication) -> [String: Any] {
  let name = (app.localizedName ?? "").unicodeScalars.prefix(96).map { scalar -> Unicode.Scalar in
    switch scalar.properties.generalCategory {
    case .spaceSeparator: return " "
    case .control, .format, .surrogate, .privateUse, .unassigned, .lineSeparator, .paragraphSeparator:
      return "�"
    default: return scalar
    }
  }
  let bundle = app.bundleIdentifier ?? ""
  let allowed = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_")
  let valid = bundle.utf8.count <= 160 && bundle.unicodeScalars.allSatisfy { allowed.contains($0) }
  let start = app.launchDate?.timeIntervalSince1970
  let stamp = start.flatMap { $0 > 0 && $0 <= Date().timeIntervalSince1970 ? $0 : nil }
  return [
    "pid": app.processIdentifier, "name": String(String.UnicodeScalarView(name)),
    "bundle": valid ? bundle : "", "active": app.isActive,
    "start": stamp.map { $0 as Any } ?? NSNull()
  ]
}

final class Session {
  private let topology = Topology()
  private let workspace = NSWorkspace.shared
  private var known = [NSRunningApplication: [String: Any]]()
  private var events = [[String: Any]]()
  private var dropped = 0
  private var seq = 0
  private var pending = false
  private var monitor: NSKeyValueObservation?
  private var activation: NSObjectProtocol?

  func start() {
    // Indexed KVO notifications contain only the changed subset. Reconcile the full list.
    monitor = workspace.observe(\.runningApplications) { [weak self] source, _ in
      self?.reconcile(source.runningApplications)
      self?.schedule()
    }
    activation = workspace.notificationCenter.addObserver(
      forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
    ) { [weak self] _ in self?.schedule() }
    publish()
    Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in self?.publish() }
  }

  private func schedule() {
    guard !pending else { return }
    pending = true
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
      if self.pending { self.publish() }
    }
  }

  private func record(_ kind: String, _ app: [String: Any]) {
    guard events.count < 64 else { dropped += 1; return }
    events.append(["kind": kind, "ts": Date().timeIntervalSince1970, "app": app])
  }

  // Compare application objects, not PIDs. Keep the last good identity for exits.
  private func reconcile(_ apps: [NSRunningApplication]) {
    var next = [NSRunningApplication: [String: Any]]()
    var seen = Set<pid_t>()
    for app in apps {
      let pid = app.processIdentifier
      guard pid > 0, pid != getpid(), seen.insert(pid).inserted else { continue }
      next[app] = describeApp(app)
    }
    if seq > 0 {
      for (app, row) in known where next[app] == nil { record("exit", row) }
      for (app, row) in next where known[app] == nil { record("launch", row) }
    }
    known = next
  }

  private func publish() {
    pending = false
    guard getppid() == parent else { exit(0) }
    reconcile(workspace.runningApplications)
    let ordered = known.keys.sorted {
      if $0.isActive != $1.isActive { return $0.isActive }
      return $0.processIdentifier < $1.processIdentifier
    }
    let rows = ordered.prefix(256).compactMap { known[$0] }
    seq += 1
    send(["version": 1, "seq": seq, "ts": Date().timeIntervalSince1970, "apps": rows,
          "topology": topology.snapshot(), "events": events, "omitted": known.count - rows.count, "dropped": dropped])
    events.removeAll(keepingCapacity: true)
  }
}

let session = Session()
session.start()
RunLoop.main.run()
