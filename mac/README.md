# Asterlane desktop guide · 1.0.0rc30 · build 155

## Before you start

This source preview includes the Apple Silicon desktop and its Sensors helper. The [browser companion](../README.md#first-run) runs separately and cannot issue Mac commands.

1. On macOS 14 or later, follow the [build and self-test instructions](../docs/release.md) in a clean copy of the source. Build outside the checkout. The hidden self-test runs without starting the operational worker.
2. Keep existing installations and active jobs in place. For a first operational launch, use a separate test account or Mac without existing Asterlane state. The app can read process information, discover devices and inspect accessible folders, including Downloads. Review [permissions and migration](../docs/delivery.md) before opening it. Grant only the access you need.
3. Start in **Overview**. Check that the time advances before interpreting rates. Focus a resource row and use the arrow keys to inspect a past reading. Press Escape to release the pin. Use Live to leave a historical window. Use **Compact** to switch between Overview, Work, Traffic and Power.

The seventeen views share responsive section shortcuts, inspection controls and an attention system that distinguishes keyboard focus, watch, active urgency and missing data. An urgent cue fades under the visible instrument. Reduced motion keeps the cue steady. See Alerts & thresholds to inspect the episode and its evidence. A busy resource may be doing useful work.

Review the live input, demand and signed battery flow together. Remaining charge is separate. History shows the spacing between observations and any gaps. Data can be incomplete for work launched elsewhere.

## What changed

Click the Asterlane logo or choose What changed in History. The release label and build number must agree with the Mac menu and release record.

### Build 155

Compare the pressure track with physical memory use. The peak identifies a sampled high point in the selected window. Inspect process details before acting. A current process list cannot prove which workload caused an earlier peak. Unknown readings and gaps stay visible.

### Build 154

Open **Machine → Memory** to see how much RAM is in use and whether macOS reports pressure. Use the 5-minute, 15-minute or one-hour history. Pin a point with a click or the arrow keys. Escape returns to live readings. Missing samples leave a gap. The dashed reference marks the reserve target. High occupancy alone does not establish a shortage.

Headroom is an estimate. The reserve is a planning allowance, not allocated memory. Wired pages stay resident. Compressed pages occupy physical RAM. File-backed pages may be reclaimable. Shared GPU allocations and process footprints can overlap. Swap used is a stock on disk, while swap out is a rate. Do not add these figures together. Select **Plan a workload** before starting a large task.

Search or sort the process list and use **Controls** only on an eligible process. Inspect identity and origin first. A paused process can retain its memory. Terminating an application can lose unsaved work. The browser companion offers a read-only resident-set sample and history using its own collector. Compact mode retains the quick pressure indicator.

**Waves** displays up to 40 registered jobs. Expand a checkpoint for counts, last measured limits and archive evidence. A pause or stop takes effect at the next safe boundary. Resume returns a job to the queue. A separate trusted executor must be running for further progress. Stopping does not remove verified records. Only the selected job is affected. No guest, network service or Docker daemon starts when the page opens. The optional Python ledger and executor interface in this source do not include a guest image or personal execution policy.

### Build 153

Open Inspect from Overview, the status clock or the compact dashboard. The inspector freezes a local snapshot. Choose a metric and use the sample slider or arrow keys to move through retained readings. The solid line shows the selected interval. The dashed line uses the same scale for the previous interval. Each point comes from a measurement. Gaps mean there is no reliable comparison. A missing workload record stays unknown even if the same process is active now.

Select Latest sample to capture again. Go to peak selects the most recent tied maximum within the chosen window. In Overview, the Battery low shortcut instead jumps to the minimum. In a narrow window, open Peaks first.

Use System map to follow resource relationships, Hardware to inspect individual components and Downloads to inspect transfer activity. Total traffic includes activity that may have no associated file.

### Build 152

In Overview, move over the resource timeline to compare readings at the same time. Click to hold a reading while new samples arrive. With the chart focused, use the arrow keys to move between samples and Escape to release the pin. Use Live to leave a historical window. Check the selected timestamp before comparing it with current workload or power information.

Read incoming and outgoing traffic separately. A gap means the Mac has no usable reading for that interval. A measured zero means the source reported no activity. Neither a change in traffic nor a simultaneous CPU peak identifies which app caused it.

For current power flow, follow input to the Mac and check whether the battery is charging or helping supply demand. Readings in watts describe power. The battery percentage shows how much charge remains.

### Build 151

In Network or Downloads, check the sample time and coverage. Connection history groups partial samples separately from interruptions. A TCP closure reported by macOS without byte counts is kept as a socket observation with unknown totals. The last change in bytes cannot be measured. A connection with the same addresses and ports later starts a fresh baseline. A blank reading with no confirmed closure still produces a partial sample notice. Incomplete endpoints cannot be attributed safely.

A partial sample can still contain valid readings for other connections. The comparison needs two consecutive usable readings and can remain partial while the next baseline is collected. Older observations retain their original classification. When upgrading from an older collector, expect a new baseline at the sampler transition.

### Build 150

Use the left rail to move between views. Use Back in the view rail to retrace an investigation. It remembers up to 32 view locations in this window. Selection controls keep working independently. Returning never replays a command. Narrow windows show icons. Use Find view for labels. The active view has a filled marker, and alerts keep their own counts.

In Overview, move across resource history to compare the same instant. Use the keyboard or select a point to inspect it. Return to live readings when done. The time on a past sample can differ from the latest workload list. Missing history is unavailable. Related changes alone cannot identify the cause.

In Compact, choose Overview, Work, Traffic or Power. Each tab remembers its scroll position during the session. The Power tab separates current flow from reserve. A minus sign indicates energy leaving the battery. Select a reading to open its detail. The view, density and appearance controls never change job scheduling.

### Build 149

**Read the power strip.** Battery percentage shows reserve. Green is above the low limit, amber is low and red is urgent. The signed battery flow shows charging in green, draw in red and balance in neutral. Red flow alone does not signal a fault. A depleted battery can be charging. A rising battery can still have lost charge over the past five minutes. The five-minute change is in percentage points. Policy stages describe protective actions and can persist during recovery.

**Check the power budget.** Green input covers demand. Amber means the battery is helping a connected supply. Red input means no measured input during a deficit on external power. Amber demand signals reliance on battery assistance or less than about 10% of the selected rating left. Red demand exceeds the selected rating. A rating is a ceiling, not a measurement of wall power. These cues do not trigger actions. Battery-only operation has no adapter budget.

**Check the sample age.** Held values retain the last valid measurement and show its age. After a source change, conflicting readings or expiry, wait for a confirmed sample. Gray indicates unavailable, historical or balanced values. Open the strip for the source timeline, energy and policy details.

### Build 148

Select the power strip in **Overview** or use **Hardware → Hardware map → Power → Power signals**. The compact Power view shows the selected port when confirmed. Use the full dashboard for diagnostics. The browser companion does not request administrator access.

**Follow a source.** The selected port is the connection macOS chose. A wattage next to a port is an offered or selected rating. It is separate from measured input. A display can also offer power. The new watcher listens for local adapter notifications, briefly samples more often on changes and checks every eight seconds otherwise. Periodic mode is the fallback. Port selections expire after 12 seconds. The short timeline covers observed transitions in the last ten minutes of this session. A return measures time between observed elections. That includes negotiation and is not a cable outage duration. A profile index is not a physical port. Expand the counters for further evidence.

**Check a dropout.** Distinguish a switch to a different input from a new rating on one input. Inspect the time and current draw. An increase in a port counter cannot identify a failed part. If drops recur, wait until work can be interrupted safely and isolate one variable per trial. Compare the power supply alone, a known-good cable and a separate compatible supply. Leave active data and display connections untouched. A missing, conflicting or expired observation cannot support a runtime forecast. Mixed intervals remain useful for whole-system history only.

**Read energy.** History shows energy over the requested range, including observed and uncovered time. Totals begin with the first full interval recorded by this version. Battery gain and draw use the net change within each interval, so shorter changes can cancel out. Mixed intervals may span supplies. No synthetic data is backfilled. In Workload history choose **Session Wh** to rank processes by energy observed during continuous scans. Losing a measurement or the identity of a process starts a new total. Thread activity shows time, not a physical wattmeter.

**Component estimates.** On Apple silicon a local, isolated reader checks the available operating system energy counters about every four seconds. These interfaces can change with macOS. The reader needs no administrator access. A stationary counter cannot establish zero use. Component, process and device estimates can overlap and cannot be added to derive host power. Do not compare these readings as calibrated electrical measurements across machines. Estimates are advisory and do not authorize or prevent work.

**Optional Apple sample.** Choose **Check with Apple powermetrics**, confirm in the desktop app, then authenticate only in macOS if requested. Cancel to stay with the passive reader. This requests one two-second CPU, GPU and Neural Engine sample using Apple's tool. No caller-provided commands, persistent helper, process sampling or automatic retry. Only the parsed estimates and time are shown. A missing or rejected result leaves live monitoring available. An accepted sample remains separate from the live readings until another check or the end of the window session. Hardware support varies.

### Build 147

Choose **Hardware** or **System map → Hardware map** to inspect this computer. Select a component to see its function and readings. With the keyboard, Tab to a component and press Return or Space. Select **Workload detail** to follow its activity to Overview. Select **Power signals** for adapter, battery and system measurements. Open Graphics or Network hardware for the corresponding device views.

The center identifies the system model and platform target where reported. This is a functional map. A line does not establish PCIe wiring, data movement or a power rail. Use PCIe & slots for confirmed OS links. A driver confirms registration only. CPU groups and caches come from the host. Shared memory is counted once. A temperature is the peak of its reported group. Fan readings may lag activity. Storage and network rates cover the host. Whole-system demand is not distributed across components. Device power appears only when the GPU driver reports it.

Board details refresh on the existing inventory cycle and expire after 135 seconds. Device activity and thermal reports have shorter validity windows. Missing readings remain unknown. This map is local to the desktop. The portable browser view retains aggregate metrics. No hardware identifier unique to the unit, new permission or background service is required by the map.

### Build 146

Open the Overview power strip, or open Battery from the compact view. Under **Power signals** compare the share of demand supplied by the adapter and battery. The strip reports watts at the computer. A charger display may show more than one output. The split is only available for consistent readings with an attached adapter and no charging surplus. The last complete sample can stay visible as history. It never drives decisions.

**Charge & health** separates the current charge from the OS maximum estimate. Full / design uses raw capacity counts. These estimates can differ. A design cycle count is a reference, not a prediction of remaining life. Energy in Wh uses the pack voltage observed at that moment. Voltage times current is a cross-check of the same telemetry, not an independent wall measurement. Missing flags, timers and estimates remain unknown.

Expand **Sleep, wake & energy modes** to compare configured profiles and active sleep holds. The live OS Low Power signal is separate. Use **Battery settings** for supported macOS controls. This opens the pane without changing settings. The 90% and 100% recovery targets pace Asterlane-managed work. They do not change the hardware charge limit. **Charging diagnostics & estimates** shows available controller codes. No numeric code alone authorizes an action. Battery samples expire after 90 seconds, configured profiles and sleep holds after at most 90 seconds, health after five minutes and the live Low Power indicator after 15 seconds. No additional permissions are requested.

### Build 145

During an adapter change, a delayed reading or a brief sensor gap, **Last sample** identifies the time of the most recent complete set of watts. The numbers describe that instant only. Arrows, live flow advice and reserve estimates wait for a confirmed reading. The sampler keeps one set in memory for up to three minutes from its source time. It never fills a missing value with zero or combines numbers from different samples. The fallback never controls jobs. If no usable sample remains, check the status in the power strip and wait for an update. Charge percentage can still be available separately. When instantaneous current and the power snapshot point in different directions, **Conflicting readings** marks the uncertainty. The sign on a historical measurement describes that sample only.

### Build 144

#### Why does my battery drain while plugged in?

Select the **power strip** in System overview. **AC input** is power arriving from the selected supply. The rating is the power profile advertised to your Mac. Actual draw varies. The Mac uses one source at a time. **Demand** is the total power the system uses, including hardware and connected accessories. **Battery flow** is positive while storing energy and negative while helping power the computer. For example, 80 W coming in and 110 W used means the battery supplies about 30 W. A charge flag can lag behind the measured flow.

Compare the latest snapshot against the average. The average uses changes in hardware totals over a common sample count. Its battery balance is input minus demand. The snapshot uses the separate battery reading. Held readings are over ten seconds old. Readings older than 90 seconds are stale here. A busy chart or refreshing window does not make a reading newer. An unavailable sensor or an interval with missing counts can leave a blank. An estimate to 5% requires measured capacity, pack voltage and sustained discharge over at least 30 seconds and ten samples. It assumes the same drain continues. Charging, changes in the selected supply and uncertain evidence can remove the estimate.

Compare power profiles with the list of physical connections. Profile order does not identify a port. Connection counts can predate the app. Watch for new increases and changes to the selected rating. Ports refresh about every 15 seconds. Changes are observed during sampling, so short transitions can be missed. The recent list keeps up to 24 events across ten minutes. Check a suspect charging path with known good equipment at an idle time. A count alone cannot prove a hardware fault.

#### Which work was active?

Choose **Workload history** in Overview. Rank by estimated watts, GPU time in milliseconds per second or CPU percentage per core. Select **Peak demand**, a bar or a position on the keyboard slider. **Live** restores current rankings. Each demand point records the leading measured jobs within six seconds of the source reading. The current page keeps up to 320 points over 30 minutes in memory. Older battery charts do not contain this list. Gaps indicate missing observations. Process counters do not cover every hardware cost. GPU time can overlap and a nearby job does not prove causation.

The list keeps the selected row in place while you inspect its thread control. Choose **CPU threads** on a live process for a short read-only sample. The identifier and cumulative CPU time change are shown for up to five threads. These are milliseconds of work, not electrical watts. An exited, inaccessible or replaced task may have no result. Guest details and remote origin require direct evidence. These diagnostics cannot pause work or change charging settings.

### Build 142

In Overview, compare measured temperatures in degrees Celsius with each reported fan speed in revolutions per minute. Inspect the series at the same time to see whether temperatures rose before or after fan speed changed. Fan speed alone cannot identify a cause or indicate an unsafe temperature. A stopped fan may report zero. A missing sensor does not. Unsupported board readings remain unidentified. The operating system retains control of cooling.

### Build 141

**Why does verification slow down at 100%?** The displayed percentage can hide a real loss of charge. Open Downloads and inspect Verification pacing. Compare the current limit, the measured transfer rate and the latest power readings.

In stage 0 on AC, **Stable full charge on AC** allows ordinary adaptive pacing through one small negative reading. The battery must report full at 100%, with charging off, at least 99% of raw capacity and a flat five-minute percentage. Three distinct readings over at least 90 seconds must show no loss of stored charge or growth in the gap to full. Both the power reading and the current converted to watts must stay within 0.25 W or 0.3% of battery capacity per hour, whichever is smaller. This is a software tolerance.

**Checking full charge** means the evidence is incomplete. **Repeated battery draw** means another negative reading occurred in the three most recent samples. Protection remains in place for repeated or larger draw, conflicting readings and declining capacity. Thermal, workload, link and higher power-stage limits remain independent.

### Build 140

**Read the verification budget.** In Downloads, compare the applied limit in MiB/s with actual progress. The 8 MiB/s starting budget is a fallback. Automatic pacing uses the observed SMB path when available. A single read taking 350 ms or more triggers a short two-second limit. A delay of at least a second or a second slow read within ten seconds triggers ten seconds of protection. Signing and hashing still count toward elapsed work. Only time spent reading triggers the slow-read limit.

**Check the power evidence.** At 100% on AC the system can still draw from the battery. In the first conservation stage a steady full battery can qualify for up to 12 MiB/s after three distinct readings spanning at least 90 seconds. Stored charge must be close to full and stable or rising. Discharge cancels the trial. Other workload, power and link limits still apply.

**Understand the traffic.** An IPv6 address can be globally routable and still belong to a local file server. For bandwidth decisions the app checks the mounted session, local subnet and matching kernel socket. Physical byte counters and connection history retain that traffic. Uncertain traffic stays in the estimate.

**Why is a file checked again?** A network file can receive a different identifier after a directory or mount change. A previously unseen ID needs a content check even when size and timestamps match. Asterlane retains the prior fingerprint. An unchanged file can reuse a previously verified ID when all identity checks still pass.

### Build 139

**Understand an existing connection.** Expand SMB connections in Storage or Network, or use the compact Traffic shortcut. Compare the adapter carrying traffic with the wired candidate and the default route. A cable can become available after a connection opened. macOS may also select a different route for a server address. Asterlane cannot reconstruct the original choice from current observations. It leaves mounted shares connected to protect open files.

**Read the evidence.** Multichannel describes negotiation for this session. Off does not prove the server lacks support. Channel count comes from active SMB channels. Multiple channels can share an adapter. Recent byte movement may include protocol traffic. Quiet counters cannot rule out open work. Missing or expired evidence is unknown. The app does not infer a maintenance window from these readings.

**Verify a transition.** Let transfers, open files and integrity checks finish on all clients before scheduling changes. On a fresh approved connection, confirm the same shares and inspect the actual adapter again. For a controlled failover test use a disposable transfer on an isolated network. Confirm a wired path first, observe the Wi-Fi path during loss, and compare end-to-end bytes and checksums after recovery. Check the path again when the cable returns. A wired candidate alone cannot prove a successful switch. Consult the [macOS SMB Multichannel guide](https://support.apple.com/en-us/102010) for prerequisites.

### Build 138

**Check network drives.** In Storage or Network, expand the SMB section. The observed adapter comes from the active connection. The default adapter handles ordinary routing. The preferred adapter is a wired candidate. A reported link speed in megabits per second describes the link. Receive and send rates in bytes per second describe recent socket activity. Two shares on one connection do not each get credit for all its bytes. Missing or mixed evidence can prevent an exact rate or adapter from appearing.

**Reconnect without disrupting work.** With no SMB shares mounted, the first eligible attempt allows up to four seconds for the wired default to settle. After 750 ms of stable Ethernet and a matching service, Asterlane requests fresh negotiation. Later retries use normal session handling. It keeps the approved local name and leaves address selection to macOS. An existing session stays in place even if a cable arrives later. Ordinary reconnection remains available over Wi-Fi. A new session can still use Wi-Fi. Check the observed adapter after reconnecting. Do not eject a share just to change the transport during a transfer or verification.

**Optional wired preference for SMB Multichannel.** This requires server support and a new session. With all enrolled shares connected on the approved network, run `Asterlane.app/Contents/MacOS/Asterlane --prefer-wired` from the folder containing the app. It creates a private, server-specific `~/Library/Preferences/nsmb.conf` with `mc_prefer_wired=yes`. It refuses to replace an existing configuration, override a system file or write in a folder other users can modify. If a policy already exists, have its owner review it. To undo, move aside only the unchanged preference file created by this command. Forgetting a share leaves that separate macOS preference intact. The command does not change the NAS or disconnect anyone.

### Build 137

**Reconnect approved shares.** First connect your shares in Finder. The primary verification share must already be bound and have its matching public key. From the folder containing the app, substitute the exact mounted paths for these examples. Use a private network and a local server name ending in .local. The Mac must already be able to connect without a password prompt.

```sh
app="Asterlane.app/Contents/MacOS/Asterlane"
"$app" --remember-shares /Volumes/Primary /Volumes/Archive
"$app" --check-shares
```

The desktop checks for absent shares while running, including after launch and wake. The saved profile stays on this Mac. A different network, an occupied path or unavailable credentials can prevent a connection. Reconnect in Finder and check again. Asterlane never ejects a volume to test it. Use the app menu to pause reconnection, or run `"$app" --forget-shares` to remove the preference. Reconnection does not expand your verification scope.

**Resume a verification.** During normal checks, the Mac periodically saves a small signed record of the SHA-256 working state for eligible large files. The file contents stay at the source. A durable restart point is distinct from a completed verification. After interruption the last uncommitted block may be reread. Changed file identity, an invalid or expired record, an explicit fresh review or unsupported system state can require a new read. A file is verified only after the whole digest and final identity checks succeed. Preserve the private application support folder.

**Read the speed limit.** A confirmed SMB channel can use a different adapter from the default route. Estimates guide scheduling. They are independent of the actual file read rate. Missing or conflicting measurements, battery protection and competing work still constrain verification. A connected drive can be waiting for capacity.

### Build 136

**Read a partial socket sample.** In Connection history, Socket only means macOS reported endpoints without byte counters. The record cannot establish a transfer. The gap filter includes partial samples and interruptions. Expand a row for its reason. Totals stay unknown across the missing measurement. Two consecutive usable samples restore the comparison.

Choose **Downloads → History** to search up to 256 recent records from the last seven days. The compact shortcut opens the full history. Filter by source or outcome, or search for the model folder or drive. An observed file can be a local change. It does not prove a download finished.

Choose **Remember destinations** on this Mac to keep future locations for supported managed downloads, verified copies, snapshots and observed file arrivals. This is optional. Paths and available hosts stay in private local records. Turn it off to remove those records. Existing model library receipts can locate recent model folders independently. History distinguishes the original worker drive from the catalog location when a model moved.

Inspect the destination before revealing it in Finder. Asterlane checks the identity again and never opens the downloaded content. Reconnect an offline volume before retrying. Missing paths, independent browser activity, system services and encrypted transfers can lack a destination. Connection history remains separate.

### Build 135

**Inspect traffic on this Mac.** In Downloads or Network, open Connection history. Compact Traffic opens the same inspector. Expand Interface details for changes since the last reading on each en interface, including Ethernet and Wi-Fi where available. These are link counters. A socket can use a tunnel or a different route.

Choose **Inspect for 30 s** for an optional loopback reading. The first sample establishes a baseline. Subsequent samples show bytes received on lo0 during each interval. Sending and receiving on this interface overlap, so the inspector counts only the receive side. Stop at any time. Closing the inspector ends the inspection. This feature uses counters on the existing sampling clock, with no packet capture or extra system permissions. Existing history can still contain sampled local sockets and direct client events.

A queue backlog, stale sample, counter reset or permission loss ends the inspection. A read above 10 ms of thread CPU or 100 ms elapsed triggers 60 seconds of cooldown. Physical readings resume after cooldown. Start another local inspection explicitly. A missing link reading is unknown. CPU time measures physical counter collection. Loopback uses the overview’s existing interface snapshot and its own sample interval. It adds no network query.

**Follow a direct connection.** Filter by connections in history. Local inference, managed HTTPS, the local broker, paired-device clients and Home Assistant can supply direct events with history enabled. Multiple responses may share one connection. These event records do not establish file receipt, identify every app or prove complete coverage. URLs, credentials and body contents are excluded. Before a downgrade, drain the history delivery queue. Keep pending data for a compatible reader if delivery is incomplete. Build 134 cannot replay the two new device source names.

### Build 134

**Read the comparison.** In Downloads, Network and compact Traffic, check the sample time before investigating a gap. Links shows byte changes across en interfaces, including Wi-Fi and Ethernet where available. Sockets shows changes on non-loopback TCP and UDP endpoints present in adjacent samples. New TCP pairs counts first observations of endpoint tuples, including sockets that were already open. It is not a count of all connections. Partial indicates incomplete information or imprecise process identity. Unknown values are distinct from zero. Readings expire after 18 seconds.

A link can move without a matching socket change because of protocol overhead, a tunnel, timing, a socket between readings or an unavailable owner. Do not subtract these totals, add the two layers or infer an intrusion. A healthy sampler can miss brief activity. When the independent sampler disconnects, local sampling continues and the app retries after one, three and twelve local periods. A new baseline separates sources. After persistent failure the local sampler remains active until restart. Revoking history stops recording.

**Inspect historical traffic.** Received, Sent and Both include positive sampled activity, process-only changes and measured terminal socket counters. A final socket total can overlap earlier samples. A process-only observation cannot identify a destination. The live list requires a measurable delta. An idle or newly opened connection can appear only in history.

**Record one short curl transfer.** Enable local connection history first. From the app's Contents/Resources directory, set a public HTTPS URL and a new output path. Use a non-sensitive label. The following command is optional.

```sh
./python/bin/python3.12 -IB asterlane_core/operations.py --label "Project license" --curl-report -- /usr/bin/curl --output "$HOME/Downloads/project-license.txt" https://raw.githubusercontent.com/kamilkhoury/Asterlane/main/LICENSE
```

This mode uses the system curl for one GET without redirects, user configuration or other curl options. It refuses to overwrite an existing output file. A failure may leave an empty or partial file. The report records the observed local and remote endpoints in private history if curl supplied an unambiguous pair. The peer can be a proxy. A command result does not establish file integrity. The private endpoint file curl-peers134.json is joined by exact operation ID and pruned on receipt updates. Keep this file and local history private. Older clients do not support these reports. Before downgrading, verify delivery is complete and no transport queue remains. Older builds cannot replay the newer curl or idle-peer evidence. If a queue remains, keep it intact and recover with a compatible build first.

### Build 133

**Where did a short download go?** In Downloads, recent supported Terminal operations stay above the transfer tabs. Click a command to inspect its start and result. The six most recent entries prioritize running commands. Use History for older results. The compact Traffic summary links to the same evidence. A completed job leaves the active list. A command exit describes the process. A separate archive check is labeled only when its result was associated with that operation. This label describes a past check, not current file contents.

**Use an optional project name.** With private history enabled, invoke the command runner documented below. Put --label "Project name" before --guard or the command separator. Choose a non-sensitive display name. The label remains in local command metadata for up to seven days or 256 starts during collection. The monitor never copies the argument list. Commands launched outside the runner may appear only as sampled connections. An incomplete result means the runner no longer has a confirmed live identity or terminal receipt. Never retry a real operation solely because an outcome is missing.

**Connection evidence.** A supported client can report a connection attempt, open, failure or close with an opaque flow ID. Inspect the corresponding rows in Downloads, Network or compact Traffic. Local transport counters may include TLS overhead and exclude content supplied by caches. Unknown totals remain unknown. File bytes, peer delivery, checksums and command outcomes are separate. Avoid adding the two ends of a loopback flow. No packet recorder or firewall is installed.

A private producer queue holds up to 2,048 transport events with reserved loss reporting. Delivery is acknowledged after commit. Preserve pending-transport.json if delivery fails. An abrupt crash before the first durable batch, revoked consent, storage exhaustion or overflow can still leave gaps. Check pending counts, reported losses, source time and errors before using the evidence. The agent changes command adds attempt, close, failed and operation notices with opaque flow IDs when available.

**Dashboard continuity.** When private history is enabled, a user-local process performs the existing five-second sampling. It retains at most eight bounded observations in memory and normally exits within about 40 seconds after disconnection. A compatible reader can recover adjacent samples from the same generation with a matching committed cursor. Interrupted or ambiguous continuity cannot prove activity. Sampling falls back to the local worker if the separate process is unavailable. A gap may remain when first migrating from an older build. Stop collection by withdrawing the history marker. Local command-start records, queues and history remain sensitive after shutdown and must stay out of support bundles.

### Review and receipt controls

Open **Outbound review** in Downloads or **Connection history** in Network or compact Traffic. Choose **Trace** to see a saved review and its exact sampled socket. The review preserves the observed interval. Its socket record may continue to accumulate bytes. Eight recent alerts fit in the live list. Browse saved reviews for older cases. If a record predates these links or its evidence expired, use ordinary search for context only.

**Guard readiness** is specific to each supported tool. Learning, missing, ambiguous or stale evidence defers an explicitly guarded launch. A delayed launch requires the original decision ticket, all original connections and a fresh reading on the same boot. A missing socket requires manual review. A tool with no live matching evidence can stay unavailable. No system filter is installed. Ordinary launches and existing sessions continue.

**Delivery and retention.** Saved operation results are acknowledged after commit. The private pending-receipts.json queue holds up to 1,024 redacted results and 256 KiB for replay during active collection. Protect it like the database. Retries recover durable entries after restart. A crash before the first save depends on the publisher retaining its result. An overflow counts rejected attempts. Errors count failed attempts, not lost operations. If storage is unavailable, retain the original files, check permissions and free space, then retry. An unreadable queue requires separate review.

The estimated history window uses newly stored rows over up to 15 minutes after at least one minute and ten rows. It is capped at seven days. It can change with activity. The oldest retained time is the actual limit observed so far. Inspection uses a time-limited read-only snapshot. Retry a busy search with a narrower filter.

**Local change summaries.** With private history and fresh local assistance in Read only or Guard mode, run the bundled Python with agent121.py changes. For the next page pass --since and --epoch using the returned values. Read until more is false. This one-shot command returns at most 64 immutable notices, including operation starts, attempts, opens, failures, closes, process-only events, gaps, receipts and reviews. Each includes a time and row number. Opaque case or flow IDs appear where available. See the [local reader guide](AGENT121.md#connection-changes). A gap can indicate collector loss, expired history or a changed stream. It omits live counter updates, addresses, file names and process IDs. It grants no control.

### Transfer evidence and command receipts

In Downloads, the **Outbound review** button opens the same private history available from Network and compact Traffic. Ordinary searches can match both ports and PIDs. Use the exact case link for a review. Inspect a current process separately before making a decision.

**Direct connections** are events from the managed HTTPS client, local inference client and broker. They record successful socket establishment, including very short connections, without a byte estimate. The peer can be a proxy. Only a matching managed task ID can add an outcome. **Process only** records a change in a surviving process with no visible socket at either sample. These records cannot supply an address. Do not add them to link totals. A complete uninstrumented session can leave no record.

**Operation receipts** include eligible native file progress publishers and opt-in command launches. Published means the publisher reached its own total. Publisher ended can have an unknown outcome. Individual browsers and sync tools may choose not to publish. Foreground command receipts use fixed tool and operation labels, a random identifier, times and exit status. No shell hooks are installed. Exit 0 does not establish a verified transfer. The private operation buffer retains at most 256 results or seven days under normal collection. The publisher buffer retains up to 64 recent outcomes for 30 seconds. History has its own limits below.

#### Run a command with a receipt

Enable private connection history as described below. On a Mac with the internal app installed in your Applications folder, set this shell function for the current terminal. Adjust the app location for a different installation.

```sh
asterlane_transfer() {
  local resources="$HOME/Applications/Asterlane.app/Contents/Resources"
  "$resources/python/bin/python3.12" -IB "$resources/asterlane_core/operations.py" "$@"
}
asterlane_transfer -- git --version
```

Place the real command after the two hyphens. Supported commands include git, curl, wget, rsync, rclone, scp, sftp, brew, npm, pnpm, yarn, pip, pip3, pipx, uv and cargo. Use trusted executables. The runner does not inspect arguments, control unrelated launches or change shell history behavior.

**Guarded admission** is optional. Put `--guard` before the two hyphens. A matching active advisory or unavailable evidence returns 75 without starting the child. Read the message and the receipt because a child can also exit with 75. Add `--wait` after `--guard` for a single eight-second foreground recheck. Restart requires fresh evidence on the same sockets, a lower sending rate and an unchanged terminal and executable. Loss of data or expiry alone never authorizes this delayed start. Control-C cancels the wait. Review blocked operations before trying again. No other work is stopped.

A review requires an unfamiliar public peer and at least 16 earlier positive sending observations for the same tool family. Asterlane examines up to 2,048 recent activity rows within seven days and uses at most 128 comparable rates per family. It looks for three or more consecutive intervals spanning at least 15 seconds, each sending at least 128 KiB/s and four times the historical 95th percentile, with over twice as much sent as received. Advice expires after 18 seconds unless renewed. Rates are observed byte deltas over time. A backup can trigger review. A familiar address, encrypted tunnel, short operation or cold baseline can escape review. This check does not authenticate a program or enforce a firewall rule.

### Build 130

Select **Inspect** in Overview or compact mode. On a wide desktop you can also select the clock from any view. Shift-click an overview chart to hold a time, then inspect the same instant across eight measurements. Choose the window and a metric to find a retained peak. The inspector compares consecutive sample means. Its charts are independently scaled. Historical PID evidence is limited to 90 recent observations in memory. Only a matching timestamp can label a process. A busy process can coincide with an unrelated delay.

The collector section lists wall time, previous encoded bytes, pipe write time and the last 60 cycle durations. These timings exclude rendering and asynchronous provider work. A transition between two and five second targets changes the mix. **Work queue** ranks currently eligible requests. Priorities, retries and pressure can change the next decision. No job is canceled because its name repeats. Time ranges in Continuity describe observed slope or charge rounding sensitivity. They do not predict a guaranteed deadline.

**History** reads both recent and retained older samples. Each metric has its own extrema, time and observed count. A missing interval remains a gap. Only presentation history uses incremental updates. A missed sequence requests a new full frame. For diagnosis launch with the environment variable ASTERLANE_FULL_HISTORY set to 1. The optional --verify-views launch flag checks a fresh frame on a separate nonpersistent dashboard without a command bridge. It emits only an aggregate status on standard output.

**Models** separates archive evidence from inference timing. See [local preflight](AGENT121.md). Additional storage scopes are optional. Each needs a matching existing public anchor and explicit selection with bind_volume.py --additional while the app is closed. Check the proposal before using --save. Only the primary publishes signed checkpoints.

### Process and connection activity

The process summary groups recent received bytes by application process. Live connections separates activity by network endpoint. Receiving and Sending each include two-way flows. Both shows their overlap, so adding these two counts double-counts two-way connections. A socket can carry many files or no files. A process can use many sockets. Neither number is a task count.

### Connection history

Open **Downloads** or **Network** and choose **Connection history**. Compact Traffic reaches the same local view. Search an address, port, process or PID. Select Git to see transport helpers, or Sent bytes for connections with observed outbound changes. Open a record for first and last observations. Byte direction is relative to this Mac. A sent byte count includes requests and protocol overhead. It cannot establish data loss or malicious intent.

This optional Mac feature is off on new installations. To enable it, quit the app when idle. In its existing private Application Support folder named Asterlane, create an owner-only regular file named record-connections with the text on followed by one newline. Relaunch and check capture status. Remove this marker to stop collecting, then relaunch when idle. The owner-only connections131.sqlite file keeps local transaction metadata for up to seven days or 100,000 records under normal collection. Older records can be pruned sooner. Retention is enforced by the running collector. The database remains on disk after disabling. It is sensitive and should stay out of support bundles.

Asterlane reuses macOS counters. It stores numeric addresses, ports, transport, process identity where available, limited tool labels, times, counters, gaps and receipt outcomes. It does not save packets or inspect file contents. Only a matched task receipt can supply a resource label. Address history is separate from the live port view. Neither a port nor a process name authenticates a peer. A baseline is the first counter, never a claim that these bytes arrived during the observed interval.

Short-lived transfers can disappear between samples. A browser, SSH tunnel, VPN, virtual machine or shared service can carry many transactions in a single connection. Local files, traffic between other devices and cache hits can leave no observable connection here. No receipt means completion is unconfirmed. An empty result cannot rule out activity. For a continuing issue, inspect the matching live process first. Stopping that process may interrupt other work. A past row has no authority to terminate a process or block a port.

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

Continuous NAS verification starts at 8 MiB/s. Auto mode probes up to 76% of the estimated path capacity (maximum 256 MiB/s), yielding to competing transfers, high utilization and resource pressure. The default interface can differ from the NAS route. Missing telemetry restores conservative pacing. Separate relocation checks retain 8 MiB/s. Reading and hashing now count toward each block’s pacing interval. The scanner defers on battery power, serious thermal pressure or critical memory pressure. A managed-work hold alone does not pause it.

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
