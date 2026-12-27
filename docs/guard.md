# Admission guard

Use this option to delay the start of enrolled background jobs during a resource incident. Independent programs continue running. Ordinary dashboard sessions take no action.

On each host, choose one new local directory accessible only by its owner. Keep this directory off shared storage. Run the monitor in one terminal and the other commands in separate terminals with the same environment variable.

```sh
export GUARD="$HOME/.asterlane-guard"
mkdir -m 700 "$GUARD"
asterlane --guard "$GUARD"
python -m asterlane.supervise --guard "$GUARD" -- /bin/echo ready
python -m asterlane.response "$GUARD" --watch
```

The Assistance view lists recent transitions. A request is distinct from a supervisor receipt. A receipt means a pending start was deferred. It does not establish that the delay caused recovery. The monitor records clearance, lost evidence and expiry under continued load separately. One publisher owns the local directory. The database retains 2,048 recent events. Use `--since N` to continue after a sequence number. Consumers should detect gaps and treat a replaced directory as a new stream.

The monitor uses the advisory conditions in Alerts. During an event, a participating supervisor independently checks the same resource before honoring the request. A single hold lasts up to 60 seconds. Evidence older than eight seconds cannot authorize a new delay. A confirmed decision is cached for at most two seconds. A stale publisher, a database error or an unavailable local reading releases this additional gate. The independent adaptive policy and manual controls still apply. Cluster workers may add `--guard "$GUARD"` after the work subcommand. A deferred request remains pending for a later worker invocation.

To obtain a diagnostic suggestion, use `python -m asterlane.advice --port PORT --watch "$GUARD"` with a trusted compatible loopback model. Only a predefined category is interpolated into the request. The watcher checks the active event before and after inference and rejects stale suggestions. Restarting it can revisit still-fresh events. No model output can issue commands, select a process or operate a device. Stop the watcher with Control-C. Stop the monitor to release admission holds. Keep private event records out of shared packages.
