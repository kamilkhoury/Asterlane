import AppKit
import CoreWLAN
import Darwin
import Foundation
import Network
import ServiceManagement
import UniformTypeIdentifiers
import WebKit

extension Asterlane {
  func applyTheme101(_ light: Bool) {
    win.appearance = NSAppearance(named: light ? .aqua : .darkAqua)
    win.backgroundColor =
      light
      ? NSColor(red: 0.86, green: 0.91, blue: 0.89, alpha: 1)
      : NSColor(red: 0.06, green: 0.09, blue: 0.1, alpha: 1)
    web.evaluateJavaScript("theme101(\(light))")
  }
  func quick101() -> NSMenu {
    let m = NSMenu(title: "Asterlane")
    for (label, action, key) in [
      ("Dashboard", #selector(dashboard101), "1"), ("Compact View", #selector(compact101), "2"),
      ("Radio", #selector(radio101), "3"),
    ] {
      m.addItem(withTitle: label, action: action, keyEquivalent: key).target = self
    }
    return m
  }
  func applicationDockMenu(_ sender: NSApplication) -> NSMenu? { quick101() }
  @objc func dashboard101() {
    openBig()
    web.evaluateJavaScript("go('overview')")
  }
  @objc func compact101() { if mini { show() } else { toggle() } }
  @objc func radio101() {
    openBig()
    web.evaluateJavaScript("go('radio')")
  }
  func show() {
    if win.isMiniaturized { win.deminiaturize(nil) }
    restore10()
    win.makeKeyAndOrderFront(nil)
    NSApp.activate(ignoringOtherApps: true)
    DispatchQueue.main.async { [weak self] in self?.restore10() }
    refresh()
    tick()
  }
  @objc func click() {
    if NSApp.currentEvent?.type == .rightMouseUp {
      let m = NSMenu()
      for (name, sel) in [
        ("Show dashboard", #selector(dashboard101)), ("Toggle compact view", #selector(toggle)),
        ("Quit Asterlane", #selector(quit)),
      ] {
        let item = m.addItem(withTitle: name, action: sel, keyEquivalent: "")
        item.target = self
      }
      status.menu = m
      status.button?.performClick(nil)
      status.menu = nil
    } else if win.isKeyWindow && win.isVisible && win.level != .floating {
      win.orderOut(nil)
    } else {
      show()
    }
  }
  @objc func openBig() { if mini { toggle() } else { show() } }
  @objc func toggle() {
    if pinned10, let screen = screen10, win.screen == screen { save10(screen) }
    if !mini {
      bigFrame = win.frame
      let p = win.frame
      win.setFrame(NSMakeRect(p.maxX - 440, p.maxY - 600, 440, 600), display: true)
    } else {
      if bigFrame.width < 600 {
        win.setContentSize(NSSize(width: 1110, height: 765))
        win.center()
      } else {
        win.setFrame(bigFrame, display: true)
      }
    }
    mini.toggle()
    prefs.set(mini, forKey: "compact101")
    show()
  }

}
