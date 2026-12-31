# Asterlane 1.0.0rc20 · build 145

This public source candidate contains the Mac desktop, Sensors helper, Python tools, browser companion and their documentation. The original code and documentation use the [MIT License](../LICENSE). [Review permissions and migration](delivery.md) before you launch the desktop. Prebuilt Mac apps and installers remain private.

## Check the source

Start with an unmodified clone or GitHub source ZIP. On a Mac, run the following command in the project root before building. The inventory covers the contents of the source tree except the inventory itself and Git metadata. Compare the inventory with the one at the reviewed commit. An inventory alone cannot prove who created a copy.

```sh
shasum -a 256 -c inventory.sha256
```

With Python 3.12 installed, use `python3.12 -IB scripts/check_release.py` to also check for unexpected files, inconsistent build numbers and stale generated views. Keep virtual environments and build products outside this directory.

## Build the Mac desktop

Use an Apple Silicon Mac with macOS 14 or later and Xcode command line tools. Extract the source into a new directory. Keep build outputs outside it. Verify the source against the supplied SHA-256 record first. Use the pinned [stripped CPython runtime](https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-aarch64-apple-darwin-install_only_stripped.tar.gz). The regular install_only archive has a different digest. Do not change the pin.

From the extracted root, select an absolute runtime path and a new build directory. The following example uses the original archive filename in Downloads. The check built into this script uses the bundled Python. If you checked out the sources with Git, keep the tracked files unchanged.

```sh
export ASTERLANE_RUNTIME="$HOME/Downloads/cpython-3.12.16+20261215-aarch64-apple-darwin-install_only_stripped.tar.gz"
work="$(mktemp -d)"
bash mac/build.sh "$work/desktop"
app="$work/desktop/Asterlane.app"
"$app/Contents/MacOS/Asterlane" --self-test
"$app/Contents/Resources/python/bin/python3.12" -IBS scripts/check_telemetry.py
```

The build checks the source inventory, renders the interface contract, compiles a single desktop target and its Sensors helper, and verifies the signed result against the same inventory. The self-test uses a hidden nonpersistent view. The separate telemetry check reads aggregate counters. Neither starts operational monitoring. These tests do not qualify a replacement app. A normal launch can access existing live user state.

## Reproduce the wheel

Use a clean checkout, Apple Silicon and Python 3.12. Fetch the three pinned wheels on a connected acquisition machine or provide them on offline media. No package upload or external credential is needed. This builds outside the source tree and installs the exact result into an isolated environment.

```sh
work="$(mktemp -d)"
python3.12 -IB -m pip download --only-binary=:all: --require-hashes \
  -r scripts/arm64-build.txt -d "$work/wheels"
bash scripts/test_candidate.sh "$work/wheels" "$work/check"
```

The manual CI workflow runs the same qualification on a Mac runner. Running it requires a configured runner and separate owner authorization. Local checks do not contact a repository. Validate an extracted source archive against the independently reviewed inventory before building, then compare the results.

```sh
python3.12 -IB scripts/check_release.py --wheel "$work/check/dist/asterlane-1.0.0rc20-py3-none-any.whl"
```

Treat the reviewed source commit and the digest of the release record as independent trust inputs. Compare every tracked file against the inventory, including the inventory itself against that commit. Never regenerate the list automatically to silence an unexpected file. Use a new candidate identifier and native build number when changing application code or behavior. Keep private reports, runtime state, archives and credentials outside the checkout.

## Dependency inventory

| Component | Function | Source and notices |
|---|---|---|
| psutil 7.2.2 | Runtime dependency on all platforms. Required for the browser companion only. | [Wheel index](https://pypi.org/project/psutil/7.2.2/#files) and [BSD-3-Clause notice](https://github.com/giampaolo/psutil/blob/release-7.2.2/LICENSE) |
| CPython 3.12.16, Apple Silicon | Bundled only with the standalone Mac build | [Runtime releases](https://github.com/astral-sh/python-build-standalone/releases) and [Python notices](https://docs.python.org/3.12/license.html) |
| setuptools 81.0.0 and wheel 0.45.1 | Wheel construction only | [setuptools](https://pypi.org/project/setuptools/81.0.0/) and [wheel](https://pypi.org/project/wheel/0.45.1/). Their development wheels are excluded from the candidate. |
| Swift, AppKit, WebKit, Foundation and UserNotifications | Mac build tools and system frameworks | Supplied with the system developer tools and macOS |

The [wheel lock](../scripts/arm64-build.txt) pins the companion dependencies. The Mac runtime SHA-256 is `608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255`. The Mac build verifies it independently before extraction.

This source tree ships no third-party runtime. Local builds must keep all upstream notices. The Mac bundle preserves the Python license and [component notices](../mac/MAC-NOTICES.txt). Review the full [dependency list](../THIRD_PARTY.md). The standalone runtime also contains compiled extensions and native libraries including Tcl and Tk. Review their upstream licensing and linkages before redistribution. If the pinned runtime is unavailable, use the Python companion only. The Mac build requires the exact runtime.

## Separate distribution decisions

The default check validates this public checkout. The additional `--distribution source` and `--distribution mac` checks reserve tagged distribution and binary release for independent review. Both intentionally refuse this candidate. A tagged release needs a reviewed scope, confirmed private reporting and an updated qualification record. Public Mac binaries also require distribution signing, notarization and an independent clean-machine installation, upgrade and rollback. An ad hoc signature is a local integrity check. It carries no external publisher identity. No script in this tree publishes or modifies an existing installation.

## Owner review file

For local review only, create a new owner-only file in a private directory outside the project. Do not use a symlink, credentials or a personal access token. Use a JSON object with the following fields.

| Field | Value |
|---|---|
| `version` | `1.0.0rc20` |
| `inventory_sha256` | Hex digest of the reviewed inventory file |
| `license` | MIT, checked against the project notice |
| `report_to` | Public-facing HTTPS contact form or mailto address for private reports |
| `route_tested`, `notices_reviewed`, `scope_reviewed` | Boolean decisions after completing the corresponding checks |

Run `python3.12 -IB scripts/check_decisions.py "$review_path"`. The check reads a local regular file of at most 4 KiB. It does not contact anyone or copy the file to an archive. The format check cannot verify authority, license validity or delivery. A separate reviewed revision must incorporate the approved terms, contact and evidence before considering distribution.
