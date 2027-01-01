# Asterlane 1.0.0rc29 · build 154

**Your Mac slowed down. What changed?** Asterlane puts CPU, GPU, memory, disk, battery and network activity on one timeline. Follow a busy process without switching between Activity Monitor, Terminal and menu bar widgets. Check whether a slow transfer is receiving data, writing files or verifying what arrived.

[Get started](#get-started) · [Mac guide](../mac/README.md) · [Clients and permissions](../docs/delivery.md)

[![Asterlane for Mac showing resource history, network activity and power flow for a sample workload.](../docs/images/desktop.png)](../docs/images/desktop.png)

*Build 154 desktop and compact views rendered in WebKit with sample workloads and measurements to protect user privacy.*

**Where did the RAM go?** Open Memory to compare pressure, compressed pages, swap and process footprints. Inspect a specific moment before deciding whether to pause work. The desktop also tracks local batch jobs at verified checkpoints.

**What changed at the peak?** [Compare eight signals in the sample inspector](../mac/README.md#build-153). Follow the system map to the hardware involved and check transfer activity at the same time.

**Why are some connections missing byte counts?** [Check socket coverage](../mac/README.md#build-151). See when macOS reports a TCP closure without final totals or when a sample needs another reading.

**Is traffic leaving this Mac?** Open Connection history to compare network interface changes with a 30-second inspection of traffic inside this Mac. Direct records cover supported clients, including paired devices. Brief connections from other apps can still escape sampling.

**What changed while you were working?** [Follow one reading across the dashboard](../mac/README.md#build-150). Inspect a moment in resource history, then return to the same place after exploring related views.

**Is the Mac charging right now?** Compare [input, demand and battery flow](../mac/README.md#build-149). See which port is powering the Mac, spot a supply change and separate the latest reading from the five-minute trend.

**What is doing the work?** Open the [hardware map](../mac/README.md#build-147) and select a component. Follow a busy processor to its workloads or see which power source is carrying the load.

**Why is my battery draining while plugged in?** [Inspect power flow and workloads](../mac/README.md#build-146) in Overview. See how much of the load comes from the battery, check pack health and compare configured energy modes with live sleep holds. Trace peaks to busy processes.

**Why did the fans speed up?** [Compare temperature and fan history](../mac/README.md#build-142) in Overview. See which sensors are reporting, when they changed and whether the fans responded.

**What is slowing a file check?** Inspect the active limit and recent decisions in Downloads. Asterlane checks stored charge before slowing down for a brief dip at full charge. It also separates confirmed local file sharing from internet demand. [Verification pacing](../mac/README.md#build-141)

**Why is a network drive still on Wi-Fi?** Storage and Network show the observed SMB connection beside the wired option. Check recent activity, channel count and whether the session negotiated Multichannel before you plan a switch. [Read the connection evidence](../mac/README.md#build-139).

**Lost a network drive during a large verification?** On a trusted network, Asterlane can reconnect selected shares and continue eligible checks from a signed restart point. The desktop tracks the link carrying file traffic separately from the default internet route. [Set up recovery](../mac/README.md#build-137).

**Where did that quick transfer go?** Open Downloads and select a recent command to follow its history. Build 134 can record the peer reported by an opt-in curl download, even when the transfer finishes between readings. Compare interface activity with socket measurements and check when each reading was taken. Brief connections from other apps can still go unseen.

## Before you restart a job

In the example above, the CPU, GPU and disk peak together several times. Memory rises slowly. **Render** leads the current workload list at 85% of one core, while the whole CPU is at 26%. One busy thread can coexist with plenty of spare CPU capacity. Check the job’s progress before restarting it.

<details>
<summary><strong>See the compact Mac widget in dark mode</strong></summary>

Keep an eye on memory pressure, GPU load, CPU and battery flow without covering your work. Switch to **Work**, **Traffic** or **Power** for a closer look.

[![Compact Asterlane Overview with sample resource readings and battery status.](../docs/images/compact.png)](../docs/images/compact.png)

</details>

## Get started

This repository contains the source for **1.0.0rc29 · build 154**. The Mac desktop, Sensors helper, command-line tools and browser companion share this version. Mac installers are private.

| If you want to | Start here |
| --- | --- |
| Run the full interface shown above | [Build the desktop](../docs/release.md#build-the-mac-desktop) on Apple Silicon with macOS 14 or later. Start with the isolated self-test. |
| Monitor a computer in a browser | [Set up the Python companion](../README.md#browser-companion-and-command-line-tools). The dashboard is read-only. |
| Investigate a transfer | [Follow the desktop guide](../mac/README.md) or [inspect a managed copy](../docs/transfers.md). Network traffic alone cannot prove that a file is complete. |
| Upgrade an existing Mac | [Review permissions and migration](../docs/delivery.md#existing-installations) before opening a local build. Keep active work in the existing installation. |

[Full reference](../README.md) · [Security](../SECURITY.md) · [Contributing](../CONTRIBUTING.md) · [Third-party notices](../THIRD_PARTY.md)

Copyright (c) 2026 Kamil Khoury. Asterlane’s original source and documentation use the [MIT License](../LICENSE).
