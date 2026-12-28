import AppKit
import Darwin

// Identity is read from the kernel, never from a command string or a web page.
struct TaskIdentity: Equatable {
  let pid: pid_t
  let birth: UInt64
  let path: String
  let parent: pid_t
  static func read(_ pid: pid_t) -> TaskIdentity? {
    guard pid > 1, getuid() != 0 else { return nil }
    var b = proc_bsdinfo()
    var u = rusage_info_v4()
    var p = [CChar](repeating: 0, count: 4096)
    let n = Int32(MemoryLayout<proc_bsdinfo>.size)
    guard proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &b, n) == n,
      b.pbi_uid == getuid(), b.pbi_ruid == getuid(), b.pbi_status != 5,
      proc_pidpath(pid, &p, 4096) > 0
    else { return nil }
    let rc = withUnsafeMutablePointer(to: &u) {
      $0.withMemoryRebound(to: rusage_info_t?.self, capacity: 1) {
        proc_pid_rusage(pid, RUSAGE_INFO_V4, $0)
      }
    }
    guard rc == 0, u.ri_proc_start_abstime > 0 else { return nil }
    return TaskIdentity(
      pid: pid, birth: u.ri_proc_start_abstime, path: String(cString: p), parent: pid_t(b.pbi_ppid))
  }
  var title: String { (path as NSString).lastPathComponent }
  var app: NSRunningApplication? {
    guard let a = NSRunningApplication(processIdentifier: pid), a.activationPolicy == .regular,
      a.bundleURL?.pathExtension == "app", a.executableURL?.path == path
    else { return nil }
    return a
  }
  func restricted(_ pins: Set<pid_t>) -> String? {
    if NSRunningApplication(processIdentifier: pid)?.activationPolicy == .regular && app == nil {
      return "Application identity unavailable."
    }
    if pins.contains(pid) { return "Protected in Priorities. Remove protection there first." }
    if pid == getpid() || path.contains("/Asterlane.app/") || parent == getpid() {
      return "Asterlane components are protected."
    }
    let p = path.lowercased()
    let name = title.lowercased()
    if [
      "/system/", "/usr/libexec/", "/usr/sbin/", "/sbin/", "/library/apple/",
      "/library/systemextensions/", "/library/privilegedhelpertools/",
    ].contains(where: p.hasPrefix)
      || [
        "loginwindow", "launchd", "windowserver", "kernel_task", "finder", "dock", "systemuiserver",
        "securityd", "tccd", "trustd", "amfid", "syspolicyd", "sandboxd", "bird", "cloudd",
        "fileproviderd", "mdworker", "coreaudiod", "backupd", "sudo", "sshd", "ssh-agent",
      ].contains(name)
      || [
        "virtualization.framework", "endpointsecurity", "antivirus", "sentinelone", "crowdstrike",
        "falcon.app", "password.app", "keychain", "tailscale", "mullvad", "vpn", "malwarebytes",
        "firewall", "securityagent", "defender", "postgres", "mongod", "mysqld", "rsync",
        "backup.app", "/onedrive.app/", "/dropbox.app/",
      ].contains(where: p.contains)
    {
      return "Reserved system, security, storage or virtual machine service."
    }
    if parent == 1 && app == nil
      && (p.hasPrefix("/usr/") || p.hasPrefix("/bin/") || p.hasPrefix("/library/")
        || p.hasPrefix("/applications/utilities/"))
    {
      return "Managed system service."
    }
    return nil
  }
}
struct ExecutableFile: Equatable {
  let device: dev_t
  let inode: ino_t

  // Foundation can abbreviate /private/var differently from the kernel.
  static func canonical(_ path: String?) -> String? {
    guard let path, let resolved = realpath(path, nil) else { return nil }
    defer { free(resolved) }
    return String(cString: resolved)
  }

  static func read(_ path: String) -> ExecutableFile? {
    var info = stat()
    guard lstat(path, &info) == 0, info.st_mode & S_IFMT == S_IFREG else { return nil }
    return ExecutableFile(device: info.st_dev, inode: info.st_ino)
  }
}
struct ActionReceipt {
  let id: TaskIdentity
  let reopen: URL?
  let application: NSRunningApplication?
  let identifier: String?
  let file: ExecutableFile?
}
final class RecoveryActions {
  var readExecutable: (String) -> ExecutableFile? = ExecutableFile.read
  var lookupLimit: TimeInterval = 3
  private var pendingRead: UUID?
  private var reading = false

  // A filesystem request may wait on a mount or a permission dialog. Allow only
  // one outstanding read, even if the UI deadline expires before it returns.
  private func lookup(_ path: String, bundle: URL, identifier: String,
                      completion: @escaping (ExecutableFile?) -> Void) {
    guard !reading else { completion(nil); return }
    let request = UUID()
    pendingRead = request
    reading = true
    let read = readExecutable
    let deadline = DispatchTime.now() + lookupLimit
    DispatchQueue.main.asyncAfter(deadline: deadline) {
      guard self.pendingRead == request else { return }
      self.pendingRead = nil
      completion(nil)
    }
    DispatchQueue.global(qos: .userInitiated).async {
      let info = Bundle(url: bundle)
      let matches = info?.bundleIdentifier == identifier && ExecutableFile.canonical(info?.executableURL?.path) == path
      let result = matches ? read(path) : nil
      DispatchQueue.main.async {
        self.reading = false
        guard self.pendingRead == request else { return }
        self.pendingRead = nil
        completion(DispatchTime.now() < deadline ? result : nil)
      }
    }
  }
  var paused = [pid_t: TaskIdentity]()
  func stopped(_ target: TaskIdentity) -> Bool? {
    var b = proc_bsdinfo()
    let n = Int32(MemoryLayout<proc_bsdinfo>.size)
    guard proc_pidinfo(target.pid, PROC_PIDTBSDINFO, 0, &b, n) == n,
      TaskIdentity.read(target.pid) == target
    else { return nil }
    return b.pbi_status == 4
  }
  func restorePauses() {
    for (pid, id) in paused where stopped(id) == true { _ = Darwin.kill(pid, SIGCONT) }
    paused.removeAll()
  }
  var busy = false
  var pins = Set<pid_t>()
  var snapshot = [String: String]()
  var last = Date.distantPast
  var confirm: (String, String, String) -> Bool = { _, _, _ in false }
  var notify: ([String: String]) -> Void = { _ in }
  var report: ([String: String]) -> Void = { _ in }
  func sample(_ s: [String: Any]) {
    guard let c = s["control"] as? [String: Any], let t = s["ts"] as? NSNumber else {
      last = .distantPast
      return
    }
    last = Date(timeIntervalSince1970: t.doubleValue)
    pins = Set((c["pins"] as? [NSNumber] ?? []).map { $0.int32Value })
    snapshot = c["ids"] as? [String: String] ?? [:]
  }
  func problem(_ pid: pid_t, _ birth: UInt64) -> String? {
    if abs(last.timeIntervalSinceNow) > 12 || snapshot[String(pid)] != String(birth) {
      return "Reading expired. Select a current process."
    }
    guard let id = TaskIdentity.read(pid), id.birth == birth else {
      return "The original process is gone or its identity changed."
    }
    return id.restricted(pins)
  }
  func handle(_ value: String) {
    let parts = value.split(separator: "/", omittingEmptySubsequences: false)
    guard parts.count == 3, let pid = pid_t(parts[1]), pid > 1, let birth = UInt64(parts[2]) else {
      return
    }
    let op = String(parts[0])
    let token = "\(pid)/\(birth)"
    let id = TaskIdentity.read(pid)
    let reason = problem(pid, birth)
    if op == "inspect" {
      notify([
        "token": token, "reason": reason ?? "", "app": id?.app == nil ? "0" : "1",
        "name": id?.title ?? "Unavailable",
      ])
      return
    }
    let names = [
      "pause": "Pause", "resume": "Resume", "stop": "Quit", "force": "Force kill",
      "restart": "Restart", "hardRestart": "Force restart",
    ]
    guard let label = names[op], !busy else { return }
    func emit(_ text: String, _ phase: String) {
      self.report(["token": token, "action": label, "status": text, "phase": phase])
    }
    guard let target = id, reason == nil, target.birth == birth else {
      emit(reason ?? "Target unavailable", "blocked")
      return
    }
    if op == "pause" || op == "resume" {
      let pause = op == "pause"
      guard !target.path.hasSuffix("/AI/Weights/Qwen4-GGUF/llama-server") else {
        emit("Use the coordinated Qwen pause or resume control.", "blocked")
        return
      }
      guard stopped(target) == !pause else {
        emit("Target state changed. Refresh and retry.", "blocked")
        return
      }
      busy = true
      guard
        confirm(
          "\(label) \(target.title) · PID \(pid)?",
          target.path
            + (pause
              ? "\n\nPauses this process only. Memory stays allocated. Locks, writes and requests can stall. A normal Asterlane quit resumes this pause."
              : "\n\nContinue this stopped process."),
          label)
      else {
        busy = false
        emit("Canceled.", "canceled")
        return
      }
      guard problem(pid, birth) == nil, stopped(target) == !pause,
        Darwin.kill(pid, pause ? SIGSTOP : SIGCONT) == 0
      else {
        busy = false
        emit("Identity, state or permissions changed.", "blocked")
        return
      }
      if pause { paused[pid] = target } else { paused.removeValue(forKey: pid) }
      DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) {
        self.busy = false
        if self.stopped(target) == pause {
          emit(pause ? "Paused and verified." : "Resumed and verified.", "verified")
        } else {
          emit("State change could not be verified.", "blocked")
        }
      }
      return
    }
    let force = op == "force" || op == "hardRestart"
    let restart = op == "restart" || op == "hardRestart"
    let app = target.app
    let url = app?.bundleURL
    let identifier = app?.bundleIdentifier
    busy = true
    let receipt = ActionReceipt(id: target, reopen: restart ? url : nil,
                                application: app, identifier: identifier, file: nil)
    guard restart else {
      confirmExit(receipt, force: force, label: label, emit: emit)
      return
    }
    guard let url, let identifier else {
      busy = false
      emit("Only a recognized application can reopen.", "blocked")
      return
    }
    lookup(target.path, bundle: url, identifier: identifier) { file in
      guard let file, self.problem(pid, birth) == nil, TaskIdentity.read(pid) == target,
        target.app?.bundleURL == url, target.app?.bundleIdentifier == identifier else {
        self.busy = false
        emit("Restart check expired or identity unavailable. No signal sent.", "blocked")
        return
      }
      let checked = ActionReceipt(id: target, reopen: url, application: app,
                                  identifier: identifier, file: file)
      self.confirmExit(checked, force: force, label: label, emit: emit)
    }
  }

  private func confirmExit(_ receipt: ActionReceipt, force: Bool, label: String,
                           emit: @escaping (String, String) -> Void) {
    let target = receipt.id, pid = target.pid, app = receipt.application
    let restart = receipt.reopen != nil
    let scope =
      app == nil
      ? "Only this PID will be signaled. Children can remain running."
      : "Quitting this application can close all of its windows and interrupt its jobs."
    let danger =
      force
      ? "Immediate termination can discard unsaved changes and interrupt writes."
      : "Save changes first. An app can ask you to save or refuse to quit. A command-line process receives SIGTERM."
    let extra =
      restart
      ? " Asterlane will reopen the same app after a confirmed exit. Session restoration depends on the app."
      : ""
    guard
      confirm(
        "\(label) \(target.title) · PID \(pid)?", "\(target.path)\n\n\(scope) \(danger)\(extra)",
        label)
    else {
      busy = false
      emit("Canceled. No signal sent.", "canceled")
      return
    }
    guard let url = receipt.reopen else {
      terminate(receipt, force: force, emit: emit)
      return
    }
    guard let original = receipt.file, let identifier = receipt.identifier else {
      busy = false
      emit("Missing restart identity. No signal sent.", "blocked")
      return
    }
    lookup(target.path, bundle: url, identifier: identifier) { current in
      guard current == original else {
        self.busy = false
        emit("Restart check expired or executable changed. No signal sent.", "blocked")
        return
      }
      self.terminate(receipt, force: force, emit: emit)
    }
  }

  private func terminate(_ receipt: ActionReceipt, force: Bool,
                         emit: @escaping (String, String) -> Void) {
    let target = receipt.id, pid = target.pid, app = receipt.application
    guard problem(pid, target.birth) == nil, TaskIdentity.read(pid) == target,
      app?.isTerminated != true, app?.bundleURL == target.app?.bundleURL,
      receipt.identifier == target.app?.bundleIdentifier else {
      busy = false
      emit("Identity or protection changed. No signal sent.", "blocked")
      return
    }
    guard force || stopped(target) == false else {
      busy = false
      emit("Confirm the process is running before requesting a graceful exit.", "blocked")
      return
    }
    let ok: Bool
    if let app = app {
      ok = force ? app.forceTerminate() : app.terminate()
    } else {
      ok = TaskIdentity.read(pid) == target && Darwin.kill(pid, force ? SIGKILL : SIGTERM) == 0
    }
    if !ok {
      busy = false
      emit("Request refused or target changed. Refresh the map.", "blocked")
      return
    }
    emit("Waiting for the original process to exit…", "waiting")
    wait(receipt, Date().addingTimeInterval(force ? 6 : 15), emit)
  }
  private func wait(
    _ receipt: ActionReceipt, _ deadline: Date, _ emit: @escaping (String, String) -> Void
  ) {
    let pid = receipt.id.pid
    let gone =
      (Darwin.kill(pid, 0) == -1 && errno == ESRCH) || receipt.application?.isTerminated == true
      || TaskIdentity.read(pid).map { $0.birth != receipt.id.birth } == true
    if !gone {
      if Date() >= deadline {
        busy = false
        emit(
          "Exit unconfirmed. Check for a save prompt or choose Force kill. No escalation was sent.",
          "timeout")
        return
      }
      DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { self.wait(receipt, deadline, emit) }
      return
    }
    guard let url = receipt.reopen else {
      busy = false
      emit("Original process exited. A supervisor may start a replacement.", "exited")
      return
    }
    guard let original = receipt.file, let identifier = receipt.identifier else {
      busy = false
      emit("Exited. Missing restart identity.", "blocked")
      return
    }
    lookup(receipt.id.path, bundle: url, identifier: identifier) { file in
      guard file == original else {
        self.busy = false
        emit("Exited. Application could not be verified, so it was not reopened.", "blocked")
        return
      }
      self.reopen(receipt, at: url, emit: emit)
    }
  }

  private func reopen(_ receipt: ActionReceipt, at url: URL,
                      emit: @escaping (String, String) -> Void) {
    let pid = receipt.id.pid
    if let active = NSWorkspace.shared.runningApplications.first(where: {
      $0.bundleURL == url && !$0.isTerminated && $0.processIdentifier != pid
    }) {
      busy = false
      emit("Exited. An instance already exists at PID \(active.processIdentifier).", "existing")
      return
    }
    let cfg = NSWorkspace.OpenConfiguration()
    cfg.createsNewApplicationInstance = false
    cfg.activates = false
    NSWorkspace.shared.openApplication(at: url, configuration: cfg) { app, error in
      DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
        self.busy = false
        guard error == nil, let newApp = app, !newApp.isTerminated,
          newApp.bundleURL == url, newApp.bundleIdentifier == receipt.identifier,
          let current = TaskIdentity.read(newApp.processIdentifier), current.path == receipt.id.path,
          current.birth != receipt.id.birth
        else {
          emit("Original exited. Could not verify a running replacement.", "blocked")
          return
        }
        emit(
          "Reopened and verified PID \(newApp.processIdentifier). Check app responsiveness.",
          "reopened")
      }
    }
  }
}
