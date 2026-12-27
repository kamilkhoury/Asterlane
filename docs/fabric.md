# Collector evidence

Extend the JSON snapshot selected by `--router-report FILE` with a `fabric` object. Keep the local file private (0600) in a private directory. Publish a complete replacement atomically. Validate the upstream collector and its export permissions separately. File ownership does not prove the identity or accuracy of the source. These readings never authorize actions.

Use Unix seconds for the report and each observation. The example illustrates the structure. Replace timestamps with real observations. Include an empty bands array when no association list is available.

```json
{"ts":1700000000,"bands":[],"fabric":{"links":[{"ts":1700000000,"source":"controller","device":"desk","switch":"edge","port":"8","medium":"Ethernet","speed":1000}]}}
```

Each array has up to 128 records, with a 256 KiB limit for the whole file. Every row requires a source alias and ts. Use short alphanumeric aliases for all labels. Never put filenames, account names, addresses or credentials into labels. Extra fields are ignored.

| Array | Required fields beyond source and ts | Optional |
|---|---|---|
| links | device, switch, port (text), medium | speed in Mbps |
| flows | client, server, service, port (integer) | client pid |
| writes | client, server, volume, actor and object aliases | bytes |
| profiles | device, model | cpu and gpu core counts, memory bytes, temperature °C, lanes, generation, pid paired with GPU load percent |
| volumes | device, volume, disk, epoch (boot alias), total, free, read, written in bytes | temperature °C |
| sensors | device, sensor, unit, value | |
| radio | station, receiver, band, signal in dBm | |

Volume read and written are cumulative counters. The display requires two matching observations 1–90 seconds apart before showing bytes per second. A reset clears rates. Lines are reported associations, never inferred from vendor matches. Keep history disabled unless everyone concerned has consented. With `--encounters`, the last 128 link, sensor and radio observations remain in memory until exit. Remove the extension to stop displaying it. Restart without the flag to discard history.
