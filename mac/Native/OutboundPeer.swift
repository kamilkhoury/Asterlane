import Foundation

// A PID alone can be reassigned between the observation and confirmation.
struct OutboundPeer: Equatable {
  let ip: String
  let task: TaskIdentity
  let local: String
  let via: String
  let socket: String

  static func observed(_ data: Data?, now: Double = Date().timeIntervalSince1970,
                       identity: (pid_t) -> TaskIdentity? = TaskIdentity.read) -> [OutboundPeer] {
    typealias Row = [String: Any]
    guard let data, let frame = try? JSONSerialization.jsonObject(with: data) as? Row,
      frame["portable"] as? Bool != true, let time = frame["ts"] as? Double,
      (0..<18).contains(now - time) else { return [] }
    var candidates = [OutboundPeer]()
    var tasks = [pid_t: TaskIdentity]()
    func add(_ id: Any?, _ born: Any?, _ peer: Any?, _ local: Any?, _ via: Any?,
             _ stamp: Any?, _ socket: String) {
      guard let ts = stamp as? Double, ts <= time, (0..<18).contains(now - ts),
        let ip = peer as? String, OutboundList.valid(ip),
        let pid = id as? Int32, pid > 1, let birth = born as? String,
        let source = local as? String, !source.isEmpty,
        let task = tasks[pid] ?? identity(pid), String(task.birth) == birth else { return }
      tasks[pid] = task
      let sample = OutboundPeer(ip: ip, task: task, local: source, via: via as? String ?? "", socket: socket)
      if !candidates.contains(sample) { candidates.append(sample) }
    }
    let downloads = frame["downloads85"] as? Row
    for r in (downloads?["connections"] as? [Row] ?? []).prefix(60) {
      let pair = (r["sockets"] as? [Row])?.first
      let key = ["protocol", "localPort", "remotePort"].map { String(describing: pair?[$0] ?? "") }.joined(separator: "/")
      add(r["pid"], r["birth"], r["remote"], r["ip"], r["via"], r["ts"], key)
    }
    if let sockets = frame["sockets125"] as? Row, sockets["error"] as? String ?? "" == "" {
      for r in (sockets["rows"] as? [Row] ?? []).prefix(512) {
        guard ["ESTABLISHED","CONNECTED"].contains(r["state"] as? String ?? "") else { continue }
        let key = ["proto","port","remote","fd"].map { String(describing: r[$0] ?? "") }.joined(separator: "/")
        add(r["pid"], r["birth"], r["peer"], r["local"], nil, sockets["ts"], key)
      }
    }
    if let net = frame["network90"] as? Row, let live = net["current91"] as? Row,
      let inbound = downloads?["inbound"] as? Row, let ts = live["ts"] as? Double,
      ts == inbound["ts"] as? Double, let births = inbound["births"] as? Row {
      for row in (live["rows"] as? [[Any]] ?? []).prefix(256) where row.count >= 11 {
        if let pid = row[0] as? Int32 {
          add(pid, births[String(pid)], row[4], row[9], row[10], ts, row[7] as? String ?? "")
        }
      }
    }
    return candidates
  }
}
