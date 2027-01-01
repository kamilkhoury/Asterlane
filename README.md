# Asterlane 1.0.0rc29 · build 154

**Your Mac slowed down. What changed?** Asterlane puts CPU, GPU, memory, disk, battery and network activity on one timeline. Follow a busy process without switching between Activity Monitor, Terminal and menu bar widgets. Check whether a slow transfer is receiving data, writing files or verifying what arrived.

[First run](#first-run) · [Mac guide](mac/README.md) · [Clients and permissions](docs/delivery.md)

[![Asterlane for Mac showing resource history, network activity and power flow for a sample workload.](docs/images/desktop.png)](docs/images/desktop.png)

*Build 154 desktop and compact views rendered in WebKit with sample workloads and measurements to protect user privacy.*

**Where did the RAM go?** Open Memory to compare pressure, compressed pages, swap and process footprints. Inspect a specific moment before deciding whether to pause work. The desktop also tracks local batch jobs at verified checkpoints.

**What changed at the peak?** [Compare eight signals in the sample inspector](mac/README.md#build-153). Follow the system map to the hardware involved and check transfer activity at the same time.

**Why are some connections missing byte counts?** [Check socket coverage](mac/README.md#build-151). See when macOS reports a TCP closure without final totals or when a sample needs another reading.

**Is traffic leaving this Mac?** Open Connection history to compare network interface changes with a 30-second inspection of traffic inside this Mac. Direct records cover supported clients, including paired devices. Brief connections from other apps can still escape sampling.

**What changed while you were working?** [Follow one reading across the dashboard](mac/README.md#build-150). Inspect a moment in resource history, then return to the same place after exploring related views.

**Is the Mac charging right now?** Compare [input, demand and battery flow](mac/README.md#build-149). See which port is powering the Mac, spot a supply change and separate the latest reading from the five-minute trend.

**What is doing the work?** Open the [hardware map](mac/README.md#build-147) and select a component. Follow a busy processor to its workloads or see which power source is carrying the load.

**Why is my battery draining while plugged in?** [Inspect power flow and workloads](mac/README.md#build-146) in Overview. See how much of the load comes from the battery, check pack health and compare configured energy modes with live sleep holds. Trace peaks to busy processes.

**Why did the fans speed up?** [Compare temperature and fan history](mac/README.md#build-142) in Overview. See which sensors are reporting, when they changed and whether the fans responded.

**What is slowing a file check?** Inspect the active limit and recent decisions in Downloads. Asterlane checks stored charge before slowing down for a brief dip at full charge. It also separates confirmed local file sharing from internet demand. [Verification pacing](mac/README.md#build-141)

**Why is a network drive still on Wi-Fi?** Storage and Network show the observed SMB connection beside the wired option. Check recent activity, channel count and whether the session negotiated Multichannel before you plan a switch. [Read the connection evidence](mac/README.md#build-139).

**Lost a network drive during a large verification?** On a trusted network, Asterlane can reconnect selected shares and continue eligible checks from a signed restart point. The desktop tracks the link carrying file traffic separately from the default internet route. [Set up recovery](mac/README.md#build-137).

**Where did that quick transfer go?** Open Downloads and select a recent command to follow its history. Build 134 can record the peer reported by an opt-in curl download, even when the transfer finishes between readings. Compare interface activity with socket measurements and check when each reading was taken. Brief connections from other apps can still go unseen.

[View the compact Mac widget](docs/images/compact.png)

## First run

For the full interface, [build and test the Mac desktop](docs/release.md#build-the-mac-desktop) from a clean checkout. The project publishes source only. Review [installation and upgrade safety](docs/delivery.md) before a normal launch.

### Browser companion and command-line tools

Use Python 3.10 or later. Start in a separate working copy if you also plan to build the Mac desktop. Installing with pip and creating a virtual environment add files that the desktop’s clean source check will reject. On macOS or Linux, copy the companion sources into a temporary directory first. The following examples use that directory.

```sh
companion="$(mktemp -d)" || exit 1
cp -R asterlane pyproject.toml README.md LICENSE "$companion/" || exit 1
cd "$companion" || exit 1
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/asterlane
```

On Windows, run these commands in a separate working copy from PowerShell.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\asterlane.exe
```

Installation requires a package index or a local wheel directory. The default monitor reads aggregate counters and does not need internet access. It opens the local dashboard in your default browser. Press Ctrl+C in the terminal to stop it. For a manual launch link, use `--no-browser` in an interactive terminal. Keep this link private. Reloading a tab after the link is cleared requires the original link or a new session.

## Navigation and scope

Choose a view in the sidebar or use the view selector in narrow windows. Overview uses one timeline for host readings. The graph identifies measured coverage within the chosen period. Gaps are missing observations. Inspect a past sample without changing the live host value. Compact keeps the current selection when you return.

Start with aggregate readings. Check the host update time and compare a second sample before enabling individual providers. A working host feed says nothing about access to another source. Follow the setup message in its view to opt in. To revoke a provider, stop the monitor and omit its option on the next launch. Review any separately launched worker in its own terminal.

To use the full Mac interface, follow the [desktop guide](mac/README.md). No browser session link is passed to the native application.

## Follow a measurement

Choose a resource on Overview and select a time window. Hover over the plot or use the time slider with the arrow keys. Pausing the view leaves the sampler running. Compact mode opens a selected chart in the full view.

Use the view selector for System map, Processes and Priorities. These views use the visible sample of processes, which can omit a parent. Alerts tracks warning transitions. Hardware shows available devices, Continuity and Storage support capacity checks, and History compares readings. A missing value is distinct from zero. High throughput alone does not indicate a fault.

## Optional providers

Pass only the flags you need. The browser can see data collected by enabled providers. Example for a Mac with network printers

```sh
.venv/bin/asterlane --network --printers --graphics
```

| Option | Evidence and constraints |
| --- | --- |
| `--processes` | Local process names, IDs, parents, resident memory, CPU and scheduling information. No command arguments. |
| `--graphics` | macOS accelerator registry counters. Missing fields remain unknown. |
| `--network` | Interface names, addresses, reported rates and link state. |
| `--listeners` | Local interfaces and visible listening TCP or bound UDP endpoints, up to 512. Permissions may limit visibility. |
| `--printers` | Interfaces plus macOS Bonjour IPP and IPPS discovery. Queue matching uses advertised identifiers. |
| `--router-report FILE` | Local timestamped router inventory. No router credentials. |
| `--instruments FILE` | External sensor and radio reports. No device commands or radio transmission. |
| `--history DIRECTORY` | Up to seven days of aggregate records in a private POSIX directory. |
| `--downloads DIRECTORY` | Observe up to 512 entries in one directory. SHA-256 comparisons against a session baseline require safe descriptor support. |
| `--queue-report DIRECTORY` | Read status from an independently launched copy worker. |
| `--model-port PORT` | Check health and inventory of an explicitly chosen IPv4 loopback inference service. No stored credentials. |

## Managed work

On POSIX systems, start a private working directory outside the checkout and keep its path for later commands. Use a fresh destination for each example. Export the variable again in a new shell if needed.

```sh
umask 077
mkdir -p "$HOME/.local/state"
work="$(mktemp -d "$HOME/.local/state/asterlane.XXXXXXXX")"
mkdir "$work/destination"
printf 'Asterlane test file\n' >"$work/input.dat"
printf '%s\n' "$work"
```

The copy worker accepts regular files and an existing destination. Use a private status directory. The destination must support file locking and hard links. Reissue an interrupted job with the same arguments to verify a partial prefix and resume. Existing outputs are never overwritten. For an interrupted batch pass only unfinished files. Keep the original until you independently verify the result.

```sh
.venv/bin/python -m asterlane.copy_queue --state "$work/copy-state" --into "$work/destination" "$work/input.dat"
.venv/bin/asterlane --queue-report "$work/copy-state"
```

Launch only trusted, noninteractive tools under the optional terminal supervisor. Separate commands with `:::`. Job numbers belong to this supervisor and are independent of operating system PIDs.

```sh
.venv/bin/python -m asterlane.supervise --limit 2 --low -- python3 task.py ::: python3 other.py
```

Use `status`, `hold`, `admit`, `lower N`, `pause N`, `resume N`, `cancel N` for pending jobs, or `stop N`. The destructive `force N confirm` can lose unsaved work. Actions affect direct children only. Ctrl+C abandons pending commands, resumes supervisor-owned pauses and detaches running work. Closing the input stream can admit pending jobs. Abrupt termination may strand paused children.

For a single optional diagnostic suggestion, run `python -m asterlane.advice --port PORT cpu` from the virtual environment. This sends one fixed diagnostic prompt to a trusted local service. No tools are available to the model. The dashboard never makes generation requests.

## Platform coverage

The primary test target is Apple Silicon macOS with Python 3.12. See [test scope](docs/delivery.md) for the distinction between package targets and measured configurations. POSIX-only workers and Mac-specific sources are optional. The package does not install background services, change startup settings, migrate databases or require administrator rights.

[Architecture and formats](docs/architecture.md) · [Security](SECURITY.md) · [Development](CONTRIBUTING.md)

## Verify a download

For a direct, credential-free HTTPS URL, obtain the expected SHA-256 digest from a trusted source and select a new destination. In the activated environment, run

```sh
python -m asterlane.download "$URL" --output "$work/package.bin" --sha256 "$DIGEST" --state "$work/download-state"
```

The downloader requires a known body length. It refuses redirects, query strings, credentials and encoded content. Resume requires a strong ETag, an intact checkpoint and an exact range response. A hard crash can leave a partial file that needs manual review. The status directory is exclusive to one active worker. The same private staging and filesystem requirements as local copies apply.

## Review file changes

After both files exist, use a separate private directory on a POSIX filesystem. Start with known good files. Observe them again later with the same command.

```sh
python -m asterlane.integrity --state "$work/records" observe "$work/input.dat" "$work/package.bin"
python -m asterlane.integrity --state "$work/records" history
```

Each record identifies a file by escaped basename and a shortened digest of its absolute path. History includes the event number, Unix timestamp, action and observed digest or missing status. To acknowledge one or more reviewed changes, run `python -m asterlane.integrity --state "$work/records" accept N M` with the actual event numbers. To undo that decision, use `reopen` with the resulting acceptance numbers while those are still the latest records. A stale event rejects the batch. The original files are never changed. History persists locally until you remove the records directory. Select the same records directory with --ledger to share decisions with the dashboard.

### Device evidence and incident review

On macOS, enable `--network --printers` to show advertised printers. Use `--printer-links PATH` for a private file owned by the current user with mode 0600. Its JSON object contains a `wireless` array of confirmed printer UUIDs, each expressed as 32 lowercase hexadecimal digits without separators. Keep this file outside the repository. Remove the entry if the device changes transport. A match needs a local queue and an unambiguous service. Operator confirmation adds the printer to Wireless devices. It never increases router totals or assigns a radio band.

Enable `--volume LABEL=MOUNT` for each of up to eight absolute mount points. Only the supplied label reaches the interface. A separate worker checks each mount every 15 seconds and expires readings after 30 seconds. Use `--disk-devices` for device counters in System. These counters cannot establish the physical rate of a remote filesystem.

On supported Macs, `--graphics` adds the current maximum load across reporting GPUs to Overview. Samples can switch between devices. Hardware lists the individual readings. CPU or GPU activity at or above 95% for 30 seconds raises a review advisory. It does not diagnose overheating. Acknowledge marks a continuous incident as read in this tab. Reopen restores attention. Neither action changes the workload or clears the source condition. The dashboard keeps new episodes separate. Reduced motion disables pulses.

### Mac desktop

A matching Mac bundle can run its hidden check through `python -m asterlane.desktop "$APP" --self-test`. The launcher validates its identity and signature. It does not forward browser provider flags.

### Automatic admission and recovery

Add `--adaptive` before the command list in `python -m asterlane.supervise` to check host reserves every two seconds. The supervisor delays starts below the memory or working disk reserve, at 15% or lower unplugged charge, or after eight seconds at 95% CPU load. It allows one start per sample after 60 seconds of recovery. Memory and disk reserves are 8 GiB and 25 GB respectively, each capped at 35% of the corresponding total.

Use `--cooperative` to include admission checks and let participating Python workers call `asterlane.supervise.checkpoint()` between complete units of work. Release locks first. Memory, disk or battery pressure can make these workers wait. CPU load limits new starts only. Use `drain` and `release` to request and release a manual wait. Check `status` for acknowledgment. Workers continue if the supervisor disconnects. This does not manage unrelated applications.

The transfer workers retry transient failures. Queue shows delays and recent phase changes. Add `--remember` to a public HTTPS download with a private state directory to retain the URL and output until verification. Never use a private or signed link. After worker loss run `python -m asterlane.download --recover --state "$work/download-state"`. A ticket permits three claims within seven days. A changed destination or invalid checkpoint requires review. Nothing launches at login.

### Paired controllers

For an existing compatible controller, transfer its trusted pairing JSON privately, set the file mode to 0600 and keep it outside the project. Use `asterlane --node "$PROFILE"` for read-only sensor updates. Use `python -m asterlane.node "$PROFILE"` for one reading. The profile identifies a private IPv4 endpoint, a node ID, a pinned certificate and a bearer credential. Replace the profile when credentials rotate. Never submit it with a bug report.

Only a controller specifically paired for a dedicated binary indicator can accept `python -m asterlane.node "$PROFILE" --indicator 1` or `--indicator 0`. Check the displayed identity before confirming. The client checks current state, sends one conditional request and reads back the result independently. A lost reply leaves the outcome uncertain. Read the state again before deciding what to do. Do not use safety-related outputs.

### Optional operating tools

- [Shared scheduling](docs/cluster.md) coordinates explicitly authorized local recipes through a trusted shared filesystem.
- [Application controls](docs/control.md) cover inspection, pause, resume, termination and verified Mac application restart from an interactive terminal.
- [Device feeds](docs/devices.md) connect a dedicated serial stream or a local MQTT publisher.
- [Admission guard](docs/guard.md) connects enrolled jobs to current alerts and records when a supervisor actually delays a start. Optional local suggestions remain advisory.

## Evidence and operator controls

- Use [workload controls](docs/control.md) for identity-bound process actions and [transfer recovery](docs/transfers.md) for batch plans and persistent integrity decisions. With --downloads DIRECTORY --ledger PRIVATE_DIRECTORY, a record number links an observation to a local decision. Keep both directories separate.
- See [collector evidence](docs/fabric.md) for physical paths, hardware and radio observations. Use --encounters with --router-report to retain bounded session history.
- Alerts offers a visual preview isolated from live incidents. The desktop menu provides a separate notification test after consent. With --history, Alerts shows the latest 100 incident records from up to seven days and 2,048 retained entries. Prior sessions without closure are unconfirmed. Hourly readings include the busiest observed GPU. Earlier records lack that field.
- Use --capacity read=2500000000 only if 2.5 GB/s is an appropriate sustained reference for the entire read counter. Repeat for write, rx and tx in bytes per second. A 30-second excursion at 95% of a reference prompts inspection only. A single interface speed cannot calibrate traffic aggregated across multiple interfaces.
- For a trusted local service, use --model-port PORT and optionally --model-metrics. Requests go to loopback. If required, --model-key FILE accepts one owner-only local token on POSIX systems. Use a separate least-privilege credential and verify the process that owns the port before use. Loopback does not authenticate the server. The advice command also accepts --model-key. No automatic inference starts. Counter totals cover the server, including other clients. Interval rates include idle time. Missing, ambiguous and reset counters cannot establish a rate.

## License

Copyright (c) 2026 Kamil Khoury. The original Asterlane code and documentation use the [MIT License](LICENSE). Keep the copyright and permission notices with copies or substantial portions. Separately installed dependencies retain their own terms.
