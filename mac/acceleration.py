"""macOS launch-time Metal policy. No command strings or paths in the routing ledger."""

import os
import sys
import time
import json
import shutil
import subprocess
from pathlib import Path

G = 1 << 30


def tools():
    import pwd
    from setup122 import installation

    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    return {
        "blender": Path("/Applications/Blender.app/Contents/MacOS/Blender"),
        "llama-server": installation(home)[0] / "AI/Weights/Qwen4-GGUF/llama-server",
    }


def sample(engine, s, data, stage):
    v = s.get("gpu")
    p = s.get("power") or {}
    reason = ""
    if data["block"] or data["backgroundHold"] or stage or not s.get("admission"):
        reason = "Continuity hold"
    elif s.get("thermal") != "Nominal" or s.get("pressure") != "Normal":
        reason = "Thermal or memory guard"
    elif p.get("ac") != True or p.get("net") is None or p["net"] < -5:
        reason = "Power guard"
    elif (
        data["budget"] < 6 * G
        or data.get("cpu") is None
        or data.get("headroom124", {}).get("conflict")
        or data["cpu"] >= data.get("headroom124", {}).get("compute", 90)
    ):
        reason = "System reserve"
    elif any(r[0] == "GPU" and r[2] == "Conflict" for r in s.get("checks", [])):
        reason = "Conflicting GPU readings"
    elif not isinstance(v, (float, int)) or not 0 <= v <= 100:
        reason = "GPU unavailable"
    elif v >= 65:
        reason = "GPU busy"
    count = (
        getattr(engine, "green", 0)
        if 0 < data["ts"] - getattr(engine, "greenTime", -99) <= 6
        else 0
    )
    engine.green = 0 if reason else min(3, count + 1)
    engine.greenTime = data["ts"]
    return reason or ("Ready" if engine.green == 3 else "Sampling GPU")


def classify(cmd):
    path = shutil.which(cmd[0])
    if not path:
        return
    kind = next((k for k, v in tools().items() if Path(path).resolve() == v.resolve()), None)
    a = cmd[1:]
    if kind == "blender":
        if (
            ("-b" in a or "--background" in a)
            and any(x in a for x in ("-a", "--render-anim", "-f", "--render-frame"))
            and any(x in ("-E", "--engine") and y == "CYCLES" for x, y in zip(a, a[1:]))
            and not any(
                x == "--" or x.startswith(("--cycles", "--python", "-P", "--addons")) for x in a
            )
        ):
            return kind, 6 * G
    if kind == "llama-server":
        if any(k.startswith(("LLAMA_ARG_", "GGML_")) for k in os.environ):
            return
        opts = {
            "-m",
            "--model",
            "--host",
            "--port",
            "-c",
            "--ctx-size",
            "-t",
            "--threads",
            "--parallel",
            "-np",
            "--alias",
            "-lv",
            "--verbosity",
        }
        if len(a) % 2 or not set(a[::2]) <= opts:
            return
        models = [Path(y) for x, y in zip(a[::2], a[1::2]) if x in ("-m", "--model")]
        if (
            len(models) != 1
            or not models[0].is_file()
            or models[0].suffix != ".gguf"
            or "-of-" in models[0].name
        ):
            return
        contexts = [
            int(y) if y.isdigit() else 0
            for x, y in zip(a[::2], a[1::2])
            if x in ("-c", "--ctx-size")
        ]
        if len(contexts) != 1 or not 1 <= contexts[0] <= 8192:
            return
        return kind, models[0].stat().st_size + 6 * G


def probe(kind, path):
    try:
        if kind == "blender":
            args = [
                "-b",
                "--factory-startup",
                "--disable-autoexec",
                "--python-expr",
                "import bpy;print('AST_METAL',any(d.type=='METAL' for d in bpy.context.preferences.addons['cycles'].preferences.get_devices_for_type('METAL')))",
            ]
        else:
            args = ["--list-devices"]
        out = subprocess.check_output([str(path), *args], stderr=subprocess.STDOUT, timeout=12)
        return (b"AST_METAL True" if kind == "blender" else b"MTL0:") in out
    except (OSError, subprocess.SubprocessError):
        return False


def read(p, default):
    try:
        return json.loads(p.read_text())
    except (ValueError, OSError):
        return default


def policy(h, need, now):
    if not 0 <= now - h.get("ts", 0) <= 10:
        return "Telemetry stale"
    if h.get("block", True) or h.get("backgroundHold", True) or h.get("budget", 0) < need:
        return "Insufficient reserve"
    return h.get("metal", "Unknown GPU state")


def route(cmd, root, source):
    import fcntl
    import coordinated as gate

    spec = classify(cmd)
    if not spec:
        return cmd
    kind, need = spec
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    ledger = root / "metal.json"
    health = root / "dispatch-health.json"
    available = (
        probe(kind, tools()[kind])
        if policy(read(health, {}), need, time.time()) == "Ready"
        else False
    )
    from asterlane_core.private_files import private_file

    with private_file(root / "metal.lock") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read(ledger, {})
        owner = state.get("owner")
        h = read(health, {})
        now = time.time()
        reason = policy(h, need, now)
        if owner and not gate.alive(*owner):
            owner = None
        if reason == "Ready":
            if owner:
                reason = "Metal slot occupied"
            elif not available:
                reason = "Device unconfirmed"
        token = gate.identity(os.getpid())
        if not token and reason == "Ready":
            reason = "Process identity unavailable"
        if reason == "Ready":
            owner = [os.getpid(), token[0]]
            target = "Metal"
            extra = (
                ["--", "--cycles-device", "METAL"]
                if kind == "blender"
                else ["--device", "MTL0", "-ngl", "auto"]
            )
        elif (
            reason
            in (
                "Insufficient reserve",
                "Telemetry stale",
                "Continuity hold",
                "Thermal or memory guard",
                "Power guard",
                "System reserve",
            )
            or h.get("cpu") is None
            or h["cpu"] >= h.get("headroom124", {}).get("soft", 78)
        ):
            target = "Deferred"
            extra = []
        else:
            target = "CPU"
            extra = (
                ["--", "--cycles-device", "CPU"]
                if kind == "blender"
                else ["--device", "none", "-ngl", "0"]
            )
        event = [int(now), source, kind, target, reason]
        gate.save(ledger, dict(owner=owner, events=([event] + state.get("events", []))[:25]))
    print("Asterlane", kind, target, reason, file=sys.stderr, flush=True)
    if target == "Deferred":
        raise SystemExit(75)
    return cmd + extra


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import coordinated as gate

    name = sys.argv[1]
    cmd = [str(tools()[name]), *sys.argv[2:]]
    os.execv(cmd[0], route(cmd, gate.ROOT, "SSH" if os.getenv("SSH_CONNECTION") else "Local"))
