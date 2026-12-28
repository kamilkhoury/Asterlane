# Architecture

The Mac desktop uses a bundled worker, native command bridge and local WebKit interface. See [desktop structure](../mac/README.md#source-layout) and [delivery](delivery.md). The following specification covers the browser companion.

# Architecture

## Data flow

A single collector reads operating system counters. The monitor derives percentages, maintains a rolling history and evaluates advisory conditions. HTTP clients read the latest complete snapshot. Opening another tab does not schedule more device reads. The browser renders same-origin assets with no runtime package downloads.

The collector retains one prior observation for deltas. Rates require two valid observations from the same set of devices. Missing sources, counter regressions and interrupted intervals yield missing values. The next valid pair restores the rate.

| Signal | Definition | Interpretation |
| --- | --- | --- |
| CPU | Busy time divided by elapsed CPU time across logical processors | Incomplete core coverage makes the host total unavailable |
| Memory | One minus available bytes divided by physical bytes | Estimate of occupied memory, independent of operating system pressure |
| Storage | One minus available bytes divided by system filesystem capacity | Includes space unavailable to the current user |
| Network | Change in received and sent bytes per elapsed second | Includes local and virtual traffic and can double-count logical paths |
| Disk | Change in read and written bytes per elapsed second | Device counters can overlap. Throughput is not utilization |
| Battery | Reported percentage and external power status | External power does not establish that charge is increasing |
| Processes | CPU time per elapsed second and resident bytes | Opt-in ranked sample. Identity includes process start time to avoid PID reuse |

## Time and warnings

Sampling targets two seconds. The window retains at most 900 points over 30 minutes. A gap exceeding eight seconds breaks warning continuity. Backward time or a significant clock discontinuity clears the window. The reference uses earlier valid points only. Median describes a typical observation, p95 uses nearest rank, and peak is the maximum observed in this window.

These advisory policies are review prompts. They do not establish hardware limits or a fault.

| Condition | Continuous duration |
| --- | --- |
| CPU at least 95% | 30 seconds |
| Estimated occupied memory at least 95% | 20 seconds |
| Storage unavailable to this user at least 95% | 10 seconds |
| Charge at most 15% with confirmed battery operation | Immediate |

Warnings clear on recovery or loss of supporting evidence. Missing data leaves confidence unknown. No warning changes scheduling or stops work.

## Boundaries

The browser can read fixed assets and one authenticated snapshot endpoint. There is no file browser, remote bind option or command channel. The server limits simultaneous handlers to twelve and sets a four-second socket timeout. A failed sampling cycle leaves the previous frame aging. The default monitor writes no history database. No provider migrates older databases. Exiting releases the listener and discards session state.

## Explicit providers

Host sampling, presentation and terminal workers communicate through snapshots. Optional providers operate on independent schedules. Expired sources become unavailable. The history option stores only the first observed point of a minute and computes hourly averages. The current hour may be incomplete. Process names and addresses do not enter that database.

File reports use UTF-8 JSON, Unix seconds and a 90-second maximum age. Write to a temporary file in a trusted directory and rename it when complete. Reports are limited to 256 KiB. Use a current timestamp in place of the illustrative zero.

```json
{"ts":0,"bands":[{"name":"2.4 GHz","count":2,"clients":[{"name":"Printer","ip":"192.0.2.4"},{"name":"Bridge","ip":null}]}]}
```

A reported total, an association record and a unique address are independent quantities. An advertisement can supply another device address without establishing a band. Printer discovery on macOS uses bounded reads from the system print service and multicast DNS directory. A queue match correlates identifiers in memory. A service can be offline or represented by a proxy.

```json
{"ts":0,"sensors":[{"name":"Air","source":"Bench","value":21.5,"unit":"°C"}],"radio":[{"name":"Channel","source":"Receiver","value":-61,"unit":"dBm"}]}
```

The downloads provider polls one folder. It reads at most four MiB of content per cycle for the selected stable file. The first completed hash becomes a baseline for this session. Up to 1,024 baselines are held in memory. Large files can take many cycles. The provider does not report an idle file as verified by its publisher.

## Worker lifecycle

The terminal supervisor keeps direct process handles. It suppresses identical argument vectors in a batch and enforces a concurrent job limit. Control requests refer to a local job number. Before changing a process the supervisor verifies that it is still the same child. The browser cannot submit commands to the supervisor. Children can create their own processes and remote work that the supervisor does not manage.

The copy worker verifies retained bytes before continuing. A successful copy requires independent digest readback. The HTTPS worker limits retries and checks a server validator before reusing bytes. Both preserve the source and use exclusive final creation. See the current phase before interpreting a progress percentage.

The integrity ledger appends observations and decisions. Acceptance changes the baseline for subsequent observations. Reopening references the preceding baseline. Neither operation restores file content. This is a private audit trail, not an immutable backup.
