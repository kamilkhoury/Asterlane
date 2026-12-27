# Local device feeds

Choose one source for each monitor session. Both adapters require POSIX. View external measurements in **Sensors and IoT**. Rows labeled `radio` appear in **Radio**. The monitor samples the latest complete frame, so it cannot serve as a lossless recorder. A reading means the source sent a number. It does not confirm the physical state of the equipment.

## Receive MQTT from one local publisher

Launch `asterlane --mqtt-profile "$PROFILE"` with a private profile outside the project. The file must belong to your account, have mode 0600 or stricter and contain a JSON object with these fields.

| Field | Value |
|---|---|
| `id` | A unique label of 1–40 ASCII letters, digits, underscores or hyphens |
| `port` | An unused TCP port from 1024 through 65535 |
| `token` | A unique random secret of 64 lowercase hexadecimal characters |
| `kind` | Optional, must be `mqtt` if present |

Generate a new token for each source. Protect it in the publisher's private configuration. Do not put it in a URL, a command argument or a shared file. Rotate it by replacing the profile and restarting the session.

The receiver listens on IPv4 loopback only. Do not forward its port. Use a trusted local publisher with MQTT 3.1.1, a nonempty client ID, clean session, no will, profile ID as username, token as password and keepalive of 30 seconds. Publish to `asterlane/ID`, replacing ID with the username, using QoS 0 without retain. The receiver handles a single publisher. It has no subscriptions or outbound commands. Local MQTT is unencrypted. Use the paired TLS controller for a remote node.

Send a UTF-8 JSON object with a current Unix timestamp in seconds under `ts` and a `rows` array. Use increasing timestamps. A duplicate, stale, future or out-of-order message closes the publisher connection. The last good observation remains visible until it expires. A silent peer times out after 65 seconds. Send at most ten frames per second.

## Attach an existing serial stream

Serial devices can reset when opened. Configure a dedicated idle board in its own trusted launcher. Do not select display controllers, power equipment, system consoles or ports used by another reader. Keep the original serial settings with the launcher. Asterlane never chooses a USB path or changes the baud rate.

Start `asterlane --serial-fd N` with an inherited, read-only, nonblocking terminal or pipe descriptor in the range 3–1023. A file descriptor belongs to its process. Typing an arbitrary number into a different terminal will not attach a board. A POSIX launcher can use Python's `subprocess.Popen(["asterlane", "--serial-fd", str(fd)], pass_fds=(fd,))` for an existing dedicated descriptor. The monitor closes its own duplicate when stopped. If the stream disconnects, start another session with a fresh descriptor.

Supply one newline-terminated UTF-8 JSON array per frame, or a timestamped object with the MQTT payload format. An array uses local receipt time. For delayed or buffered sources supply a timestamp. A sample array follows.

```json
[
  {"id":"analog0","value":0,"unit":"counts","ttl":10},
  {"id":"receiver","category":"radio","value":-49,"unit":"dBm","ttl":5}
]
```

## Data quality

Each frame allows up to 128 unique row IDs using the profile ID character rules. Categories are `sensors` by default or `radio`. Supply a finite numeric `value` with absolute value below 10¹⁸ and an optional printable `unit` of at most 18 characters. TTL is an integer number of seconds from 1 to 86400, default 60. The monitor expires all readings after 90 seconds at the latest. An expired source becomes unavailable. A value of zero remains zero.

Keep serial lines and MQTT packet bodies within 65536 bytes. Oversized incomplete serial lines close the adapter. The adapter displays neither the authentication token nor the serial path. Names and measurements are visible in the local dashboard, so use non-sensitive labels. End the monitor to stop receiving. Omit the source option at next launch.
