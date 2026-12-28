# Asterlane 1.0.0rc8 · build 133

**Your Mac slowed down. What changed?** Asterlane puts CPU, GPU, memory, disk, battery and network activity on one timeline. Follow a busy process without switching between Activity Monitor, Terminal and menu bar widgets. Check whether a slow transfer is receiving data, writing files or verifying what arrived.

[Get started](#get-started) · [Mac guide](../mac/README.md) · [Clients and permissions](../docs/delivery.md)

[![Asterlane for Mac showing 15 minutes of CPU, GPU, memory, disk, battery and network activity beside four running jobs.](../docs/images/desktop.png)](../docs/images/desktop.png)

*Build 133, shown with sample workloads and measurements to protect user privacy.*

**Did a quick download finish or disappear?** Open Downloads to see recent commands run through Asterlane. Select one to inspect its timeline. A successful command and a verified archive have separate indicators. The connection inspector distinguishes direct events from periodic samples, which can miss brief connections in other apps.

## Before you restart a job

In the example above, the CPU, GPU and disk peak together several times. Memory rises slowly. **Render** leads the current workload list at 85% of one core, while the whole CPU is at 26%. One busy thread can coexist with plenty of spare CPU capacity. Check the job’s progress before restarting it.

<details>
<summary><strong>See the compact Mac widget in dark mode</strong></summary>

Keep an eye on memory pressure, GPU load, CPU and battery flow without covering your work. Switch to **Work**, **Traffic** or **Power** for a closer look.

[![Compact Asterlane widget showing normal memory pressure, 7% GPU use and a battery gaining 12 watts.](../docs/images/compact.png)](../docs/images/compact.png)

</details>

## Get started

This repository contains the source for **1.0.0rc8 · build 133**. The Mac desktop, Sensors helper, command-line tools and browser companion share this version. Mac installers are private.

| If you want to | Start here |
| --- | --- |
| Run the full interface shown above | [Build the desktop](../docs/release.md#build-the-mac-desktop) on Apple Silicon with macOS 14 or later. Start with the isolated self-test. |
| Monitor a computer in a browser | [Set up the Python companion](../README.md#browser-companion-and-command-line-tools). The dashboard is read-only. |
| Investigate a transfer | [Follow the desktop guide](../mac/README.md) or [inspect a managed copy](../docs/transfers.md). Network traffic alone cannot prove that a file is complete. |
| Upgrade an existing Mac | [Review permissions and migration](../docs/delivery.md#existing-installations) before opening a local build. Keep active work in the existing installation. |

[Full reference](../README.md) · [Security](../SECURITY.md) · [Contributing](../CONTRIBUTING.md) · [Third-party notices](../THIRD_PARTY.md)

Copyright (c) 2026 Kamil Khoury. Asterlane’s original source and documentation use the [MIT License](../LICENSE).
