# Asterlane

**Your Mac slowed down. What changed?** Asterlane brings the clues you’d usually piece together from Activity Monitor, Terminal and menu bar widgets into one timeline. See when activity spiked, which jobs are busy now and whether a transfer is still moving.

[Get started](#get-started) · [Browser guide (PDF)](../docs/Asterlane-Field-Guide.pdf) · [Clients and permissions](../docs/delivery.md)

[![Asterlane for Mac showing 15 minutes of CPU, GPU, memory, disk, battery and network activity beside four running jobs.](../docs/images/mac-129-overview.png)](../docs/images/mac-129-overview.png)

*Unified Mac preview · 1.0.0rc4 · build 129. Both screenshots were captured in the app with sample workloads and readings. The [source available here](#get-started) is 1.0.0rc2, build 127. Its interface differs from this preview.*

## Before you restart a job

In the example above, the CPU, GPU and disk peak together several times. Memory rises slowly. **Render** leads the current workload list at 85% of one core, while the whole CPU is at 26%. Those numbers answer different questions. Inspect the job before assuming it caused an earlier spike.

<details>
<summary><strong>See the compact Mac widget in dark mode</strong></summary>

Keep an eye on memory pressure, GPU load, CPU and battery flow without covering your work. Switch to **Work**, **Traffic** or **Power** for a closer look.

[![Compact Asterlane widget showing normal memory pressure, 7% GPU use and a battery gaining 12 watts.](../docs/images/mac-129-compact.png)](../docs/images/mac-129-compact.png)

</details>

## What you can check in the public preview

| Your question | Where to look | What to check |
|---|---|---|
| Is the copy finished? | **Queue** and **Downloads** | Check the managed worker’s phase and the file’s last verification result. A file can stop growing while verification continues. |
| Which job is busy now? | **Processes** and **System map** | With process details enabled, rank jobs by CPU or memory and follow the busiest job to its parent. A current process list can’t prove what caused an earlier spike. |
| Will the next job fit? | **Continuity** and **Storage** | Enter the job size and the amount you want to keep free. See the estimated balance before allocating memory or copying files. |

## Get started

**1.0.0rc2 · Source preview.** This repository contains source and documentation only. Build Mac clients locally. No signed installer is offered here. Start with the browser dashboard. You need Python 3.10 or later and a trusted copy of the source. From the project root on macOS or Linux, run these commands in a new environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/asterlane
```

Installation needs a package index or local dependencies. The basic monitor works offline. See the [Windows commands](../README.md#first-run) or [Mac desktop instructions](../native/README.md) for other ways to run it.

1. Wait for **Host** to show **Live** and the time to advance.
2. Select **Network** and **1m**. Hover over a peak or focus the time slider and use the arrow keys. The solid line shows received traffic and the dashed line shows sent traffic.
3. Choose **Pause view** to hold the display while collection continues. Use **Resume view** to catch up, or press **Ctrl+C** in the collector terminal to end the session.

## How it works

A collector samples this computer about every two seconds and serves a read-only dashboard on a private local address. A gap means a sample is missing. A dash means the value is unavailable. **Compact** keeps the latest readings visible in a smaller window.

The default session uses aggregate measurements from this computer. The GPU row requires the optional Mac graphics source. Opt in to [process names, interface addresses or a specific download folder](../README.md#optional-providers) when you need them. Queue reads a separate copy worker’s report. The dashboard can’t stop your jobs.

**Keep the launch link private.** Anyone who has it and can reach the local service may be able to read the selected measurements. Leave the link out of screenshots and support reports.

[Full reference](../README.md) · [Security](../SECURITY.md) · [Contributing](../CONTRIBUTING.md)

## License

Copyright (c) 2026 Kamil Khoury. The original Asterlane code and documentation use the [MIT License](../LICENSE). Keep the copyright and permission notices with copies or substantial portions. Separately installed dependencies retain their own terms.
