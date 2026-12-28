# Local incident reader

These steps require a running Mac desktop. The isolated self-test does not publish events. Review [first launch and permissions](README.md#before-you-start) before using a separate test account or Mac. Do not open a second worker against existing state.

Run the commands from the `mac/` source directory or the matching app’s `Contents/Resources` directory under the same account as the app. The reader runs only until you exit. It installs no service.

1. In **Alerts → Local assistance → Agent events**, choose **Read only** if you want to share incident changes and metrics with programs running under your Mac account. Leave **Off** selected to keep sharing disabled.
2. Run `python3 -IB agent121.py snapshot` to check the current mode, sequence, active conditions and numeric metrics.
3. Run `python3 -IB agent121.py watch` to print one JSON object per line. Stop with Control-C. To follow only new transitions, use the sequence from the snapshot as shown below.

    python3 -IB agent121.py watch --since 42

Replace 42 with your last consumed sequence. The reader emits each subsequent retained sequence once while running. It uses directory notifications on macOS and falls back to polling. It stores no cursor. The app publishes up to 128 recent transitions since enabling access. A gap record gives the first and last missing sequence numbers. Read a new snapshot to reconcile current conditions. A gap may include time when sharing was off. Missing observations do not establish recovery. A stale or disabled stream produces no current readings. The reader waits for publication to resume.

## Connection changes

With private history enabled and fresh local assistance in Read only or Guard mode, run `python3 -IB agent121.py changes` for a page of up to 64 notices. Use the returned `since` and `epoch` values with `--since` and `--epoch` for the next page. Continue while `more` is true. If `gap` is true, inspect the local history before drawing conclusions. Keep this cursor separate from the incident sequence used by `watch`.

The response can include operation starts, connection attempts, opens, failures, closes and receipts. An opaque flow ID can join related events. File names, network addresses and process IDs stay out of this response. Timing and activity patterns can still be sensitive. This command cannot change a workload.

The optional coverage object reports the latest interval independently of the event cursor. State is waiting, partial, observing or unavailable. A fresh sampled signal includes the observation time and nullable unmatchedRx and unmatchedTx flags. True means link activity lacked a corresponding measured socket change in that direction. It is a diagnostic hint only. Never use it for containment or to identify an application. A false value cannot certify full capture.

### Restart and restore

Save the snapshot’s `epoch` with its sequence. Resume with `watch --since 42 --epoch STREAM_ID`, replacing both values. The same options apply to `advise`. The epoch changes on producer startup and when sharing is disabled or reenabled. Older publications have no epoch. With a sequence alone, only a rollback below that sequence is detectable after disconnecting.

A `resync` control record carries a reason (`epoch` or `rollback`) and the fresh redacted `snapshot`. Replace the saved cursor and current conditions from that snapshot. Historical advice is skipped. A brief publication mismatch waits for a consistent pair. The reader then resumes after the new head. A resync cannot reconstruct missing transitions or confirm actions.

Each event contains only an opaque incident ID, an approved category, severity, state, time and sequence. Severity can be red, amber or violet. The states are open, changed, recovering, closed, unknown, ack and held. An acknowledgement records review. Only closed means the monitored condition cleared. Keep saved output private because time, category and resource use can reveal activity.

## Permissions

| Operation | Access needed | What leaves the Mac |
| --- | --- | --- |
| Off | No publication. The local app maintains its own history. | Nothing through this reader |
| Snapshot or watch | Read mode or guard mode, same-user access to the two redacted files in the Asterlane application support folder | Nothing |
| Advise | Read access plus a separately configured local llama.cpp endpoint | The reader contacts loopback only. Check your own model server's logging and network configuration. |
| Hold | Guard mode and permission to create one private request file | Nothing |
| GitHub | No GitHub app, token, repository grant, workflow, webhook or cloud service is required to run these tools | No events, snapshots, prompts or results go to GitHub |

Keep local event files, credentials, model settings and request files outside the repository.

These tools do not require administrator privileges, Accessibility, Screen Recording, Full Disk Access, browser history or permission to operate other apps. Access follows the Mac account. Other programs running as that account may also be able to read published files.

## Optional advice and holds

Run `python3 -IB agent121.py advise --since 42` for suggestions on current red openings and changes. Configure a trusted local server separately with `python3 -IB inference121.py --enable PORT MODEL`. Use `python3 -IB inference121.py --disable` to remove that opt-in. The helper receives only the category, severity and current open state in its model prompt. The reader checks the active incident and transition time before and after advice. It skips events older than 45 seconds. Treat results as untrusted suggestions. They cannot run a command or request a hold.

To request a hold, select **Guard** under **Alerts → Local assistance → Agent events** and run `python3 -IB agent121.py hold INCIDENTID` with the active ID from a snapshot. Only open red CPU, memory, thermal, disk and battery events qualify. The reader writes a private request and will not replace one already pending. A requested result means only that the request was written. The app independently checks the ID, freshness, mode and eligibility. Look for the matching held transition to confirm acceptance. The hold lasts up to 60 seconds and can be used once per eligible incident.

Choose **Off** under **Alerts → Local assistance → Agent events** to stop publication. Stop any running reader with Control-C. Disable separately configured model advice if it is no longer wanted. Previously saved output remains wherever you chose to save it.

## Build 68 · Local assistance

Asterlane → Start Asterlane at Login uses macOS login registration. Direct assistance and automatic holds are independent switches. To disable local analysis, switch off advice. Switch to observation to release automatic holds. Disable login separately. Stopping advice leaves shared llama.cpp work alone. The optional authenticated Qwen login preset runs on loopback port 11439 with 4096 context, two CPU threads, one slot and a five-minute idle sleep. A registered app can start the configured server on eligible demand. The preset reads a single matching offline llama-server definition from your LaunchAgents and identifies the model by its unique qwen4-local:latest alias. A listener check does not prove inference. Use Test inference for a live, capacity-gated request. No weights or credentials ship with this app.

Only a category, severity and state go to the model. Model answers never execute. External event sharing remains independently opt-in. A fresh critical CPU, thermal, memory, local disk or battery incident may defer new coordinated background jobs for 60 seconds once. This buys time and does not guarantee recovery. Independent jobs continue. Recheck the resource and the incident history.

Usage begins with this version and includes manual tests. SQLite stores lifetime counters and the last 12 numeric outcomes. Each mean uses reported samples only. Token rate measures decoding. Latency includes loading. Model session history from other clients, missing counters and unreported failed generations cannot be reconstructed.

Open Test alerts from the bell or Alerts. A preview changes only the visual treatment and expires automatically. Stop or press Escape to exit. Reduced motion uses steady highlights. Check the native alert separately if desired. CPU reaching 100% highlights the resource immediately. The configured saturation limit triggers an incident after 10 seconds and escalates after 30.

## Admission receipts

The Mac monitor reads pending policy changes and fresh guard requests before publishing dispatch and admission state. Both channels must report the same sample time and a background hold before it records a held transition. The transition confirms the policy was published. It cannot prove any specific job was waiting. If either channel is unconfirmed, check dispatch health and obtain a new snapshot before requesting another hold. No hold interrupts a job already running.

Automatic deferrals and Guard requests have separate timers. Observe switches off automatic deferrals only. Choosing Read only or Off in the reader controls releases a delegated hold. The Local assistance and Alerts views show both sources when they overlap. Other resource protections can still defer new jobs.

## Inspect one incident

Use `python3 -IB agent121.py evidence ID` with an active incident ID from a fresh snapshot. This read-only command works in Read only and Guard modes. It returns the current incident, its last retained transition, the snapshot age in seconds, relevant host metrics as value and unit pairs, and a list of missing readings. A metric describes the host when the snapshot was made. It does not identify the cause, the age of the original sensor input or the offending process. Inference wait measures observed client silence. It is separate from server queue time and time to first token.

A retained hold marks policy publication. The separate `jobDeferred` field stays null without direct evidence of a waiting job. If the incident has closed, sharing is off, the snapshot is over 45 seconds old or the two records disagree, refresh the snapshot. No request for a hold or advice is sent by this command.

The watcher skips unrelated folder activity when both private file identities and the consumed cursor are unchanged. Each wake checks freshness. It reconciles the pair at least every five seconds while awake and waiting for events. No response or action is cached.

## Inspect a selected archive

A preflight reads local file metadata without starting an inference engine. Supply a GGUF file or a directory with `params.json` or `config.json` and standard Safetensors names. Select the actual archive path, avoiding shortcuts and symlinks. The command prints a summary by default and needs no incident sharing.

```sh
python3 -IB agent121.py preflight "$ARCHIVE"
python3 -IB agent121.py preflight "$ARCHIVE" --receipt "$RECEIPT" --components "$REPORT" --share
```

Set the variables to the desired local paths first. The two report options are optional. A supported receipt identifies one repository, its 40-character revision, shard count and file hashes under `sha256`. Metadata matching checks configuration and index hashes where present, shard names and digest format. It never rereads the entire archive. A component report requires the receipt. Its `models` entries must identify the matching repository and revision, include tokenizer cases and report BF16 query or output projection row samples under `components.projections`. The checker recomputes the reported attention-row sample digests from the indexed shards. A match only covers those samples. Neither file authenticates a publisher.

Use `--share` only to show the last inspection under Inference. This replaces one owner-only `model-inspection.json` in the app support folder. It includes the inspection time, format, architecture hint, shard count, bytes, evidence flags and short revision if supplied. The summary omits filenames and paths. The desktop checks this local file every 15 seconds. Other programs under the same account can read it. Remove that file to clear the shared summary.

Full-residency estimates compare serialized weight bytes against current RAM beyond the reserve. Cache and working buffers require separate runtime measurements. The archive might differ from the local assistance endpoint. The displayed listener, last valid reply, client elapsed time and optional server timings refer to that assistance endpoint only. Timings are held in memory for the last successful response this session. Queue, prefill, first token and decode fields appear only when reported in milliseconds. Never sum potentially overlapping timings. A response cannot certify a particular archive without matching model identity.
