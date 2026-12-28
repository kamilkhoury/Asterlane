# Delivery and permissions

The source release builds one Mac desktop and a Python companion. The desktop is the reference for the full interface. The browser cannot operate a Mac through the native bridge. Their display and permission scopes differ.

| Capability | Apple Silicon desktop | Python companion |
|---|---|---|
| Overview, history and compact | Full dashboard, local records and four compact tabs | Read-only session with optional aggregate history and a compact summary |
| Workloads and recovery | Native inspection, process controls, admission policies and recovery | Read-only browser and explicitly started terminal workers |
| Transfers | Browser observations, managed work, progress, signed local integrity records and optional NAS checks | Opt-in download directory, queue reports and separate ledger |
| Hardware and network | macOS collectors, optional helper, Bluetooth and configured sensors | Optional provider flags, platform-dependent counters and reports |
| Local assistance | Desktop settings, policy and agent interface | Selected local model counters and optional tools |

## Before first launch

Use the [build and self-test instructions](release.md). Run as an ordinary user. Operational launch can start discovery, read local process and activity data, and check accessible Downloads and configured folders. Review the permissions requested by macOS. Observe mode does not mean all data collection is disabled. Enable only the sources you need. Do not grant broad access to troubleshoot a missing provider. Network visibility depends on the operating system, the selected device and permissions.

## Existing installations

This preview preserves the internal application identifier. Its ad hoc signature and release numbering are different from earlier internally signed builds. Do not install it over an existing desktop. A safe migration requires matching signing requirements, compatible permissions, a complete backup of state and private keys, an inactive queue and a rehearsal on a separate Mac. Confirm that old signed records, partial transfer positions, calibrations, preferences and history survive. Test rollback on a copy before an upgrade. Never run two operational workers on one store.

## Existing NAS verification

No NAS is selected by name on a new installation. The verification lane requires an explicit binding. Choose a mounted SMB share with the existing matching public checkpoint and weights directory. Use a single verified mount, even if Finder shows aliases. The following check uses the bundled runtime and never edits the NAS.

```sh
res="$app/Contents/Resources"
"$res/python/bin/python3.12" -IB "$res/bind_volume.py" "/Volumes/YourMount"
```

Only after the existing desktop has stopped safely and you have checked the proposed mount, use the same command with `--save` to create a missing private profile. It will refuse to overwrite an existing one. Do not replace a preconfigured profile containing provider entries. This workflow cannot initialize a blank share or replace a lost trust anchor. The desktop validates the endpoint and public key again before trusting an alias. Roll back a new profile by setting it aside while the app is closed. Never delete the ledger.

## Companion

Use the [browser setup](../README.md#first-run) to install the command suite. The basic monitor works offline with aggregate counters only. Enable providers explicitly. Anyone with the session link and access to the local service may be able to see the measurements selected at startup. Keep the ephemeral loopback link private. Native controls remain outside this HTTP service. Linux, Windows, Intel Mac and other hardware need their own qualification.
