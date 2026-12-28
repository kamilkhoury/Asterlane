# Workload observations

Overview and Priorities share the current account's process evidence. Session ancestry comes from verified local SSH session processes and process start identities. A socket address is available separately when local socket observation has permission and the evidence is fresh. An address does not identify a person. A connection to a local forward establishes a service dependency. It cannot identify which job inside a VM consumed CPU. Unlinked VM services stay separate.

The dashboard shows up to 32 processes, with declared runs first and other rows ranked by interval CPU. The total includes all measured descendants, even rows outside the visible limit. One core means one second of CPU time per second of elapsed time. Missing counters and detached workers make this a partial view. Host footprint and guest cgroup memory overlap. Never add them.

## Optional guest measurements for future launches

Use an existing trusted launcher and transport only. Asterlane opens no network service. It does not connect to a guest or Docker socket. Do not change a running test to enable this feature. Each new run needs its own persistent host launcher process and a dedicated Linux cgroup v2 leaf. Register the launcher that will remain alive for the run. A wrapper that exits immediately loses the association.

The following commands describe the interface. Use the actual installed Resources location. Run the host commands from that directory with the bundled interpreter. In an existing launcher, spawn the command directly as its child and read the one line returned. Avoid an intermediate shell that exits. The integer is the Apple VM service PID verified in the dashboard.

```sh
./python/bin/python3.12 -B -m asterlane_core.guest_run begin VM_PID
```

Pass the returned opaque 32-character run ID to the dedicated guest runner. Use only the single file asterlane_core/guest_run.py in the Linux environment with Python 3.9 or later. The guest runner invokes this command for one reading. It needs read access to the chosen leaf and the kernel boot ID.

```sh
python3 guest_run.py measure RUN_ID /sys/fs/cgroup/dedicated.scope
```

Each call samples CPU time over two seconds and reports memory in bytes and the local memory limit if finite. Shared services and whole-machine cgroups cannot represent per-test resource use. A leaf can still contain unrelated jobs. The runner must enforce isolation. If it cannot, leave the feed off. A local unlimited setting does not rule out ancestor limits.

Return the unmodified one-line JSON over the existing trusted channel. Pipe that line into the following host command once per sample. Synchronize clocks. The host rejects stale, future and replayed timestamps, changed scope identifiers and invalid counters. A four-second reporting interval is usually sufficient. Every observation expires after 12 seconds.

```sh
./python/bin/python3.12 -B -m asterlane_core.guest_run receive RUN_ID
```

Always run cleanup at exit, including on failure. If the launcher crashed, use the same cleanup with its saved run ID. Only the observation is removed. Modes are 0700 for the private RunObservations folder and 0600 for its files under the app's local support directory. The 16-slot limit includes abandoned declarations until cleanup. No cleanup operation controls a guest or a job.

```sh
./python/bin/python3.12 -B -m asterlane_core.guest_run finish RUN_ID
```

A declared run proves an operator-supplied association with live process identities. The run ID is a correlation key, not authentication. Whoever controls the local account or transport can misreport observations. Guest readings do not authorize scheduling changes. A shared or ambiguous current binding is suppressed. Host observations remain usable when the guest feed is unavailable.
