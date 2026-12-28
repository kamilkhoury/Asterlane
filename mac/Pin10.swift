import AppKit

enum Dock10 {
  static func id(_ screen: NSScreen) -> String? {
    guard let n = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber,
      let uuid = CGDisplayCreateUUIDFromDisplayID(n.uint32Value)?.takeRetainedValue()
    else { return nil }
    return CFUUIDCreateString(nil, uuid) as String
  }
  static func clamp(_ frame: NSRect, _ area: NSRect) -> NSRect {
    let w = min(frame.width, area.width)
    let h = min(frame.height, area.height)
    return NSRect(
      x: max(area.minX, min(frame.minX, area.maxX - w)),
      y: max(area.minY, min(frame.minY, area.maxY - h)), width: w, height: h)
  }
  static func relative(_ frame: NSRect, _ area: NSRect) -> NSRect {
    NSRect(
      x: frame.minX - area.minX, y: area.maxY - frame.maxY, width: frame.width, height: frame.height
    )
  }
  static func resolve(_ offset: NSRect, _ area: NSRect) -> NSRect {
    clamp(
      NSRect(
        x: area.minX + offset.minX, y: area.maxY - offset.minY - offset.height, width: offset.width,
        height: offset.height), area)
  }
  static func key(_ id: String, _ mini: Bool) -> String {
    "pin10." + id + (mini ? ".compact" : ".full")
  }
  static func saved(_ prefs: UserDefaults, _ screen: NSScreen, _ mini: Bool) -> NSRect? {
    guard let id = id(screen), let text = prefs.string(forKey: key(id, mini)) else { return nil }
    let r = NSRectFromString(text)
    guard r.width >= 405, r.height >= 410 else { return nil }
    return resolve(r, screen.visibleFrame)
  }
}
extension Asterlane {
  var pinned10: Bool { prefs.bool(forKey: "pin") }
  var screen10: NSScreen? {
    guard let wanted = prefs.string(forKey: "display10") else { return nil }
    return NSScreen.screens.first { Dock10.id($0) == wanted }
  }
  var suspend10: Bool { transition10 || win.styleMask.contains(.fullScreen) }
  func save10(_ screen: NSScreen) {
    guard !suspend10, let id = Dock10.id(screen), !win.isMiniaturized else { return }
    prefs.set(
      NSStringFromRect(Dock10.relative(win.frame, screen.visibleFrame)),
      forKey: Dock10.key(id, mini))
  }
  func configure10() {
    win.collectionBehavior =
      pinned10 ? [.fullScreenAuxiliary] : [.moveToActiveSpace, .fullScreenAuxiliary]
    win.level = pinned10 ? .floating : .normal
    if pinned10 && prefs.string(forKey: "display10") == nil, let screen = win.screen,
      let id = Dock10.id(screen)
    {
      prefs.set(id, forKey: "display10")
      save10(screen)
    }
    restore10()
  }
  func restore10() {
    guard pinned10, !win.isMiniaturized, !win.inLiveResize, !suspend10, let screen = screen10 else {
      return
    }
    let dest = Dock10.saved(prefs, screen, mini) ?? Dock10.clamp(win.frame, screen.visibleFrame)
    if win.frame != dest { win.setFrame(dest, display: true) }
  }
  func changePin10() {
    if pinned10 {
      prefs.set(false, forKey: "pin")
      prefs.removeObject(forKey: "display10")
    } else if let screen = win.screen, let id = Dock10.id(screen) {
      prefs.set(id, forKey: "display10")
      prefs.set(true, forKey: "pin")
      save10(screen)
    }
    configure10()
    refresh()
  }
  func schedule10() {
    guard pinned10, !suspend10 else { return }
    pending10?.cancel()
    let job = DispatchWorkItem { [weak self] in
      guard let self = self, self.pinned10, !self.suspend10, !self.win.isMiniaturized,
        !self.win.inLiveResize, let screen = self.screen10
      else { return }
      if NSEvent.pressedMouseButtons != 0 {
        self.schedule10()
        return
      }
      if self.win.screen != screen || self.rearranging10 {
        self.restore10()
      } else {
        self.save10(screen)
      }
    }
    pending10 = job
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.28, execute: job)
  }
  func windowWillEnterFullScreen(_ n: Notification) {
    transition10 = true
    pending10?.cancel()
  }
  func windowDidEnterFullScreen(_ n: Notification) { transition10 = false }
  func windowWillExitFullScreen(_ n: Notification) {
    transition10 = true
    pending10?.cancel()
  }
  func windowDidExitFullScreen(_ n: Notification) {
    transition10 = false
    restore10()
  }
  func windowDidFailToEnterFullScreen(_ window: NSWindow) {
    transition10 = false
    restore10()
  }
  func windowDidFailToExitFullScreen(_ window: NSWindow) { transition10 = false }
  func windowDidMove(_ n: Notification) { schedule10() }
  func windowDidEndLiveResize(_ n: Notification) { schedule10() }
  func windowDidResize(_ n: Notification) { if win != nil && !win.inLiveResize { schedule10() } }
  func windowDidChangeScreen(_ n: Notification) { schedule10() }
  func windowDidDeminiaturize(_ n: Notification) { restore10() }
  func applicationDidChangeScreenParameters(_ n: Notification) {
    rearranging10 = true
    pending10?.cancel()
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.45) { [weak self] in
      self?.restore10()
      self?.rearranging10 = false
    }
  }
}
