import AppKit

struct CompositionPolicy {
  var history: [(TimeInterval, Double, Double)] = []
  var sustained = false, skipped = 0
  var lastDraw = -1e9
  mutating func update(_ t: Double, _ ws: Double?, _ other: Double) {
    if let last = history.last, t - last.0 > 12 || t <= last.0 {
      history = []
      sustained = false
    }
    guard let ws = ws, ws.isFinite else {
      history = []
      sustained = false
      return
    }
    history.append((t, ws, other))
    history.removeAll { t - $0.0 > 30 }
    let recent = history.suffix(4)
    if recent.count >= 4 && recent.allSatisfy({ $0.1 >= 120 && $0.1 > $0.2 }) { sustained = true }
    if recent.suffix(3).allSatisfy({ $0.1 < 80 || $0.1 <= $0.2 }) { sustained = false }
  }
  mutating func draw(_ t: Double, visible: Bool, focused: Bool, automatic: Bool, urgent: Bool)
    -> Bool
  {
    if !visible || (automatic && !focused && sustained && !urgent && t - lastDraw < 3.8) {
      skipped += 1
      return false
    }
    lastDraw = t
    return true
  }
}

final class CompositionMonitor {
  var policy = CompositionPolicy()
  var lastScan = -1e9
  var geometry = [Int: CGRect]()
  var displayInfo = [[String: Any]]()
  var windows = [[String: Any]]()
  var scansOK = false
  func scan(_ now: Double) {
    guard now - lastScan >= 10 else { return }
    lastScan = now
    let ids = NSScreen.screens.compactMap {
      ($0.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber)?.uint32Value
    }
    let bounds = ids.map { CGDisplayBounds($0) }
    displayInfo = ids.enumerated().map { i, id in
      let mode = CGDisplayCopyDisplayMode(id)
      return [
        "id": i + 1, "w": Int(bounds[i].width), "h": Int(bounds[i].height),
        "hz": Int((mode?.refreshRate ?? 0).rounded()), "builtIn": CGDisplayIsBuiltin(id) != 0,
      ]
    }
    windows = []
    scansOK = false
    guard
      let rows = CGWindowListCopyWindowInfo(
        [.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]]
    else {
      geometry = [:]
      return
    }
    scansOK = true
    var next = [Int: CGRect]()
    for row in rows {
      guard (row["kCGWindowLayer"] as? Int) == 0, let pid = row["kCGWindowOwnerPID"] as? Int,
        let id = row["kCGWindowNumber"] as? Int,
        let b = row["kCGWindowBounds"] as? [String: Double], let x = b["X"], let y = b["Y"],
        let width = b["Width"], let height = b["Height"], width * height > 4096
      else { continue }
      let r = CGRect(x: x, y: y, width: width, height: height)
      let screens = bounds.indices.filter { bounds[$0].intersects(r) }.map { $0 + 1 }
      if screens.isEmpty { continue }
      next[id] = r
      windows.append([
        "pid": pid, "screens": screens, "moved": geometry[id].map { $0 != r } ?? false,
        "area": Int(width * height),
      ])
    }
    geometry = next
    windows.sort { ($0["area"] as? Int ?? 0) > ($1["area"] as? Int ?? 0) }
  }
  func observe(_ d: [String: Any], _ visible: Bool, _ focused: Bool, _ now: Double) -> (
    Bool, [String: Any]
  ) {
    let jobs = d["jobs"] as? [[Any]] ?? []
    let scores = (d["gpuJobs"] as? [String: Any])?["scores"] as? [String: [Any]] ?? [:]
    var ws: Double?
    var other = 0.0
    var runner = 0
    for j in jobs where j.count > 10 {
      guard let pid = j[1] as? Int, let ms = scores[String(pid)]?.first as? Double else { continue }
      if j[10] as? String == "WindowServer" {
        ws = ms
      } else if ms > other {
        other = ms
        runner = pid
      }
    }
    policy.update(now, ws, other)
    if visible { scan(now) }
    let automatic = (d["control"] as? [String: Any])?["enabled"] as? Bool == true
    let findings = (d["diagnosis"] as? [String: Any])?["findings"] as? [[String: Any]] ?? []
    let urgent =
      findings.contains { ($0["level"] as? String) == "red" }
      || (d["pressure"] as? String) == "Critical"
    let draw = policy.draw(
      now, visible: visible, focused: focused, automatic: automatic, urgent: urgent)
    let mode =
      !visible
      ? "Covered · dashboard redraws suspended"
      : focused
        ? "Interactive · full updates"
        : urgent
          ? "Urgent · full updates"
          : automatic && policy.sustained
            ? "Background · redraws limited to every 4 s" : "Standard updates"
    let avg = policy.history.reduce(0.0) { $0 + $1.1 } / Double(max(1, policy.history.count))
    var result: [String: Any] = [
      "sustained": policy.sustained, "mode": mode, "skipped": policy.skipped,
      "screens": displayInfo, "windows": Array(windows.prefix(64)), "ok": scansOK, "runner": runner,
      "other": other, "mean": avg, "count": policy.history.count,
      "age": Int(max(0, now - lastScan)),
    ]
    if let ws = ws { result["ms"] = ws }
    return (draw, result)
  }
}
