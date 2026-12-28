import CoreBluetooth
import Foundation

// Short, user-initiated, passive BLE inventory. No GATT writes or pairing attempts.
final class Radio10: NSObject, CBCentralManagerDelegate {
  private var central: CBCentralManager?
  private var deadline = Date.distantPast
  private var items = [UUID: [String: Any]]()
  private var status = "Not scanned"
  private var omitted = Set<UUID>()
  func start() {
    if Date() < deadline { return }
    items.removeAll()
    omitted.removeAll()
    deadline = Date().addingTimeInterval(12)
    status = "Checking Bluetooth"
    if central == nil {
      central = CBCentralManager(delegate: self, queue: .main)
    } else if let c = central {
      centralManagerDidUpdateState(c)
    }
    DispatchQueue.main.asyncAfter(deadline: .now() + 12) { [weak self] in
      guard let self = self, Date() >= self.deadline else { return }
      self.central?.stopScan()
      if self.status == "Listening" { self.status = "Scan complete" }
    }
  }
  func centralManagerDidUpdateState(_ c: CBCentralManager) {
    guard Date() < deadline else { return }
    guard c.state == .poweredOn else {
      status = c.state == .unauthorized ? "Bluetooth permission denied" : "Bluetooth unavailable"
      return
    }
    status = "Listening"
    c.scanForPeripherals(
      withServices: nil, options: [CBCentralManagerScanOptionAllowDuplicatesKey: false])
  }
  func centralManager(
    _ c: CBCentralManager, didDiscover device: CBPeripheral, advertisementData data: [String: Any],
    rssi: NSNumber
  ) {
    guard Date() < deadline else { return }
    if items.count >= 80 && items[device.identifier] == nil {
      omitted.insert(device.identifier)
      return
    }
    let name = String(
      ((data[CBAdvertisementDataLocalNameKey] as? String) ?? device.name ?? "Unnamed").prefix(64))
    let services = (data[CBAdvertisementDataServiceUUIDsKey] as? [CBUUID] ?? []).prefix(6).map {
      $0.uuidString
    }
    let handle = (items[device.identifier]?["handle120"] as? String) ?? UUID().uuidString
    items[device.identifier] = [
      "handle120": handle, "name": name, "services": services, "level": rssi.intValue,
      "ts": Int(Date().timeIntervalSince1970),
    ]
  }
  func view() -> [String: Any] {
    return [
      "state": status, "truncated": Date().timeIntervalSince(deadline) < 120 ? omitted.count : 0,
      "items": items.values.filter {
        Int(Date().timeIntervalSince1970) - ($0["ts"] as? Int ?? 0) < 120
      }.sorted {
        ($0["name"] as? String ?? "", $0["handle120"] as? String ?? "") < (
          $1["name"] as? String ?? "", $1["handle120"] as? String ?? ""
        )
      },
    ]
  }
}

extension Radio10 {
  static func hardwareCheck() {
    guard CBManager.authorization == .allowedAlways else {
      print("BLE scan skipped. Existing permission unavailable.")
      exit(0)
    }
    let probe = Radio10()
    probe.start()
    DispatchQueue.main.asyncAfter(deadline: .now() + 13) {
      print(probe.status, probe.items.count, "advertisements")
      exit(probe.status == "Scan complete" ? 0 : 1)
    }
    dispatchMain()
  }
}
