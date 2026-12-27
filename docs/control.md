# Independent process controls

Use the **Jobs** view to locate a PID. From an ordinary POSIX terminal inspect the current identity with `python -m asterlane.control PID`. Substitute the actual number. Check the path, parent and creation time before taking action. A process name cannot prove that a job is idle or safe to interrupt.

Run `python -m asterlane.control PID ACTION` and type the requested action and PID within 12 seconds. The controller checks ownership and identity again before acting. There is no browser endpoint or background automation for these actions.

| Action | Behavior |
|---|---|
| `pause` | Suspend one process, verify, then resume. The default hold is ten seconds. Use `--seconds 1` through `--seconds 60`. Ctrl+C during the hold requests early release. |
| `resume` | Continue a verified stopped process. Check why it was stopped first. |
| `stop` | Request termination with SIGTERM and wait up to 15 seconds. |
| `force` | Send SIGKILL and wait up to six seconds. Never follows a timeout automatically. |
| `restart`, `force-restart` | On macOS use the corresponding stop or force operation. After confirmed exit, check the original bundle for changes and existing instances before asking Launch Services to reopen it in the background. |

Save active work first. SIGTERM can close windows without a save prompt. SIGKILL can lose data. Children can survive and services can relaunch. A pause leaves locks held and may break connections. If the controller crashes, inspect again before using `resume`. Process state can change between checks and OS operations. A verified exit or new PID does not establish responsiveness, work completion or document restoration.

Only use trusted installed software. Reopening is restricted to regular main executables in direct application bundles under the system or current user's Applications folder. Launch arguments are never replayed. Paths and file metadata cannot prove publisher identity. System services, known sensitive names, the controller's ancestors, root and unrelated accounts are protected. Interpreters require a local check of initial arguments to recognize protected workers. Arguments are discarded without display or storage. Protections cannot recognize every critical job or prevent spoofed names. No automatic intervention follows a refusal.

## Bind a plan to a sampled process

In Jobs, Priorities or System map, enter an exact PID and choose a terminal plan. The generated command includes the observed start time in seconds since the Unix epoch. The controller rejects a mismatched `--born` value. Review the target again before confirmation. The map shows resident memory and CPU per observed process, including its visible ancestors. Shared pages can overlap. Never add these estimates to infer total physical memory.

Use `watch` for a read-only exit check with the same duration range as pause. An exit confirms only that the original process ended. Verify task results separately. A timeout produces a nonzero return without stopping the target.

## Control new work

For a batch launched with `python -m asterlane.supervise --limit 4 --charge-reserve 20 90 -- COMMAND`, type `limit 1` to reduce concurrency and `limit 4` to restore it. Limits affect future starts only. Replace COMMAND with an approved tool. The launch limit remains the ceiling.

The optional charge policy enables adaptive admission for the batch. At or below the selected floor on battery power, new starts wait until charge reaches the release target and reserves stay clear for 60 seconds. The minimum floor is 15%. Choose a target your charging policy can reach. Unavailable readings prevent admission. Checkpoints require explicit participation and release if evidence is lost. External power alone does not prove the battery is charging.
