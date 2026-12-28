import AppKit
import CoreAudio

// Read only the default routes used for the preview. Never retain device names.
struct PreviewOutput {
  let route: UInt32?
  let gain: Float?
  let muted: Bool?

  static func read(_ device: UInt32, _ key: UInt32,
                   _ scope: UInt32 = kAudioObjectPropertyScopeGlobal) -> UInt32? {
    var address = AudioObjectPropertyAddress(mSelector: key, mScope: scope,
                                           mElement: kAudioObjectPropertyElementMain)
    var value: UInt32 = 0
    var size: UInt32 = 4
    guard device != 0, AudioObjectGetPropertyData(device, &address, 0, nil, &size, &value) == noErr,
          size == 4 else { return nil }
    return value
  }

  static func current() -> PreviewOutput {
    let id = read(UInt32(kAudioObjectSystemObject), kAudioHardwarePropertyDefaultOutputDevice)
    let raw = read(id ?? 0, kAudioDevicePropertyVolumeScalar, kAudioDevicePropertyScopeOutput)
    let volume = raw.map { Float(bitPattern: $0) }.flatMap { (0...1).contains($0) ? $0 : nil }
    let mute = read(id ?? 0, kAudioDevicePropertyMute, kAudioDevicePropertyScopeOutput)
    return PreviewOutput(route: id == 0 ? nil : id, gain: volume, muted: mute.map { $0 != 0 })
  }

  static func idle() -> Bool {
    let routes = [kAudioHardwarePropertyDefaultOutputDevice,
                  kAudioHardwarePropertyDefaultSystemOutputDevice,
                  kAudioHardwarePropertyDefaultInputDevice]
    return routes.allSatisfy { route in
      guard let id = read(UInt32(kAudioObjectSystemObject), route) else { return false }
      return read(id, kAudioDevicePropertyDeviceIsRunningSomewhere) == 0
    }
  }

  var label: String {
    let level = gain.map { String(format: "%.1f%%", $0 * 100) } ?? "volume unavailable"
    return level + (muted.map { $0 ? " muted" : " unmuted" } ?? " mute unknown")
  }

  func comparison(_ end: PreviewOutput) -> String {
    guard let route, let other = end.route else { return "Output route unknown" }
    let state = route == other ? "Same output" : "Output changed"
    return state + " · " + label + " → " + end.label
  }
}

struct BannerObservation {
  static let offsets = [500, 4000, 7500]
  let target: Int
  let elapsed: Int
  let issues: [String]
  var observed: Bool { elapsed < 8000 && issues.isEmpty }
  var onTime: Bool { elapsed < 8000 && abs(elapsed - target) < 450 }
  var line: String {
    let status = elapsed >= 8000 ? "expired" : (observed ? "visible" : issues.joined(separator: ", "))
    let timing = onTime ? "on time" : "outside tolerance"
    return "\(target) ms → \(elapsed) ms · \(status) · \(timing)"
  }
}


struct Alarm {
  let id: String
  let title: String
  let message: String
  let rank: Int
}

/// Require sustained host pressure in both sampling time and receipt time.
/// A queue of old frames arriving together cannot establish a live warning.
struct HostMemoryWatch {
  static let id = "memory-elevated"
  private var lastStamp = -Double.infinity
  private var lastReceipt = -Double.infinity
  private var start: (pressure: String, stamp: Double, receipt: Double)?
  private(set) var active = false

  mutating func observe(_ sample: [String: Any], findings: [[String: String]],
                        now: TimeInterval, uptime: TimeInterval) -> Alarm? {
    guard let stamp = (sample["ts"] as? NSNumber)?.doubleValue,
          (0.0..<17.0).contains(now - stamp), stamp > lastStamp else { return nil }
    defer {
      lastStamp = stamp
      lastReceipt = uptime
    }
    let memory = findings.filter { $0["key"] == "memory" }
    guard let pressure = sample["pressure"] as? String,
          (pressure == "Normal" && memory.isEmpty)
            || (pressure == "Elevated" && memory.count == 1 && memory[0]["level"] == "amber")
    else {
      start = nil
      return nil
    }
    if start?.pressure != pressure || stamp - lastStamp > 16 || uptime - lastReceipt > 16 {
      start = (pressure, stamp, uptime)
      return nil
    }
    guard let start, stamp - start.stamp >= 10, uptime - start.receipt >= 10 else { return nil }
    active = pressure == "Elevated"
    guard active else { return nil }
    return Alarm(id: Self.id, title: "Elevated host memory pressure",
                 message: "Pressure has stayed elevated for at least 10 seconds. Review memory use before starting more work.",
                 rank: 60)
  }
}

struct AlertPolicy {
  private var memory = HostMemoryWatch()
  private var next = [String: TimeInterval]()
  private var quietUntil = [String: TimeInterval]()
  private var lastSeen = [String: TimeInterval]()
  private var lastChime: TimeInterval = -1000
  mutating func memoryWarning(_ sample: [String: Any], findings: [[String: String]],
                              now: TimeInterval, uptime: TimeInterval) -> Alarm? {
    let wasActive = memory.active
    let warning = memory.observe(sample, findings: findings, now: now, uptime: uptime)
    // Only a confirmed return to normal ends an acknowledged episode.
    if wasActive && !memory.active { next[HostMemoryWatch.id] = nil }
    return warning
  }
  mutating func deferAlert(_ id: String, until: TimeInterval) { next[id] = until }
  mutating func evaluate(_ alerts: [Alarm], now: TimeInterval, minutes: Int) -> (Alarm?, Bool) {
    quietUntil = quietUntil.filter { $0.value > now }
    for (id, t) in lastSeen where now - t >= 45 {
      if id == HostMemoryWatch.id && memory.active { continue }
      next[id] = nil
      lastSeen[id] = nil
    }
    for a in alerts { lastSeen[a.id] = now }
    let visible = alerts.filter { alert in
      let id = alert.id
      // Fresh evidence may restore the visual after a gap without repeating the notification.
      let restored = id == HostMemoryWatch.id && memory.active && next[id] != Double.infinity
      return quietUntil[id] == nil && ((next[id] ?? 0) <= now || presented.contains(id) || restored)
    }.sorted { $0.rank > $1.rank }
    guard let top = visible.first else {
      presented = []
      return (nil, false)
    }
    presented = [top.id]
    let visualOnly = top.id == HostMemoryWatch.id
    let due =
      now >= (next[top.id] ?? 0)
      && (visualOnly || now - lastChime >= 12 || (top.rank >= 100 && next[top.id] == nil))
    if due {
      if !visualOnly { lastChime = now }
      next[top.id] = now + Double(minutes) * 60
    }
    return (top, due)
  }
  private var presented = Set<String>()
  mutating func dismiss(_ id: String, until: TimeInterval) {
    presented.remove(id)
    if until.isFinite { quietUntil[id] = until }
    deferAlert(id, until: until)
  }
}
final class Alarms: NSObject {
  var recoveryUntil = 0.0
  var wasLow = false
  var policy = AlertPolicy()
  var panel: NSPanel?
  let heading = NSTextField(wrappingLabelWithString: "")
  let action = NSTextField(wrappingLabelWithString: "")
  var shown: Alarm?
  var inspect: (() -> Void)?
  let tone = NSSound(named: NSSound.Name("Glass"))
  var preview = false
  private var previewID = 0
  private(set) var previewReport = ""
  var recent = [[String: Any]]()
  func record(_ msg: String) {
    recent.insert(["time": Int(Date().timeIntervalSince1970), "text": msg], at: 0)
    if recent.count > 20 { recent.removeLast() }
  }
  func makePanel() {
    let p = NSPanel(
      contentRect: NSRect(x: 0, y: 0, width: 408, height: 176),
      styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
    p.level = .statusBar
    p.isFloatingPanel = true
    p.hidesOnDeactivate = false
    p.isReleasedWhenClosed = false
    p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
    p.appearance = NSAppearance(named: .darkAqua)
    p.isOpaque = false
    p.backgroundColor = .clear
    p.hasShadow = true
    p.isMovableByWindowBackground = true
    let content = NSView(frame: p.contentView!.bounds)
    content.wantsLayer = true
    content.layer?.cornerRadius = 16
    content.layer?.backgroundColor =
      NSColor(calibratedRed: 0.08, green: 0.11, blue: 0.16, alpha: 0.99).cgColor
    content.layer?.borderWidth = 1.5
    heading.frame = NSRect(x: 18, y: 105, width: 372, height: 55)
    heading.font = .systemFont(ofSize: 17, weight: .bold)
    action.frame = NSRect(x: 18, y: 49, width: 372, height: 58)
    action.font = .systemFont(ofSize: 14)
    action.textColor = .white
    content.addSubview(heading)
    content.addSubview(action)
    for (index, item) in [
      ("Inspect", #selector(open)), ("Quiet 5 min", #selector(snooze)),
      ("Acknowledge", #selector(ack)),
    ].enumerated() {
      let btn = NSButton(title: item.0, target: self, action: item.1)
      btn.frame = NSRect(x: 12 + index * 127, y: 12, width: 126, height: 30)
      content.addSubview(btn)
    }
    p.contentView = content
    panel = p
  }
  func display(_ a: Alarm, chime: Bool) {
    if panel == nil { makePanel() }
    guard let p = panel else { return }
    let color: NSColor =
      a.id == "recovering" ? .systemGreen : (a.rank >= 80 ? .systemRed : .systemOrange)
    p.contentView?.layer?.borderColor = color.cgColor
    heading.textColor = color
    heading.stringValue = "ASTERLANE  ·  " + a.title
    action.stringValue = a.message
    if !p.isVisible || shown?.id != a.id {
      if let f =
        (NSScreen.screens.first { $0.frame.contains(NSEvent.mouseLocation) } ?? NSScreen.main)?
        .visibleFrame
      {
        p.setFrameTopLeftPoint(NSPoint(x: f.maxX - 424, y: f.maxY - 14))
      }
      p.orderFrontRegardless()
    }
    shown = a
    if chime { if tone?.play() != true { NSSound.beep() } }
  }
  func process(_ sample: [String: Any]) {
    guard let diag = sample["diagnosis"] as? [String: Any],
      let flags = diag["findings"] as? [[String: String]],
      let settings = diag["limits"] as? [String: Int]
    else { return }
    let now = Date().timeIntervalSince1970
    if flags.contains(where: { $0["key"] == "battery" }) {
      wasLow = true
      recoveryUntil = 0
    }
    if wasLow && flags.contains(where: { $0["key"] == "recovering" }) {
      wasLow = false
      recoveryUntil = now + 10
    }
    if !flags.contains(where: { $0["key"] == "battery" || $0["key"] == "recovering" }),
      let n = (sample["power"] as? [String: Any])?["level"] as? Int, n > (settings["low"] ?? 20)
    {
      wasLow = false
    }
    var alerts = flags.compactMap { f -> Alarm? in
      guard let key = f["key"], let level = f["level"], let title = f["title"],
        let msg = f["action"]
      else { return nil }
      let red = level == "red"
      if key == "recovering" && now < recoveryUntil {
        return Alarm(
          id: "recovering", title: title, message: (f["why"] ?? "") + ". " + msg, rank: 20)
      }
      if key == "battery" {
        return Alarm(
          id: red ? "battery-urgent" : "battery-low", title: title, message: msg,
          rank: red ? 100 : 70)
      }
      guard
        red
          && (["memory", "thermal", "disk", "scheduler", "continuity"].contains(key)
            || settings["extra"] == 1)
          && key != "power"
      else { return nil }
      return Alarm(
        id: key, title: title, message: msg, rank: key == "memory" || key == "thermal" ? 95 : 80)
    }
    if let warning = policy.memoryWarning(sample, findings: flags, now: now,
                                          uptime: ProcessInfo.processInfo.systemUptime) {
      alerts.append(warning)
    }
    let (top, due) = policy.evaluate(alerts, now: now, minutes: settings["repeat"] ?? 5)
    if let top = top {
      if preview {
        stopPreview()
        reportPreview("interrupted by a live alert")
      }
      let audible = due && top.id != "recovering" && top.id != HostMemoryWatch.id
        && settings["sound"] != 0
      if due { record(top.title + (audible ? " · sound requested" : " · visual")) }
      display(top, chime: audible)
    } else if !preview {
      panel?.orderOut(nil)
      shown = nil
    }
  }
  private var timers = [DispatchSourceTimer]()
  private var observations = [BannerObservation]()
  private var previewTone: NSSound?
  private var previewOutput: PreviewOutput?
  private var soundStatus = ""
  private(set) var previewEvidence = [String]()

  private func stopPreview() {
    timers.forEach { $0.cancel() }
    timers.removeAll()
    previewTone?.stop()
    previewTone = nil
    preview = false
  }

  private func playPreview() {
    guard let before = previewOutput, before.route != nil,
      before.muted == false, before.gain != 0, PreviewOutput.idle() else {
      soundStatus = "Chime skipped · audio in use, muted or unavailable"
      return
    }
    guard let sound = tone?.copy() as? NSSound, sound !== tone else {
      soundStatus = "Chime unavailable"
      return
    }
    sound.volume = 0.07
    guard abs(sound.volume - 0.07) < 0.001, PreviewOutput.current().route == before.route,
          PreviewOutput.idle() else {
      soundStatus = "Chime skipped · playback conditions changed"
      return
    }
    previewTone = sound
    soundStatus = sound.play() ? "Chime started · 7% app gain" : "Chime failed to start"
  }

  private func reportPreview(_ end: String) {
    let visible = observations.filter { $0.observed }.count
    let timely = observations.filter { $0.onTime }.count
    previewReport = "Banner test #\(previewID) · Visible at \(visible)/3 checks · \(timely)/3 on time · " + end
    let lines = BannerObservation.offsets.map { offset in
      observations.first { $0.target == offset }?.line
        ?? "\(offset) ms · " + (preview ? "pending" : "no observation")
    }
    previewEvidence = lines + [soundStatus]
    if let before = previewOutput {
      previewEvidence.append(before.comparison(.current()))
    }
  }

  func test(sound: Bool) {
    guard !preview else { return }
    guard shown == nil else {
      previewReport = "Live alert visible. Banner test deferred."
      previewEvidence = []
      return
    }
    previewID += 1
    let id = previewID
    let sample = Alarm(
      id: "test", title: "Test alert · no action needed",
      message: "This is a preview. Real alerts describe the problem and how to respond.", rank: 70)
    preview = true
    observations = []
    previewOutput = sound ? PreviewOutput.current() : nil
    soundStatus = "Silent preview"
    display(sample, chime: false)

    // One monotonic epoch for presentation, checks and expiry. Capture visibility
    // independently from scheduling jitter, even when playback starts slowly.
    let epoch = DispatchTime.now()
    for delay in BannerObservation.offsets + [8000] {
      let timer = DispatchSource.makeTimerSource(flags: .strict, queue: .main)
      timer.schedule(deadline: epoch + .milliseconds(delay), leeway: .milliseconds(10))
      timer.setEventHandler { [weak self] in
        guard let self, self.previewID == id, self.preview, self.shown?.id == sample.id else { return }
        let elapsed = Int((DispatchTime.now().uptimeNanoseconds - epoch.uptimeNanoseconds) / 1_000_000)
        if delay == 8000 {
          self.closePanel()
          let hidden = self.panel?.isVisible == false && self.shown == nil && !self.preview
          let end = hidden ? String(format: "closed after %.1f s", Double(elapsed)/1000) : "closure unconfirmed"
          self.reportPreview(end)
          return
        }
        var issues = [String]()
        if let p = self.panel {
          if !p.isVisible { issues.append("hidden") }
          if !p.occlusionState.contains(.visible) { issues.append("occluded") }
          if p.screen?.visibleFrame.contains(p.frame) != true { issues.append("outside display") }
          if self.heading.stringValue != "ASTERLANE  ·  " + sample.title { issues.append("title changed") }
          if self.action.stringValue != sample.message { issues.append("message changed") }
          let buttons = p.contentView?.subviews.compactMap { ($0 as? NSButton)?.title }
          if buttons != ["Inspect", "Quiet 5 min", "Acknowledge"] { issues.append("controls changed") }
        } else { issues.append("missing panel") }
        self.observations.append(BannerObservation(target: delay, elapsed: elapsed, issues: issues))
        self.reportPreview("checking visibility")
      }
      timers.append(timer)
      timer.resume()
    }
    if sound { playPreview() }
    reportPreview("checking visibility")
  }
  func closePanel() {
    if preview {
      stopPreview()
      reportPreview("closed early")
    }
    panel?.orderOut(nil)
    shown = nil
    preview = false
  }
  @objc func open() { inspect?() }
  @objc func snooze() { dismiss(300) }
  @objc func ack() { dismiss(.infinity) }
  func dismiss(_ duration: TimeInterval) {
    if let a = shown, !preview {
      policy.dismiss(a.id, until: Date().timeIntervalSince1970 + duration)
      record(a.title + (duration.isInfinite ? " · acknowledged" : " · quiet for 5 min"))
    }
    closePanel()
  }
}
