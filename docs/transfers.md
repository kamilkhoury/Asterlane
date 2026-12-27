# Transfer continuity

## Downloads

Run `asterlane --downloads "$HOME/Downloads" --ledger "$HOME/.transfer-ledger"` with a dedicated owner-only ledger outside the observed folder. Without this option digests last only for the monitoring session. The opt-in ledger stores local paths, times and SHA-256 observations. The first stable digest establishes a local reference. It does not certify a trusted source or a complete download.

Each poll examines up to 512 directory entries and hashes at most 4 MiB from one stable regular file. Pending files take rotating turns, with every fourth turn reserved for existing baselines when both groups have work. A failed read is shown on the affected row while other files continue. The ledger retains decisions across restarts. Repeated observations of unchanged content preserve event numbers. For a removal, confirm the volume is available and explicitly observe the missing path. Browser and Finder transfers stay under native control.

```sh
python -m asterlane.integrity --state "$HOME/.transfer-ledger" history
python -m asterlane.integrity --state "$HOME/.transfer-ledger" accept 12 14
python -m asterlane.integrity --state "$HOME/.transfer-ledger" reopen 15
```

Substitute current event numbers. Decisions recheck each file and apply as one transaction without modifying files. Owner-only storage does not protect against compromise of that account. Retain a separately protected backup.

## Queue

Use direct POSIX paths and a dedicated private state directory outside source and destination. The destination must exist and support private staging and hard links.

```sh
python -m asterlane.copy_queue --state "$HOME/.copy-plan" --remember --limit-mib 40 --into "$DEST" "$FIRST" "$SECOND"
python -m asterlane.copy_queue --state "$HOME/.copy-plan" --recover
```

Run the second command only after interruption. A saved plan holds up to 256 source paths and revisions, the destination identity and the rate policy until verified completion. Recovery checks every source and re-verifies completed destinations. If a source changed, preserve the original plan and start a new plan in another state directory and destination.

Both copy_queue and download accept an optional per-worker ceiling in MiB/s. A transient retry halves the paced rate down to one eighth of the ceiling. Each clean ten-second interval with continued data increases it by one eighth up to the ceiling. Pacing operates on buffered chunks. It does not enforce instantaneous limits across the host or other applications.

## Model transfer reports

Use --model-transfers DIRECTORY with a private local POSIX directory. Each worker atomically publishes one owner-only JSON file up to 4 KiB. The reader accepts up to 32 reports in the first 64 entries. It reads status only. It never follows worker-supplied links.

The title, destination and app are display labels. Include a 40- or 64-character lowercase hexadecimal revision, a Unix timestamp in ts and the current phase (receiving, readback, paused, failed or complete). Provide total, received and verified bytes as cumulative integers including retained data, plus files and checked as counts. The complete boolean requires the complete phase and matching totals. The worker owns its verification claim. A status card cannot independently attest to content integrity.

## Inspecting progress

Downloads and Queue use the same progress indicator. Open it with a click, Enter or Space to check the exact byte count, remaining bytes and observation time. Press Escape to collapse details. This is a read-only inspection. It cannot change a transfer. A static size alone cannot establish activity.

**Measurement policy.** A moving fill requires two positive-time observations of the same phase and total with increasing cumulative bytes. The observations must be at most ten seconds apart and the newest less than ten seconds old. Repeated snapshots of the same observation do not extend motion. Completion, a new phase, ambiguous duplicate identifiers or a counter reset suppress motion. A model readback shows verified bytes separately from received bytes. Folder observations without an authoritative total retain a size and rate instead of a fabricated percentage.

**Continuity and accessibility.** Inspection follows the same transfer through refreshes and closes when its stage changes. Pausing the view, losing contact or requesting reduced motion disables animation. The collector and worker need no additional access. To check changes, compare advancing and unchanged byte samples in both themes, repeat with a new phase, test a paused view, then navigate with the keyboard during refresh. Restore the previous workbench script and stylesheet together to roll back this presentation.
