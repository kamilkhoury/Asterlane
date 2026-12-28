# Device trust and integrity recovery

## Controls and history

Paired indicator controls need a source time within 20 seconds and at most two seconds ahead. A fresh comparison precedes the request. An expired response after a write leaves the result unconfirmed. Inspect the device before retrying. Identity failures during polling or control hold that pairing across restarts. Check its identity independently before disconnecting and explicitly importing the reviewed profile again.

Disconnecting stops collection and retains history. With Asterlane closed, run these commands from the resource or source directory. Replace DEVICE with the 20-character identity from the list. A new pairing with a different configuration gets a distinct identity even when the display name is reused.

    python3 -B field10.py list
    python3 -B field10.py retain DEVICE --days 30
    python3 -B field10.py erase DEVICE

Age limits are opt-in, apply immediately after confirmation and run about every five minutes during collection. Global count caps still apply. Erasure requires typed confirmation and removes the selected samples, new identity-scoped events, cleared incidents and age rule. Open incidents, trust holds and historical events that identify only a name remain. This is logical database deletion. Backups remain separate.

## Execution and reports

The POSIX coordinated run path and paired recipe workers share the direct executable policy. This does not govern every app, nested command, shell body or independent GPU launcher. Recipe workers recheck the execution host catalog and applicable peer grants after queue admission. Peer transfer reports expire after 45 seconds by both local receipt and source time. Changing the watched certificate, address or local grant removes the report from current decisions. A remote revocation becomes visible on the next poll or expiry.

## Offline archives

Use GnuPG 2.2 or later, a trusted local Mac and a private archive destination supporting hard links. Keep an independently stored public key fingerprint, signed checkpoint and its SHA-256 digest. Use a fresh versioned filename for each backup. Allow temporary space on the local Mac for the unencrypted records. Keep the long unique archive passphrase separately. The tool prompts for it.

    python3 -B backup120.py backup "$HOME/Library/Application Support/Asterlane/Integrity86" history-001.gpg CHECKPOINT_JSON PUBLIC_KEY_SHA256 CHECKPOINT_SHA256
    python3 -B backup120.py restore history-001.gpg restored-001 CHECKPOINT_JSON PUBLIC_KEY_SHA256 CHECKPOINT_SHA256

The version 1 archive includes the journal and public key only. The source files being monitored, private signing key and external checkpoint are excluded. The tool verifies the signed journal against the supplied witness, refuses overwrites and reports the count after the witnessed sequence. Those later records have signatures but lack independent confirmation. Test restore into a new, private directory before relying on the archive. Keep restored history separate from the live monitor. A replacement Mac needs its own signing identity and witness directory.

## Publication and recovery

A full rehash request persists across normal relaunches. Each completed file is recorded with its request ID. A file interrupted during hashing starts again from its first byte. Offline coverage remains incomplete. An acknowledged issue is not a new content baseline.

The Mac stages a signed local publication receipt before writing a numbered NAS checkpoint. If the pointer update was interrupted, only the exact signed receipt, destination, prior pointer and complete numbered bytes authorize finishing that update. Keep the receipt, journal, public key and remote files intact if verification stops. A partial file, a missing receipt with a newer numbered record, or any conflicting history still requires independent review. Never truncate the journal to match a pointer.

On filesystems without hard links the encrypted backup uses exclusive creation and checks the ciphertext against the local sealed archive. A failed copy may leave a partial archive. Keep the source history and use a new destination name for retries. Restore into a fresh directory and verify the signed history before relying on the copy.
