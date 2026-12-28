# Asterlane desktop guide · 1.0.0rc4 · build 129

## Before you start

This source preview includes the Apple Silicon desktop and its Sensors helper. The [browser companion](../README.md#first-run) runs separately and cannot issue Mac commands.

1. On macOS 14 or later, follow the [build and self-test instructions](../docs/release.md) in a clean copy of the source. Build outside the checkout. The hidden self-test runs without starting the operational worker.
2. Keep existing installations and active jobs in place. For a first operational launch, use a separate test account or Mac without existing Asterlane state. The app can read process information, discover devices and inspect accessible folders, including Downloads. Review [permissions and migration](../docs/delivery.md) before opening it. Grant only the access you need.
3. Start in **Overview**. Check that the time advances before interpreting rates. Focus a resource row and use the arrow keys to inspect a past reading. Press Escape to return to live readings. Use **Compact** to switch between Overview, Work, Traffic and Power.

The sixteen views share responsive section shortcuts, inspection controls and an attention system that distinguishes keyboard focus, watch, active urgency and missing data. An urgent cue fades under the visible instrument. Reduced motion keeps the cue steady. See Alerts & thresholds to inspect the episode and its evidence. A busy resource may be doing useful work.

Review the live input, demand and signed battery flow together. Remaining charge is separate. History shows the spacing between observations and any gaps. Data can be incomplete for work launched elsewhere.

## What changed

Click the Asterlane logo or choose What changed in History. The release label and build number must agree with the Mac menu and release record.

### Build 129

Offline history verification now uses the same NAS file identities as the live monitor. The desktop includes runtime notices. The optional vendor directory is absent, so a device may appear with an unknown vendor.

### Build 125

Open Downloads → Integrity or Power to see what limits verification. Compare the measured read rate with the target. Check the power stage, recent charging evidence and conditions for a faster read. The next check is an opportunity to adjust the rate. It does not guarantee an increase.

When battery capacity grows steadily despite uneven charging, the verifier can try a limited increase on an existing NAS read. The trial stays within 15% of the normal link budget and 12 MiB/s. It yields to heat, workload and network limits. The global charging plan and job admission rules stay in effect.

During a check, expand Charge evidence to inspect distinct battery readings. Repeated screen updates do not count as additional measurements. A drop in battery flow, a stale sensor or a new workload can lower the target. A higher target is a ceiling. Recent pace shows actual progress.

### Build 124

Open Downloads → Integrity for per-model queue position, check reason, reused signatures, recent pace and estimated time through scheduled work. A short power hold can preserve a partial hash for up to 30 seconds. Automatic pacing considers both measured read speed and host limits. Signed observations compare known card shortcuts and linked pages to publisher records. Earlier unsigned changes remain reviewable. In Transfers, inspect a kernel SMB connection to see matching mounts at the sample time. Shared sessions cannot identify the initiating app or file.

### How to interpret the checks

The queue counts scheduled files in a single root. Model forecasts include other queued work through the last scheduled file of that model. Root totals already include those models. Wait for fresh, advancing readings. The recent pace covers up to twelve five-second intervals on the current file. An incomplete schedule, more than 4,096 pending entries or a stale reader can leave the forecast unavailable. File metadata and signed ID history permit reuse across sessions. A new identity needs a fresh comparison. A manual audit rereads unchanged files. An extended hold or restart can restart an unsigned hash.

For the compatible Model Library publisher, the local signature covers the observed shortcut, destination digest and publisher evidence. It cannot authenticate the author of an earlier unsigned change. Review the original and current evidence before acknowledgment. Only previously acknowledged matching evidence can resolve a later file-ID-only change automatically. Reopening withdraws that approval.

SMB correlation uses macOS session metadata when a kernel TCP stream to port 445 appears. The endpoint list refreshes at most once per 15 seconds while observed. Ambiguous link-local scopes and unavailable evidence do not produce a match. No remote probes are required.

### Build 123

Open Downloads → Transfers for incoming data and Downloads → Integrity for background file checks. A completed download can still need its first signed local check. A changed network file ID can require another check even when the filename stays the same. Inspect remaining work and the reason for each check before requesting a full reread.

Auto adjusts the read budget to charging surplus, system load and network traffic. A charging Mac can increase its rate during Stage 1 when conditions permit. Time estimates depend on recent reads and can change as other work starts or finishes.

### Build 122

Open Workload trail in Overview, Priorities or the compact widget. Inspect the frozen sample time before drawing conclusions. Each worker is tied to local SSH ancestry. A shared account or peer address cannot identify a person. A local forwarding link establishes a service dependency. The guest that used a particular CPU interval requires separate evidence.

Read host CPU as percent of the entire host. A worker at 1.0 core used one logical core over the measured interval. Host footprints, guest memory and the memory of the VM overlap. Never add those counters. Guest reports require a dedicated job scope and a fresh launcher declaration. The optional guest_run module provides the binding and read-only cgroup v2 emitter. No guest access is enabled by installation. See WorkloadObservations.md in the source package and application resources for the launcher instructions.

The projection uses a rolling window of up to 30 seconds. It needs five observations spanning at least eight seconds and two consecutive forecasts of the same constraint before introducing a restriction. With automatic scheduling and Adaptive mode enabled it can restrict new coordinated launches. Existing admission checks still apply. Missing or expired forecasts cannot start an intervention. Existing jobs and unrelated applications continue independently.

The episode list retains up to eight recent periods of sustained high CPU, elevated memory pressure or thermal stress. Critical memory or thermal pressure starts immediately. Otherwise an episode starts after ten seconds of evidence and needs ten clear seconds to recover. A gap above twelve seconds or a restart marks interruption. Records expire after 24 hours since last observation. These anonymous peaks need not have occurred together.

### Previous release

Revision 2 shows observed workers, qualifying candidates, requests and OS confirmations separately. Priorities distinguishes Apple VM processes. Delayed downloads retain their sampled state. LuLu is optional and separate. When installed, each LuLu list entry covers every app and port for new outbound connections. Link the file in LuLu before relying on it. Priorities now separates observed workloads from scheduler candidates and shows saved interventions.

### LuLu setup

Install the separate signed firewall from https://objective-see.org/products/lulu.html and approve its network extension and filter. In Asterlane choose LuLu → Prepare list or Show in Finder. In LuLu Settings → Lists choose that exact local file under Block List. Keep an existing list intact if one is already in use. Changing profiles can change coverage. Your private list and settings are excluded from the deployment archive.

Review an address and confirm in the Mac prompt. Removal remains available after a connection ends. The list affects all users of that destination, including unrelated services on shared infrastructure. Current sessions may persist. Check enforcement with a disposable connection and independent control. For one app or port use LuLu’s own rule editor. Asterlane confirms file contents only. Download verification and first local signed fingerprints are separate checks.

In Downloads, select a remote IP to open its details in place. Use WHOIS / reverse DNS to request a public network record and a reverse name after confirmation. The map is a separate action. A network registration cannot identify the person or prove which service used the address.

A public lookup discloses the address to the configured resolver and regional registry. Confirmation is per request. WHOIS here uses RDAP, the structured registration service. No payloads are inspected. Stop or pause process controls can affect every connection in a process. This build does not install a network filter or block individual ports.

Select a receiving connection in Downloads to inspect the process and its network endpoints. Follow the links to System map and Network. Missing or expired evidence stays visible without guessing the owner or filename. An incoming rate describes observed traffic. It cannot, by itself, establish a file transfer, a website visited, a remote device owner or the contents of an encrypted stream. Use the recorded timestamps to distinguish a past observation from a current one.

Network details come from local observations. For a fresh public peer, you can request a separate lookup. Confirming discloses the peer address to the configured resolver and the relevant regional Internet registry. The app consults IANA for the registry list. It never queries the selected peer. A registration country is an administrative field, not a location fix. Reverse DNS, a network holder and a common port cannot establish which person or service is using a connection. Results stay in memory for up to one minute. The underlying resolver can cache its own records.

Memory is the third synchronized row in Overview. Read estimated GiB and pressure together. Its dashed line marks the reserve boundary. Click to inspect current workload footprints. Hover or use arrow keys to inspect recorded times, Shift-click to compare, Escape to return. The detailed dial retains headroom, swap and reserve. Existing history keeps its seven-day retention. Samples predating RAM collection stay blank.

Resource colors distinguish load from attention. CPU and GPU bands use their calibrated watch and high percentages. Each Ethernet direction uses its own measured rate against the negotiated capacity where known. Mixed traffic, Wi-Fi and uncalibrated throughput remain informational. Disk pressure depends on delay and error evidence. Battery charge considers source and charging. Orange and red show elevated and high demand or a reserve condition. They never create incidents. Historical colors require original evidence. Saved samples retain the original aggregate color decisions and thresholds from build 116 onward. Earlier readings keep their original values and memory evidence. Progress, relative rankings and signal strength never stand in for hardware saturation.

The RAM arc, endpoint, Continuity bar and widget rail share one visual rule. Amber marks 80% or more estimated RAM use, elevated pressure or reaching the reserve. Green requires lower occupancy, normal pressure and room above reserve. The 80% cue is a display convention. RAM history uses this rule with the capacity and reserve recorded for each sample. Red marks critical pressure or zero estimated headroom. Gray indicates unavailable evidence. Gauge length is estimated occupancy. The caption reports actual macOS pressure independently. This affects no scheduling or alerts.

Overview → Top consumers shows CPU attributable to observed workloads with verified incoming SSH ancestry. Select the SSH strip to inspect active CPU rows. Choose Show SSH peers in that CPU table to request a temporary account view. It stops after 45 seconds, on leaving the view or when you choose Stop & clear. Peer addresses require a complete recent account observation. Use Processes to inspect more, including idle descendants. UID is the local execution account, and the session number is a local server PID. The recorded peer, if available, is a network endpoint. It can be a relay or a shared machine. The observation cannot identify a specific person. A detached job, a shared service or a VM's guest may have no observable link to its initiator. Sustained demand compares the leading group's measured CPU with its SSH subset over the same samples. Neither label changes scheduling.

The memory dial separates estimated physical occupancy from macOS pressure. Reserve is a target within physical capacity. Swap is separate from the RAM total. This session records the last 24 aggregate transitions in memory. Review time gaps before comparing observations. Show latest refreshes the list on demand without reordering text during inspection.

Network → Coverage distinguishes host TCP observations, IPv4 cache records, verified SSH processes and the optional account port view. A missing report is unknown. The local build does not grant Network Topology Observation. On macOS 27, access to IPv4 neighbors may require Apple's restricted capability in the sensor app. Presence of the capability does not guarantee TCP coverage. Use fresh, independent readings for verification. Never infer model idleness or peer ownership from a missing inventory.

## Expanding a section

Click its chevron or label, or press Enter or Space on the focused heading. Wrapped labels keep their text aligned. Transfer rows retain their trailing chevron. Progress inspection and job actions have separate hit targets. The compact view shares the control styles where the same controls are present.

## Upgrade safety

This candidate must not replace an active installation. Its version numbering has changed. Keep all prior records and private keys, test a copy on separate hardware and verify signing continuity before any upgrade.

An existing NAS requires a verified mount binding. Follow the [preflight steps](../docs/delivery.md) before expecting remote verification to resume.

The local measurement store retains full aggregate samples for seven days, including the original available calibration bands. Overview loads the latest hour in detail, then one point per older minute. Other recent samples remain in sample_cold116 in history.sqlite until expiry. The display never restores accounts, commands, socket identities or workload controls from these records. Existing transfer summaries keep their own minute resolution. Pre-upgrade thinning cannot be reversed.

## Existing controls

Process controls check the target again after confirmation. Quit and Force kill no longer request file attributes. Restart verifies the executable off the main thread. If that check expires or identity changes, review the result before trying again. An expired lookup cannot trigger a later action.

## Measurement safeguards

The native worker releases temporary decoding objects on each read. Continuity separates installed capacity from policy reserve. Chart inspection marks unavailable time ranges. Process attribution requires a matching GPU scope. A reset of the local event stream requires resynchronization.

On AC at the charge target, two fresh deficit readings can pace cooperative work. Higher stages require evidence of charge loss. Raw capacity thresholds are local policy, not manufacturer limits. Stage 2 can follow a 0.4% loss of full capacity, Stage 3 a 2% loss over at least 90 seconds with three readings. A falling displayed charge and critical conditions have independent protections. Open the battery detail for the evidence window and recovery policy. A hold requests safe checkpoints. Independent transfers may continue.

## Alert checks

Both banner controls use the same eight-second test. Expand Timing and audio to compare scheduled and observed times. Visibility, the 450 ms timing tolerance and local playback are separate checks. A quiet test chime uses 7% app gain when audio is idle. This does not set the Mac volume. Live alerts take priority over previews. Output level snapshots cannot establish the cause of a change or prove a sound was heard.

## Reading the dashboard

Use the section shortcuts under each heading to inspect a reading, find its source and review outcomes. Choose the density control to reduce padding while retaining the same measurements. Use the time controls on Overview to inspect aligned points. Empty or old readings are separate from zero. Rates on the physical link include local network operations. File receipts and checks refer to individual transfers.

Network groups the map, route history, service ports and inventory. An observed address does not prove device ownership or the physical route. Inspect known NAS paths in Storage. Multiple connections to a share are not additional capacity. The dashboard leaves operating system mounts intact.

Open Alerts to review current incidents before changing policy. Acknowledgment and resolution are distinct. For optional access to incident updates from local programs, see the [local incident reader](AGENT121.md).

## Comparing readings

History can align two metrics on the same timeline. Each graph has its own scale. The selected value comes from the actual sampled timestamp. An unavailable comparison remains a gap. If the inspected point leaves the retained window, the display identifies the fallback. Process labels include the PID. Before acting, check the selected process lifetime and owner. The compact panel keeps its controls above or below a scrolling region when alerts expand.

## Following simultaneous downloads

In Downloads and the overview strip, progress updates leave the order of active transfers intact. Model reports use a valid start time when supplied. The first observation can be later than the actual start. Look for a change of group when a transfer moves into verification, needs attention or finishes. Received bytes can include staged files. Check the verified count and completion receipt before using a model.

Traffic rankings remain dynamic. A burst of network activity by itself does not identify a download. The compact view summarizes activity. Open Downloads for individual transfers.

## Monitor overhead

Compare one-core CPU and host share for measured processes in Monitor overhead. Detached WebKit helpers can consume additional resources. Collection duration is elapsed time, not CPU usage. The native reader scans only incoming bytes and reuses the original JSON when adding dashboard fields. Compatible Apple GPUs share one hardware sample for device and client statistics. Full and compact views skip discarded chart work.

## Timeline coverage

The overview requests saved samples when it misses live frames. Expand Coverage under the history plots to inspect gaps and incomplete readings. Elapsed time between observations is different from an interval measured at zero activity. After a restart the first counter readings establish a baseline. Rates need a second reading. No activity is inferred across a missing interval.

## Power and background checks

The power inspector separates managed work from continuous integrity checks. On AC at or above the selected target, a modest deficit alone no longer repeatedly escalates a hold when charge is stable. Recovery takes one step per 90 seconds of distinct fresh observations. Falling raw charge, loss of AC, low reserves and conflicting readings still constrain recovery. Actual battery flow remains visible even when macOS reports charging.

Continuous NAS verification starts at 8 MiB/s. Auto mode probes up to 76% of reported default link speed (maximum 256 MiB/s), yielding to competing transfers, high utilization and resource pressure. The default interface is a proxy and can differ from the NAS route. Missing telemetry restores conservative pacing. Separate relocation checks retain 8 MiB/s. Reading and hashing now count toward each block’s pacing interval. The scanner defers on battery power, serious thermal pressure or critical memory pressure. A managed-work hold alone does not pause it.

## Evidence in Downloads

The integrity reader compares one SHA-256 calculation against both the prior signed baseline and any supported download fingerprint. Matched download records describe earlier verification. Current signed coverage is separate. Unsupported sources still get independent baselines. The signed history takes precedence over conflicting advisory data. A first-read mismatch stays open for review. No file is rewritten.

When SMB presents a previously verified ID again, the catalog can use its signed read on the same path with unchanged metadata, a continuous matching history and no ambiguous move. New IDs still require reading the bytes. After initial verification, only new or changed files and uncertain identities automatically require a content check. Unchanged files keep their signed records. Use Schedule full rehash to detect changes that preserve all tracked metadata. Copy authorization always requires the exact current signed identity.

## Asterlane Sensors

In Downloads → Coverage, inspect Apps or Launches & exits. The Sensors helper starts with the Mac monitor when enabled. Disable sensors clears the session list and remembers that choice across launches. Re-enable it here. No separate installation or login item is needed.

The helper reports up to 256 workspace apps over a private pipe. It sends a heartbeat every three seconds. Observations expire after ten seconds without a heartbeat. Up to 64 events from the last two minutes remain in memory. Search by app, bundle ID or PID. A missing reading means no fresh matching measurement. A process receive rate includes non-file traffic. Shared services, short-lived processes and encrypted transfers can remain unattributed. The helper does not read payloads or enable Endpoint Security or Network Extension providers.

## Reading Downloads

Use the five selectors above the transfer list. Press the arrow keys to switch sections. Expand a row for its evidence and last observation. Filters match the currently reported records.

- **Active** includes managed jobs, native publishers and observed browser partials. A full bar alone cannot establish verification.
- **Background** includes system operations and file queue work. Apple percentages describe a multi-step operation.
- **Unattributed** separates process bytes from file changes. Local copies, caches and streams may appear here. Shared helpers may serve several applications. No automatic controls operate on inferred associations.
- **History** preserves up to 256 outcomes for seven days. The on-disk receipt omits filenames, paths, request URLs and process names. A signal ending does not establish success.
- **Coverage** shows reporting limits. Add up to four local folders to watch direct children alongside Downloads. Clear removes the added bookmarks without deleting any files. Discovery reads metadata, not file contents. Per root it inspects up to 20,000 entries and keeps 512 recent events. Publishers and partials are limited to 1,024 each. Truncation is reported.

The native app uses local folder notifications and periodic scans. A short-lived file or process can disappear between observations. The process sampler runs about every five seconds. Process identity uses kernel start data where available and lower precision start times for restricted helpers. Asterlane never decrypts connections. The local build has no privileged Network Extension or Endpoint Security provider. Coverage names these limits explicitly.

### Verified Terminal downloads

This command starts a transfer. Use the verified local bundle selected by `app` in the [build instructions](../docs/release.md). Set `public_https_url` to a public HTTPS link without credentials, `expected_sha256` to a trusted digest and `new_path` to a new output file.

```sh
resources="${app:?Set app to the verified local bundle}/Contents/Resources"
"$resources/python/bin/python3.12" -IB "$resources/Transfer107/download.py" "$public_https_url" "$expected_sha256" "$new_path"
```

Each invocation accepts multiple triples. Each job writes a private, anonymous receipt. Transfer controls remain with the original tool. Other terminal activity can appear as observed process bytes. CLI receipts expire after 24 hours. Set ASTERLANE_LEDGER14=0 for a launch to disable aggregation.

## macOS updates

Downloads shows recent Software Update progress when the local macOS service provides it. The fraction covers the update operation, including preparation. It cannot establish file size, transfer speed or successful installation. Use Native transfers → Software Update for controls. The summary expires after 25 seconds without current evidence. Idle checks run every 16 seconds and active checks every eight seconds. On launch the collector checks the previous hour for preparation results. Earlier successes stay in History. Inbound activity lists measured process deltas for two minutes, including local traffic and helpers. Short-lived activity between samples may be missed.

## NAS file identity

Downloads shows the current filename, check trigger, SHA-256 comparison, coverage and per-file time estimate separately from unresolved notices. A changed SMB file ID triggers verification. A move requires the signed disappearance and a unique destination originally recorded with the same file ID, SHA-256, length, modification time and access metadata. A matching name or digest alone is insufficient. An unavailable share, conflicting copy or changed content suspends recognition. Two consistent surveys confirm incident clearance. The original history remains available. Unrelated NAS renewals still count against full coverage and copy safeguards.

## Reading integrity progress
The alert clock measures time since the incident opened. Each file has an independent read clock and byte counter. A remaining time is an estimate for one file only. It appears after at least three seconds of measurable reading. A full bar means the bytes were read. Only signed evidence and separate catalog checks clear a finding. Review notices opens the evidence without changing it. Verify again requests a catalog check and does not force a full rehash.

## Live critical alerts
A slow red glow identifies open critical alerts on the affected view, in Notifications, in the incident desk and in compact mode. Acknowledging an episode stops its pulse while retaining its status. Recovery, stale readings, static alerts and macOS Reduce Motion suppress the effect. To choose static indicators, open Alerts and select Use static alerts. Watch notices stay steady. A full processor with no measured contention only receives a short blue cue.

## Integrity on shutdown
A normal exit allows up to 12 seconds for a signed write to finish. After a forced exit, verify the latest checkpoint against the signed journal before resuming if a discrepancy appears.

## Selecting a live workload
Top consumers changes as jobs start and finish. Check the proposed group before switching from a frozen list. If the target has changed, select the current row again. Opening a snapshot never authorizes a process action.

## Reading model activity
The 90-second review timer excludes earlier idle time. A last logged phase describes a past event. A missing rate is unavailable, even when the server is listening. Review recent output and the activity evidence in Inference before deciding whether a server is busy. Verify again collects new observations and leaves the model running.

The dashboard labels managed inference by its verified local alias. The network map keeps printers with unconfirmed bands separate from reported radio counts.

Network shows router associations, plotted addresses and unresolved records separately. Advertised IPP services can appear without a router radio assignment. A matching local queue confirms configuration only. The monitor cannot infer a printer’s wireless band from a nearby bridge.

This release separates measurement validation, prior observations, incident delivery, permission checks, local advice, timeline storage and dashboard publication. See [Source layout](#source-layout) for the relevant files.

Preserve the existing history database, settings and agent sequence numbers. An invalid local choice file disables local integration. Use Local assistance to review choices before activation.

Use the [presentation guide](presentation13/README.md) to edit the interface in a development copy. The build checks the generated page and rejects stale resources.

## Source layout

- `asterlane_core/` contains shared measurement, baseline, event, history, permission, advice and publication logic.
- `presentation13/` contains the template, views, scripts and styles.
- `pulse.py` coordinates sampling. `main.swift` owns the Mac window and native bridge.
- `Transfer107/` contains the managed transfer worker and command wrappers.
- `bind_volume.py` checks existing NAS verification anchors.

## Distribution

The Mac desktop, Python companion and Sensors helper share one release record. This repository provides source and documentation only. The local build uses an ad hoc signature that cannot authenticate the publisher. See the [distribution requirements](../docs/release.md) before considering deployment.

### Checking a banner or inference warning
In Alerts, choose Preview banner. Both the preferences and Test alerts dialog show the latest test in this session. macOS must report the panel visible, inside a display and with the expected controls at 0.5, 4 and 7.5 seconds. The receipt reports closure separately. A live alert supersedes the test. No screen recording is used.

Verify again observes two new readings. A completed check can confirm that a watch is still warranted. A quiet inference server may be waiting for requests. Verification does not wake or stop it.

## Build 92 operating notes
Integrity recovery needs new, complete evidence. Full rehash requests survive a restart. A signed pending checkpoint can finish an interrupted pointer update only with exact matching history. Keep ambiguous or incomplete records for independent review. For an encrypted archive, test restore before relying on it.

Review applied and pending holds in Local assistance. Observe only affects automatic responses. Reader requests have independent authority and expiry. Missing GPU attribution is insufficient to certify a model idle. Compare active transfers against stored and verified bytes separately. The storage split uses a matched APFS sample.

External model services are optional and are not bundled.

## Build 121 revision 2

Priorities separates observed host load from confirmed macOS priority changes. Sustained, individually small local compiler workers can qualify together when they share a verified parent, consume a core in aggregate and pass the same workload protections. An unknown result means a current confirmation is unavailable. An SSH connection alone never authorizes a priority change.

The CPU inspector's temporary peer view and the live Ports & services inspector show reciprocal local TCP connections from observed SSH jobs through an SSH forward when the account can see both endpoints. Lima connectivity does not identify what executed inside a guest. The live link evidence clears with the socket view. Priorities distinguishes observed Apple virtualization services by PID. The private 24-hour review retains up to eight same-account VM identities and measured host footprints and CPU. Guest limits, guest failures and other accounts remain outside this source.

During a slow cycle, the dashboard retains its last reading and indicates its age. After six seconds a passive sampler can collect actual CPU and RAM observations until recovery. The next successful history transaction saves up to 90 pending observations. Other resources can still show gaps. Sustained elevated memory pressure can produce a quiet visual warning. No VM is suspended, terminated or controlled by this diagnostic path.

## Build 126 · scope and recovery

Downloads → Integrity → Verification scope lists the monitored roots. Only the named folders are covered. The trusted content journal remains local. Advisory SHA-256 receipts are evidence from a download record, independent of the journal. An unsupported source, missing record or unreadable manifest does not establish trust. A file identifier renewal can require a fresh read.

To bind a different Finder mount of the **same** SMB share, use the bundled interpreter from the app Resources directory. Run `./python/bin/python3.12 -B -m asterlane_core.verification_scope "/Volumes/YourMount"`. The command only prints a proposed binding. Compare the output with the existing mount and verify the endpoint and public checkpoint key agree. Do not adopt an unrelated drive under the same history. Preserve any pending checkpoint handoff before changing mounts.

The optional, owner-controlled file `~/Library/Application Support/Asterlane/verification-scope.json` accepts that `mount` object and an optional `providers` array. Each entry has a `directory` directly under Application Support, a `repository` of the form owner/name, a pinned 40-character lowercase hex `revision` and a unique `folder` directly under AI/Weights. Use local manifest.json and status.json pairs in the same complete, verified format as the acquisition adapters. Only comparable raw SHA-256 records are imported. The profile must be a regular file owned by you, mode 0600. Apply mount changes only between sessions at a signed checkpoint. Preserve the previous profile to reverse the mapping. Without a valid mount binding, verification covers local roots only. A failed mount check blocks NAS verification. Never transfer a local profile or key material with an app release.
