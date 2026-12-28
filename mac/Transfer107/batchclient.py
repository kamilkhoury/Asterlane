"""Opt in once per trusted NAS share. Never store credentials or enable SSH."""

import json, os, re, shlex, subprocess as sp, sys, base64, hashlib, shutil, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import packed, adaptive112 as ar


def call(cfg, request, probe=False):
    host = cfg["host"]
    packed.need(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*", host), "Invalid SSH destination")
    budget = ar.limits([cfg.get("_latency112", 4)] * 2, protected=bool(request.get("verify")))[1]
    cmd = [
        "/usr/bin/ssh",
        "-T",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=6",
        "-o",
        "ServerAliveInterval=" + str(max(10, budget // 3)),
        "-o",
        "ServerAliveCountMax=3",
        "-o",
        "ClearAllForwardings=yes",
        "-o",
        "ForwardAgent=no",
    ]
    if cfg.get("known"):
        cmd += ["-o", "UserKnownHostsFile=" + shlex.quote(cfg["known"])]
    if cfg.get("socket"):
        cmd += ["-S", cfg["socket"]]
    encoded = base64.b64encode(json.dumps(request).encode()).decode()
    start = time.monotonic()
    result = sp.run(
        cmd + [host, "python3 -I -B - " + encoded],
        input=Path(__file__).with_name("receive.py").read_bytes(),
        stdout=sp.PIPE,
        stderr=sp.PIPE,
        timeout=max(25, budget) if probe else max(900, budget * 10),
    )
    if result.returncode:
        raise RuntimeError(
            "SSH receiver unavailable: " + result.stderr.decode(errors="replace")[-320:]
        )
    cfg["_latency112"] = time.monotonic() - start
    reports = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    if probe:
        packed.need(reports == [{"ready": True}], "NAS identity not confirmed")
    else:
        packed.need(
            [x["archive"] for x in reports] == request["archives"], "Incomplete NAS receipt"
        )
    return reports


def cfgfile(state, smb):
    return state / ("nas-" + hashlib.sha256(smb.encode()).hexdigest() + ".json")


def pair(t, vol, host, remote):
    vol = Path(vol).resolve(strict=True)
    smb = t.mount(vol)
    t.require(
        smb and vol.is_mount() and Path(remote).is_absolute() and ".." not in Path(remote).parts,
        "Select mounted SMB root and absolute NAS path",
    )
    cfg = {"host": host, "remote": remote, "smb": smb}
    t.STATE.mkdir(exist_ok=True, parents=True)
    import tempfile, uuid

    with tempfile.TemporaryDirectory(prefix=".ow-check-", dir=vol) as d:
        proof = uuid.uuid4().hex
        (Path(d) / "proof").write_text(proof)
        call(
            cfg,
            dict(
                dest=remote,
                box=str(Path(remote) / Path(d).name),
                proof=proof,
                marker="proof",
                archives=[],
            ),
            True,
        )
    t.store(cfgfile(t.STATE, smb), cfg)
    print("Verified NAS pairing. Automatic archive batching active for", vol)


def accelerate(t, j):
    if not j.smb:
        return set()
    candidates = [(n, s) for n, s in j.index.items() if t.stat.S_ISREG(s[0]) and s[1] < 8000000]
    if len(candidates) < 128:
        return set()
    f = cfgfile(t.STATE, j.smb)
    if not f.is_file():
        print(
            "No trusted NAS receiver paired. Using direct SMB. See Transfer/Guide.html.", flush=True
        )
        return set()
    cfg = t.read(f)
    t.require(cfg["smb"] == j.smb, "Share identity differs")
    root = Path(cfg["remote"])
    req = dict(
        dest=str(root / j.dest.relative_to(j.vol)),
        box=str(root / j.box.relative_to(j.vol)),
        proof=(j.box / "identity.json").read_text(),
        marker="identity.json",
        archives=[],
    )
    try:
        call(cfg, req, True)
    except (RuntimeError, sp.TimeoutExpired) as e:
        print("NAS receiver unavailable. Safe SMB fallback.", str(e)[:170], flush=True)
        return set()
    j.guard()
    cache = j.home / "batches"
    completed = set()
    j.packs = []
    j.pair = (cfg, req)
    for path, entries in packed.batches(j.source, sorted(candidates), cache, t.attrs, j.guard):
        j.guard()
        j.phase = "Uploading small-file batch"
        j.progress(force=True)
        remote = packed.upload(path, j.box, j.guard)
        req["archives"] = [path.stem]
        try:
            receipt = call(cfg, req)[0]
        except (RuntimeError, sp.TimeoutExpired) as e:
            raise t.Offline("Resume after receiver check: " + str(e))
        t.require(sum(receipt["counts"].values()) == len(entries), "Incomplete archive receipt")
        exceptions = set(receipt["exceptions"])
        with (j.home / "receipts.jsonl").open("a") as out:
            print(json.dumps(receipt), file=out)
        for i, (n, s, h) in enumerate(entries):
            if i not in exceptions:
                completed.add(n)
        j.guard()
        print("NAS batch", receipt["counts"], "Regular verification follows.", flush=True)
        j.packs.append((path.stem, entries, exceptions, remote, path.stat().st_size))
        path.unlink()
    return completed


def verify_batches(t, j):
    j.hashes = {}
    if not getattr(j, "packs", None):
        return
    cfg, req = j.pair
    for key, entries, exceptions, remote, size in j.packs:
        j.guard()
        req.update(archives=[key], verify=True)
        try:
            r = call(cfg, req)[0]
        except (RuntimeError, sp.TimeoutExpired):
            print("Receiver disconnected. Verifying remaining batches over SMB.", flush=True)
            return
        t.require(
            sum(r["counts"].values()) == len(entries) and set(r["exceptions"]) <= exceptions,
            "Remote file changed during verification",
        )
        for i, (n, s, h) in enumerate(entries):
            if i in exceptions:
                continue
            t.require(
                list(t.fingerprint(j.source / n)) == s
                and t.digest(j.source / n) == h
                and not t.attrs(j.source / n),
                "Changed source " + n,
            )
            j.hashes[n] = h
        with (j.home / "verified-batches.jsonl").open("a") as out:
            print(json.dumps(r), file=out)
        j.guard()
        if not remote.is_symlink() and remote.is_file() and remote.stat().st_size == size:
            remote.unlink()
