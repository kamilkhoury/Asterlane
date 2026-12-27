# Asterlane

**What changed when your computer slowed down?** Asterlane is a local system monitor for people who run demanding jobs. Compare CPU, memory, disk and network activity on one timeline before you interrupt a task.

[Get started](#get-started) · [Guide (PDF)](../docs/Asterlane-Field-Guide.pdf) · [Clients](../docs/delivery.md)

[![Asterlane Overview with Network selected. Two bursts of incoming traffic line up with an increase in disk writes.](../docs/images/traffic.png)](../docs/images/traffic.png)

*All screenshots show the Asterlane interface with fictional data.*

## Should you wait, investigate or start the next job?

Imagine a large file copy has slowed to a crawl. In the example above, the computer is still receiving **28 MB/s** and sending **1.5 MB/s**. Disk writes rise with incoming traffic. That’s a reason to check the copy before restarting it. Other apps and local transfers count toward those totals too.

| Your question | Where to look | What to check |
|---|---|---|
| Is the copy finished? | **Queue** and **Downloads** | Check the managed worker’s phase and the file’s last verification result. A file can stop growing while verification continues. |
| Which job is busy now? | **Processes** and **System map** | With process details enabled, rank jobs by CPU or memory and follow the busiest job to its parent. A current process list can’t prove what caused an earlier spike. |
| Will the next job fit? | **Continuity** and **Storage** | Enter the job size and the amount you want to keep free. See the estimated balance before allocating memory or copying files. |

<details>
<summary>See how to spot a file that changed after verification</summary>

Both files are idle. **Downloads** flags a change in the text file while the CSV still matches its baseline. Compare the changed file with a trusted checksum before using it. The alert alone can’t tell you who edited it.

[![Downloads showing a digest mismatch for review-notes.txt and a matching baseline for observations.csv.](../docs/images/changed.png)](../docs/images/changed.png)

</details>

<details>
<summary>See why a 32 GiB job would exceed the memory budget</summary>

The computer has 25.60 GiB available. Set aside 8 GiB and the job has 17.60 GiB to work with. **Continuity** shows a 14.40 GiB shortfall. Reducing the request to 16 GiB would leave 1.60 GiB beyond the reserve.

[![Continuity showing a 32 GiB request, an 8 GiB reserve and a 14.40 GiB shortfall.](../docs/images/continuity.png)](../docs/images/continuity.png)

</details>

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
