import AppKit
import Foundation

// Only this literal, fileless sample runs with administrator privileges.
// Neither the dashboard nor the unprivileged parser supplies shell arguments.
private enum PowerDiagnostic {
  static let sample = """
    do shell script "/usr/bin/powermetrics -n 1 -i 2000 -s cpu_power,gpu_power,ane_power -f plist | /usr/bin/base64" with administrator privileges
    """

  static func capture(base: URL) -> [String: String] {
    let failed = ["state": "unavailable"]
    guard let text = run(URL(fileURLWithPath: "/usr/bin/osascript"), ["-e", sample],
                         timeout: 112, limit: 380_000),
          let raw = Data(base64Encoded: text, options: .ignoreUnknownCharacters),
          !raw.isEmpty, raw.count <= 262_144,
          let parsed = run(base.appendingPathComponent("python/bin/python3.12"),
            ["-IBS", base.appendingPathComponent("asterlane_core/domains.py").path, "--parse"],
            input: raw, timeout: 5, limit: 2_048),
          let json = String(data: parsed, encoding: .utf8) else { return failed }
    return ["state": "finished", "reading": json]
  }

  private static func run(_ url: URL, _ args: [String], input: Data? = nil,
                          timeout: TimeInterval, limit: Int) -> Data? {
    let task = Process(), output = Pipe(), source = Pipe()
    task.executableURL = url
    task.arguments = args
    task.environment = ["PATH": "/usr/bin:/usr/sbin:/bin:/sbin", "HOME": NSHomeDirectory()]
    task.standardInput = input == nil ? FileHandle.nullDevice : source.fileHandleForReading
    task.standardOutput = output
    task.standardError = FileHandle.nullDevice
    do { try task.run() } catch { return nil }
    let deadline = DispatchWorkItem { if task.isRunning { task.terminate() } }
    DispatchQueue.global().asyncAfter(deadline: .now() + timeout, execute: deadline)
    defer {
      deadline.cancel()
      if task.isRunning { task.terminate() }
    }
    do {
      if let data = input {
        try source.fileHandleForReading.close()
        try source.fileHandleForWriting.write(contentsOf: data)
        try source.fileHandleForWriting.close()
      }
      var result = Data()
      while let block = try output.fileHandleForReading.read(upToCount: 16_384), !block.isEmpty {
        guard result.count + block.count <= limit else { return nil }
        result.append(block)
      }
      task.waitUntilExit()
      return task.terminationStatus == 0 ? result : nil
    } catch { return nil }
  }
}

extension Asterlane {
  func inspectComponentPower() {
    guard !checkingPower else { return }
    checkingPower = true
    guard win.isVisible, win.occlusionState.contains(.visible), !mini, !exiting,
          confirm("Take a two-second power sample?",
            "Apple powermetrics requires local administrator approval. Only processor, graphics and Neural Engine estimates are requested. No background access is granted. The result stays in this window.",
            "Request sample") else {
      checkingPower = false
      processFeedback("powerPaths.receive", ["state": "cancelled"])
      return
    }
    let resources = base
    DispatchQueue.global(qos: .utility).async {
      let result = PowerDiagnostic.capture(base: resources)
      DispatchQueue.main.async { [weak self] in
        guard let self else { return }
        self.checkingPower = false
        if !self.exiting { self.processFeedback("powerPaths.receive", result) }
      }
    }
  }
}
