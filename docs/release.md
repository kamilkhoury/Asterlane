# Source preview 1.0.0rc2 · Mac build 127

The original code and documentation use the [MIT License](../LICENSE). The repository is a source preview. A tagged release requires separate qualification, including a verified private reporting route. Record a successful non-sensitive test of that route. Complete the dependency review and confirm the [capability matrix](delivery.md). Build from a reviewed checkout. The project does not distribute prebuilt Mac apps with this preview.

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
python3.12 -IB scripts/check_release.py --source "$source_zip" --wheel "$wheel"
```

Treat the reviewed source commit and the digest of the release record as independent trust inputs. Compare every tracked file against the inventory, including the inventory itself against that commit. Never regenerate the list automatically to silence an unexpected file. Require a new candidate identifier and native build number for any release changes. Keep private reports, runtime state, archives and credentials outside the checkout.

## Dependency inventory

| Component | Function | Source and notices |
|---|---|---|
| psutil 7.2.2 | Runtime dependency on all platforms. Included in the standalone Mac client. | [Wheel index](https://pypi.org/project/psutil/7.2.2/#files) and [BSD-3-Clause notice](https://github.com/giampaolo/psutil/blob/release-7.2.2/LICENSE) |
| CPython 3.12.16, Apple Silicon | Bundled only with the standalone Mac build | [Runtime releases](https://github.com/astral-sh/python-build-standalone/releases) and [Python notices](https://docs.python.org/3.12/license.html) |
| setuptools 81.0.0 and wheel 0.45.1 | Wheel construction only | [setuptools](https://pypi.org/project/setuptools/81.0.0/) and [wheel](https://pypi.org/project/wheel/0.45.1/). Their development wheels are excluded from the candidate. |
| Swift, AppKit, WebKit, Foundation and UserNotifications | Mac build tools and system frameworks | Supplied with the system developer tools and macOS |

The [wheel lock](../scripts/arm64-build.txt) contains the three expected SHA-256 values. To reproduce the optional desktop runtime, match a CPython 3.12.16 aarch64-apple-darwin install-only tar.gz from the linked upstream archive by published SHA-256 `608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255`. Keep the archive outside the project and provide its absolute path as ASTERLANE_RUNTIME. A matching digest identifies the tested file. Independent confirmation of the publisher and release tag is pending. Stop if no match is available. The standalone build also needs ASTERLANE_PSUTIL_WHEEL from the pinned wheelhouse. Follow [native build instructions](../native/README.md).

This source tree ships no third-party runtime. Local builds must keep all upstream notices. The Mac bundle preserves the included Python and psutil notices. The standalone runtime also contains compiled extensions and native libraries including Tcl and Tk. Review their upstream licensing and linkages before redistribution. Treat an unavailable runtime as a reason to build only the lightweight launcher, never to substitute an unchecked archive.

## Separate distribution decisions

`python3.12 -IB scripts/check_release.py --distribution source` and `--distribution mac` must refuse this evaluation snapshot. Only a new, independently reviewed revision can lift a hold. Public Mac binaries also require distribution signing, notarization and an independent clean-machine installation, upgrade and rollback. An ad hoc signature is a local integrity check. It carries no external publisher identity. No script in this tree publishes or modifies an existing installation.

## Owner review file

For local review only, create a new owner-only file in a private directory outside the project. Do not use a symlink, credentials or a personal access token. Use a JSON object with the following fields.

| Field | Value |
|---|---|
| `version` | `1.0.0rc2` |
| `inventory_sha256` | Hex digest of the reviewed inventory file |
| `license` | MIT, checked against the project notice |
| `report_to` | Public-facing HTTPS contact form or mailto address for private reports |
| `route_tested`, `notices_reviewed`, `scope_reviewed` | Boolean decisions after completing the corresponding checks |

Run `python3.12 -IB scripts/check_decisions.py "$review_path"`. The check reads a local regular file of at most 4 KiB. It does not contact anyone or copy the file to an archive. The format check cannot verify authority, license validity or delivery. A separate reviewed revision must incorporate the approved terms, contact and evidence before considering distribution.
