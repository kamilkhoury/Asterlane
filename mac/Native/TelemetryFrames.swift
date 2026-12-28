import Foundation

/// Newlines delimit UTF-8 JSON objects. Only search newly arrived bytes.
struct TelemetryFrames {
  private var pending = Data()
  private static let delimiter = Data([10])

  /// The pipe reader lives for the whole worker session. Drain temporary
  /// Foundation objects after each read, including partial or malformed input.
  static func read(next: () -> Data, emit: (Data, [String: Any]) -> Void) {
    var frames = TelemetryFrames()
    while true {
      let eof = autoreleasepool {
        let part = next()
        guard !part.isEmpty else { return true }
        frames.consume(part) { line in
          if let fields = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any] {
            emit(line, fields)
          }
        }
        return false
      }
      if eof { return }
    }
  }

  mutating func consume(_ part: Data, emit: (Data) -> Void) {
    var start = part.startIndex
    while let end = part.range(of: Self.delimiter, in: start..<part.endIndex) {
      pending.append(part[start..<end.lowerBound])
      if !pending.isEmpty { emit(pending) }
      pending = Data()
      start = end.upperBound
    }
    pending.append(part[start...])
  }

  /// The worker object has already been decoded for native controls. Append
  /// only native fields when keys are disjoint, preserving the original bytes.
  static func augment(_ line: Data, decoded: [String: Any], fields: [String: Any]) -> Data {
    guard !fields.isEmpty else { return line }
    guard !decoded.isEmpty, line.first == 123, line.last == 125,
      fields.keys.allSatisfy({ decoded[$0] == nil }),
      let extra = try? JSONSerialization.data(withJSONObject: fields)
    else {
      let merged = decoded.merging(fields) { _, native in native }
      return (try? JSONSerialization.data(withJSONObject: merged)) ?? line
    }
    var output = Data(capacity: line.count + extra.count)
    output.append(line.dropLast())
    output.append(44)
    output.append(extra.dropFirst())
    return output
  }
}
