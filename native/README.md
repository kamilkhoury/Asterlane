# Asterlane for macOS

Candidate 1.0.0rc2 uses native build 127. The [build input record](../docs/release.md) gives the exact dependencies and distribution restrictions.

Choose the standalone app for a local overview without a terminal. Choose the Python launcher for optional providers such as printers or process details. Both clients have the same dashboard and controls. Both require macOS 13 or later. Building requires the Xcode command line tools.

## Standalone app · Apple Silicon

Open a trusted, locally built Asterlane.app in Finder. The app starts its own private loopback session using the bundled runtime. It reads aggregate host measurements. Optional providers remain off. No account, startup registration, package download or administrator privileges are needed to run it.

To build this variant, start in the extracted source directory. Supply the matching local CPython 3.12 runtime archive and psutil 7.2.2 Apple Silicon wheel. The build verifies both SHA-256 digests against the pins in build.sh. It stops if either file is missing or differs. A source checkout includes neither archive.

```sh
scratch="$(mktemp -d)"
output="$(cd "$scratch" && pwd -P)/desktop"
ASTERLANE_RUNTIME="/path/to/python.tar.gz" \
ASTERLANE_PSUTIL_WHEEL="/path/to/psutil-7.2.2-cp36-abi3-macosx_11_0_arm64.whl" \
bash native/build.sh "$output"
codesign --verify --deep --strict "$output/Asterlane.app"
"$output/Asterlane.app/Contents/MacOS/Asterlane" --self-test </dev/null
```

The hidden test starts its own monitor, checks live values, verifies display geometry, toggles pinning and returns from compact view. It makes no persistent changes to display preferences. Quit the app before moving it from the temporary output directory to a permanent location.

## Python launcher · optional providers

Install the matching package as described in the main README. From the extracted source directory, use a new output directory outside the source tree. Leave both build variables unset to create a lightweight client for the current processor architecture.

```sh
scratch="$(mktemp -d)"
output="$(cd "$scratch" && pwd -P)/desktop"
bash native/build.sh "$output"
.venv/bin/python -m asterlane.desktop "$output/Asterlane.app" --self-test
.venv/bin/python -m asterlane.desktop "$output/Asterlane.app"
```

The lightweight client requires this launcher on every run. The launcher also works with the standalone bundle. Ordinary collector options follow the app path. Review the privacy implications in SECURITY.md before enabling them. The launcher sends a session address through a private pipe. Keep the terminal running while you use the dashboard.

## Controls and privacy

Command-1 shows the window. Command-2 switches compact mode. Command-P pins or unpins the current display. Pinning saves separate window positions for compact and full views. Unpin before moving to another display. Closing the window keeps the monitor in the menu bar. Quit Asterlane with Command-Q to end the session.

Warning Notifications requests permission only when selected. Enable it separately for each session. Banners omit measurement values and report new warning episodes visible in the live dashboard. Pausing the view, display sleep or browser throttling can delay or prevent delivery. Use Alerts to review earlier episodes. The menu bar shows CPU load and a warning indicator. Unavailable and stale readings have no implied utilization value.

These are locally signed development builds. Signature verification checks integrity and does not attest to publisher identity. External distribution requires a release identity, platform review and distribution checks. Leave macOS security protections enabled. To remove the app, quit and discard its build directory. Optional provider data and separately installed Python environments remain in their original locations.
