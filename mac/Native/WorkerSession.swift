import AppKit
import CoreWLAN
import Darwin
import Foundation
import Network
import ServiceManagement
import UniformTypeIdentifiers
import WebKit

// Match the dashboard's freshness policy. A missing readback is not a zero count.
func priorityReadback(_ frame: [String: Any], now: Double) -> Int? {
  guard let ts = frame["ts"] as? Double, (-10.0..<17.0).contains(now - ts),
        frame["processScanValid"] as? Bool == true,
        let control = frame["control"] as? [String: Any],
        let errors = control["errors"] as? [String], !errors.contains("offline")
  else { return nil }
  if let decisions = control["decisions"] as? [String: Any] {
    guard let count = decisions["confirmed"] as? Int, count >= 0 else { return nil }
    return count
  }
  return errors.isEmpty ? (control["active"] as? [String])?.count : nil
}

extension Asterlane {
  func send(_ command: [String: Any]) {
    guard let input = input, let data = try? JSONSerialization.data(withJSONObject: command) else {
      return
    }
    try? input.write(contentsOf: data + Data([10]))
  }
  func launch() {
    let task = Process()
    let out = Pipe()
    let stdin = Pipe()
    let py = base.appendingPathComponent("python/bin/python3.12").path
    guard FileManager.default.isExecutableFile(atPath: py) else {
      status.button?.title = "Asterlane · Python missing"
      return
    }
    task.executableURL = URL(fileURLWithPath: py)
    task.arguments = ["-IBu", base.appendingPathComponent("pulse.py").path]
    task.environment = [
      "PATH": "/usr/bin:/usr/sbin:/bin:/sbin", "HOME": NSHomeDirectory(), "LANG": "en_US.UTF-8",
    ]
    // Only a bundled dashboard can negotiate history deltas. Standalone readers
    // and the diagnostic full-frame mode keep the original JSON contract.
    if ProcessInfo.processInfo.environment["ASTERLANE_FULL_HISTORY"] != "1" {
      task.environment?["ASTERLANE_HISTORY_WIRE"] = "1"
    }
    task.environment?["ASTERLANE_LOGIN122"] = String(SMAppService.mainApp.status.rawValue)
    if CommandLine.arguments.contains("--test-local122") && !prefs.bool(forKey: "testedBuild68") {
      task.environment?["ASTERLANE_TEST122"] = "1"
      prefs.set(true, forKey: "testedBuild68")
    }
    for key in ["ASTERLANE_LOG", "ASTERLANE_ROOT", "ASTERLANE_PORT"] {
      if let value = ProcessInfo.processInfo.environment[key] { task.environment?[key] = value }
    }
    task.standardOutput = out
    task.standardInput = stdin
    task.standardError = FileHandle.nullDevice
    task.terminationHandler = { [weak self] t in
      DispatchQueue.main.async {
        guard let s = self, !s.exiting, s.proc === t else { return }
        s.status.button?.title = "Asterlane · restarting"
        s.input = nil
        s.proc = nil
        DispatchQueue.main.asyncAfter(deadline: .now() + 8) { if !s.exiting { s.launch() } }
      }
    }
    do { try task.run() } catch {
      status.button?.title = "Asterlane · start failed"
      return
    }
    launched = Date()
    proc = task
    input = stdin.fileHandleForWriting
    tick()
    DispatchQueue.global(qos: .utility).async {
      var capacity = [String: Int64]()
      TelemetryFrames.read(next: { out.fileHandleForReading.availableData }) { line, fields in
        let now = Int64(Date().timeIntervalSince1970)
        if now - (capacity["at"] ?? 0) >= 30 {
          capacity = ["at": now]
          if let v = try? FileManager.default.homeDirectoryForCurrentUser.resourceValues(
            forKeys: [
              .volumeAvailableCapacityForImportantUsageKey,
              .volumeAvailableCapacityForOpportunisticUsageKey,
            ])
          {
            capacity["important"] = v.volumeAvailableCapacityForImportantUsage
            capacity["opportunistic"] = v.volumeAvailableCapacityForOpportunisticUsage
          }
        }
        let measured = capacity
        DispatchQueue.main.async {
          guard !self.exiting, self.proc === task else { return }
          self.accept(line, fields, capacity: measured)
        }
      }
    }
  }
  func accept(_ line: Data, _ d: [String: Any], capacity: [String: Int64]) {
    if let router = d["broker"] as? [String: Any] {
      routingBusy =
        (router["handlers"] as? Int ?? 0) > 0 || (router["active"] as? Int ?? 0) > 0
        || (router["waiting"] as? [Any] ?? []).count > 0
    }
    recovery.sample(d)
    alarms.process(d)
    let visible = win.isVisible && !win.isMiniaturized && win.occlusionState.contains(.visible)
    let (draw, report) = composition.observe(
      d, visible, win.isKeyWindow, ProcessInfo.processInfo.systemUptime)
    var snapshot: [String: Any] = ["capacity": capacity]
    snapshot["login122"] = SMAppService.mainApp.status.rawValue
    snapshot["paused120"] = browser90.paused120()
    snapshot["resumeStatus120"] = browser90.outcome120
    snapshot["radio10"] = radio10.view()
    snapshot["composition"] = report
    snapshot["alerts"] = alarms.recent
    if !alarms.previewReport.isEmpty {
      snapshot["bannerTest"] = alarms.previewReport
      snapshot["bannerEvidence"] = alarms.previewEvidence
    }
    latest = TelemetryFrames.augment(line, decoded: d, fields: snapshot)
    liveCheck.observe(d, data: latest, base: base)
    lastTick = Date()
    held = d["held"] as? Bool ?? false
    let pressure = d["pressure"] as? String ?? "Unknown"
    let g = (d["gpu"] as? NSNumber)?.stringValue ?? "–"
    let cpu = (d["cpu"] as? NSNumber)?.intValue
    let space = (d["local"] as? [NSNumber])?.last?.doubleValue
    let lead = ((d["diagnosis"] as? [String: Any])?["findings"] as? [[String: Any]])?.first
    let level = lead?["level"] as? String ?? "gray"
    let headline = lead?["title"] as? String ?? ""
    let mark =
      level == "red"
      ? "🔴"
      : level == "amber"
        ? "🟠"
        : level == "violet" ? "🟣" : pressure == "Normal" ? "●" : pressure == "Elevated" ? "▲" : "!"
    // The menu bar has room for reserve only. The dashboard labels the trend interval.
    var charge = ""
    if let power = d["power"] as? [String: Any], let pct = power["level"] as? NSNumber,
      (0...100).contains(pct.doubleValue), let stamp = power["stamp"] as? Double,
      (0...90).contains(Date().timeIntervalSince1970 - stamp)
    {
      charge = pct.stringValue + "% "
    }
    let statusText =
      charge + "\(mark) \(pressure)  G \(g)%  "
      + (space.map { String(format: "%.1f GB", $0 / 1e9) } ?? "– GB") + (held ? "  Ⅱ" : "")
    let tip =
      "CPU \(cpu.map(String.init) ?? "–")% · GPU \(g)% · Memory \(pressure) · Battery "
      + (charge.isEmpty ? "unavailable" : charge.trimmingCharacters(in: .whitespaces))
    let ctrl = d["control"] as? [String: Any]
    let count = priorityReadback(d, now: Date().timeIntervalSince1970)
    let priority = count.map { String($0) + " lowered" } ?? "Priority readback unavailable"
    let state = (ctrl?["enabled"] as? Bool) == true ? "Auto" : "Observe"
    status.button?.toolTip =
      (space.map { String(format: "%.3f GB free now · ", $0 / 1e9) } ?? "") + headline + " · " + tip
      + " · " + state + " · " + priority
    let fullTitle = statusText + (count.map { $0 > 0 ? " ↓" + String($0) : "" } ?? "")
    if status.button?.image !== liveBadge { status.button?.image = liveBadge }
    if status.button?.title != fullTitle { status.button?.title = fullTitle }
    if report["sustained"] as? Bool == true {
      status.button?.toolTip?.append(" · WindowServer leads GPU time")
    }
    let trial = (d["intelligence"] as? [String: Any])?["active"] as? [String: Any]
    let start = trial?["start"] as? Int ?? 0
    let trialAge = Date().timeIntervalSince1970 - Double(start)
    let limiting =
      trial?["action"] as? String == "Limit redraws" && visible && !win.isKeyWindow
      && level != "red" && pressure == "Normal" && trialAge >= 0 && trialAge < 21
      && (ctrl?["enabled"] as? Bool) == true
    if !limiting { trialAck = 0 }
    if draw {
      if limiting && Date().timeIntervalSince(lastRedraw) < 5.8 {
        trialAck = start
      } else {
        lastRedraw = Date()
        refresh()
      }
    }
  }

}
