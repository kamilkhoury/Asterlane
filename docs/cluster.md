# Shared scheduling

Use a pool when several trusted workers have the same local recipe and only one should claim a given job. The operator starts each worker explicitly. No listener, remote command channel or automatic installation is required.

## Requirements

- Use unprivileged accounts and a dedicated **empty, mode 0700** directory on a trusted POSIX filesystem. All peers must see consistent ownership, atomic exclusive creation, directory creation, directory sync and current file contents. Use the canonical mount path. Do not use cloud-synced replicas, anonymous shares or a filesystem that can split into two independent queues.
- Keep a separate 32-byte random key outside the share, owned by each worker with mode 0600. Provision it privately through an existing trusted channel. Use a different key per pool. A shared key authenticates membership. Peer names are audit labels and any member can assert any name. Do not grant membership to untrusted users. The queue stores job IDs, timestamps, labels, digests, claims and exit codes in clear text.
- Use canonical local paths for recipes and working directories. Protect all ancestor directories and dependencies against modification by other accounts. Keep each working directory disjoint from the pool. Do not mount the share under a second alias. The storage service and every member must be trusted to preserve claims.
- Keep the worker clocks synchronized. A request is eligible for one hour. A future request is ineligible until its timestamp is reached.

## Local recipe

Each participant supplies its own owner-only JSON file, at most 16 KiB. The example checks an existing local input with a trusted utility. Replace the absolute paths with those on each worker.

```json
{
  "name": "count",
  "version": "v1",
  "cwd": "/private/workspace",
  "argv": ["/usr/bin/wc", "-c", "input.txt"],
  "inputs": ["input.txt"]
}
```

The command must use an absolute executable, up to 64 arguments including the program and one to sixteen named regular input files in the working directory. Each input is limited to 4 MiB. The name, version, executable basename, arguments and input hashes must agree. Review the executable and dependencies independently. They are not distributed by the pool. Use a new version when they change. Choose a self-contained foreground job, with no detached children or shared side effects. Standard streams go to the null device. The worker supplies only a basic PATH. Keep results in the local workspace and verify them separately.

## Operation

Set POOL, KEY and RECIPE to the respective paths in each operator's shell. Initialize once. A limit of two permits two distinct foreground jobs across the entire pool.

```sh
python -m asterlane.cluster "$POOL" --key "$KEY" init --limit 2
python -m asterlane.cluster "$POOL" --key "$KEY" submit review-01 --peer desk --recipe "$RECIPE"
python -m asterlane.cluster "$POOL" --key "$KEY" work review-01 --peer worker-a --issuer desk --recipe "$RECIPE"
python -m asterlane.cluster "$POOL" --key "$KEY" status review-01
```

A second eligible host can issue the same work command with its own worker label. No program name, command or input path comes from the shared request. The first eligible worker to reserve a slot and claim the ID executes the local recipe. The admission checks reserve the smaller of 8 GiB or 35% of physical memory and the smaller of 25 GB or 35% of local working storage. A deferred or busy result leaves the request pending. Retry the same ID after checking status. A complete outcome means that the child exited successfully. The scheduler cannot prove the quality of its work.

## Recovery

One job ID denotes a single attempt. Keep the entire queue intact while any peer can use it. A claimed request with no result can mean work is running, a connection was lost or a worker stopped unexpectedly. Workers never reclaim uncertain slots or retry ambiguous starts. A partial record causes a refusal. Inspect every participating host and verify outputs independently before retiring an unusable pool. To recover capacity, quiesce all participants, retain the old pool for audit and initialize a separate empty pool with a fresh key. Never replay unknown work under a new ID.

A successful chmod alone does not prove that a network volume retains the required permissions. Reopen the pool from each participating machine and check its mode after a file is created. If it becomes accessible to other users, stop and use a compatible private share. Avoid weakening the checks. To enroll a worker in local incident handling, append `--guard "$GUARD"` to its work command. See [Admission guard](guard.md).
