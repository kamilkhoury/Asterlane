"""Explicit compatible compute launches only. No GPU reset, overclocking or process migration."""

import os
import sys
import time
import json
import re
import subprocess
import topology80 as hw


def score(c, need):
    load, total, used, temp = (c.get(k) for k in ("load", "total", "used", "temp"))
    if (
        None in (load, total, used, temp)
        or temp >= 82
        or load >= 75
        or c.get("ecc")
        or total <= 0
        or total - used < need + 512
    ):
        return None
    p = c.get("now")
    bandwidth = hw.speeds[p[0]] * p[1] if p else 0
    return round(
        0.45 * (100 - load)
        + 35 * (total - used - need) / total
        + 0.10 * (100 - temp)
        + 10 * min(1, bandwidth / 256),
        3,
    )


def select(cards, kind, need, busy):
    candidates = []
    for c in cards:
        uid = c["id"]
        if c["backend"] != kind or uid in busy or not re.fullmatch(r"GPU-[a-fA-F0-9-]{16,64}", uid):
            continue
        value = score(c, need)
        if value != None:
            candidates.append((value, uid))
    return max(candidates) if candidates else None


def launch(root, args):
    import coordinated as gate

    if (
        len(args) < 3
        or args[0].lower() not in ("cuda", "rocm")
        or not args[1].isdigit()
        or not 0 < int(args[1]) <= 2**30
    ):
        print("Use coordinated.py gpu cuda|rocm REQUIRED_MiB COMMAND ...", file=sys.stderr)
        return 64
    kind = "CUDA" if args[0].lower() == "cuda" else "ROCm"
    need = int(args[1])
    cmd = args[2:]
    if any(
        k in os.environ
        for k in (
            "CUDA_VISIBLE_DEVICES",
            "HIP_VISIBLE_DEVICES",
            "ROCR_VISIBLE_DEVICES",
            "GPU_DEVICE_ORDINAL",
            "NVIDIA_VISIBLE_DEVICES",
        )
    ):
        print(
            "Existing device selection preserved. Use the native command directly.", file=sys.stderr
        )
        return 64
    if kind == "ROCm" and not sys.platform.startswith("linux"):
        return 69
    try:
        token = gate.identity(os.getpid())
        if not token:
            return 75
        cards = hw.sample_cards()
        with gate.transaction(root):
            t = time.time()
            health = json.loads((root / "dispatch-health.json").read_text())
            if not gate.limit(health, t)[0]:
                return 75
            p = root / "gpu-reservations.json"
            owners = json.loads(p.read_text()) if p.exists() else {}
            active = {k: v for k, v in owners.items() if gate.alive(*v)}
            choice = select(cards, kind, need, active)
            if not choice:
                print("No card with verified headroom. Retry later.", file=sys.stderr)
                return 75
            quality, uid = choice
            active[uid] = [os.getpid(), token[0]]
            gate.save(p, active)
        env = os.environ.copy()
        env["CUDA_VISIBLE_DEVICES" if kind == "CUDA" else "ROCR_VISIBLE_DEVICES"] = uid
        print("Asterlane selected", kind, uid, "score", quality, file=sys.stderr, flush=True)
        if os.name == "nt":
            return subprocess.call(cmd, env=env)
        os.execvpe(cmd[0], cmd, env)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        print("Placement unavailable", type(e).__name__, file=sys.stderr)
        return 75
