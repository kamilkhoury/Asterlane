"""Optional local llama.cpp advice. No tools, proxies or redirects.

Use --enable-default for the installed Qwen preset or --enable PORT MODEL to select a trusted local llama-server alias. Use
--disable to opt out. With no action, read one JSON incident from stdin.
advise(event, path=None) is synchronous. Call it off the sampling/UI thread.
Only the category, severity and open state reach the model. The caller owns
incident deduplication and must recheck identity and state before display.
"""

import argparse
import configparser
import ctypes
import plistlib
import subprocess
import http.client
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import threading

CONFIG = Path.home() / "Library/Application Support/Asterlane/inference121.json"
TIMEOUT = 6.0
MAX_REPLY = 16384
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from asterlane_core import transport_events
from asterlane_core.permissions import private_bytes as _private
from setup122 import installation
from asterlane_core.advisory import KINDS as KINDS, payload

PROMPT = (
    "You provide read-only advice for a Mac monitor. Given only the category and "
    "severity of an open incident, suggest one safe observation to check in the "
    "dashboard. Use at most two short plain sentences. Do not infer the cause, "
    "claim action was taken, give commands, change settings, or include URLs."
)
_busy = threading.Lock()


def _result(state, reason="", advice=""):
    return dict(state=state, reason=reason, advice=advice)


def default_config():
    """Read the configured offline preset. Never read the key here."""
    try:
        root, label = installation(Path.home())
        base = root / "AI/Weights/Qwen4-GGUF"
        ini = root / "AI/Runtime/models.ini"
        launch = Path.home() / "Library/LaunchAgents" / (label + ".plist")
        data = plistlib.loads(_private(launch, 65536))
        args = data["ProgramArguments"]
        if (
            data.get("Label") != label
            or not isinstance(args, list)
            or not all(isinstance(a, str) for a in args)
            or args[0] != str(base / "llama-server")
            or data.get("WorkingDirectory") != str(root)
            or "--offline" not in args
        ):
            raise ValueError

        def option(k):
            if args.count(k) != 1:
                raise ValueError
            return args[args.index(k) + 1]

        if (
            option("--host") != "127.0.0.1"
            or option("--models-preset") != str(ini)
            or option("--api-key-file") != str(root / "AI/Private/key")
        ):
            raise ValueError
        preset = configparser.ConfigParser(interpolation=None)
        preset.read_string(_private(ini, 65536).decode())
        (section,) = [
            name for name in preset.sections() if preset[name].get("alias") == "qwen4-local:latest"
        ]
        profile = preset[section]
        weights = base / "Qwen4-35B-A3B-Mix-33G.gguf"
        if (
            root / profile["model"] != weights
            or not weights.is_file()
            or weights.is_symlink()
            or profile["alias"] != "qwen4-local:latest"
            or not (base / "llama-server").is_file()
        ):
            raise ValueError
        port = int(option("--port"))
        if not 1 <= port <= 65535:
            raise ValueError
        return dict(
            enabled=True, backend="llama.cpp", port=port, model=profile["alias"], preset=section
        )
    except (
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        OSError,
        ValueError,
        configparser.Error,
        plistlib.InvalidFileException,
        RecursionError,
        OverflowError,
    ) as exc:
        raise ValueError("Local Qwen preset is unavailable.") from exc


def _peer(port, client=None, *, resident=False, root=None):
    # Match the actual accepted TCP connection before disclosing a credential.
    # An unrelated process listening on the configured port cannot receive it.
    if sys.platform != "darwin":
        return False
    query = "127.0.0.1:" + str(port)
    if client is not None:
        query += "->127.0.0.1:" + str(client)
    cmd = [
        "/usr/sbin/lsof",
        "-nP",
        "-a",
        "-u",
        str(os.getuid()),
        "-iTCP:" + str(port),
        "-sTCP:" + ("ESTABLISHED" if client is not None else "LISTEN"),
        "-Fpn",
    ]
    pid = None
    try:
        lines = subprocess.run(
            cmd, timeout=1.5, capture_output=True, check=True
        ).stdout.splitlines()
        for row in lines:
            if row.startswith(b"p"):
                pid = int(row[1:])
            if pid and row == ("n" + query).encode():
                buf = ctypes.create_string_buffer(4096)
                length = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pidpath(pid, buf, len(buf))
                base = (root or installation(Path.home())[0]) / "AI/Weights/Qwen4-GGUF"
                if length <= 0 or buf.value != os.fsencode(base / "llama-server"):
                    return False
                if not resident:
                    return True
                weights = base / "Qwen4-35B-A3B-Mix-33G.gguf"
                mapped = subprocess.run(
                    ["/usr/sbin/lsof", "-nP", "-a", "-p", str(pid), "-Ft", str(weights)],
                    capture_output=True,
                    timeout=1.5,
                    check=True,
                )
                rss = (
                    int(
                        subprocess.check_output(
                            ["/bin/ps", "-p", str(pid), "-o", "rss="], timeout=1
                        )
                    )
                    * 1024
                )
                return b"tREG" in mapped.stdout and rss >= weights.stat().st_size * 0.75
    except (OSError, ValueError, subprocess.SubprocessError, AttributeError):
        pass
    return False


def _authorization(sock, port, resident=False):
    root, _ = installation(Path.home())
    if not _peer(port, sock.getsockname()[1], resident=resident, root=root):
        raise ValueError
    key = _private(root / "AI/Private/key", 4096, secret=True).strip()
    if not re.fullmatch(rb"[!-~]{1,4096}", key):
        raise ValueError
    return "Bearer " + key.decode("ascii")


def enable_default(path=None):
    try:
        config = default_config()
        _store(Path(path) if path is not None else CONFIG, config)
        return _result("enabled", "Local Qwen advice enabled. No server was started.")
    except (OSError, ValueError):
        return _result("invalid", "Check the local Qwen preset and configuration permissions.")


def disable(path=None):
    try:
        _store(Path(path) if path is not None else CONFIG, dict(enabled=False))
        return _result("disabled", "Local advice is off.")
    except OSError:
        return _result("invalid", "Could not save the setting. Check configuration permissions.")


def status(path=None):
    try:
        settings = _settings(Path(path) if path is not None else CONFIG)
        if not settings:
            return "Local advice off"
        port, model, preset = settings
        if not preset:
            return "Local llama.cpp enabled · availability unverified"
        return "Qwen 35B enabled · " + (
            "local server listening" if _peer(port) else "local server unavailable"
        )
    except (OSError, ValueError, RecursionError):
        return "Local advice unavailable · check configuration"


def _validate(config):
    if not isinstance(config, dict):
        raise ValueError
    if config.get("enabled") is not True:
        return None
    if "preset" in config:
        if config != default_config() or type(config["port"]) is not int:
            raise ValueError
        return config["port"], config["model"], True
    if set(config) != {"enabled", "backend", "port", "model"} or config["backend"] != "llama.cpp":
        raise ValueError
    port, model = config["port"], config["model"]
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError
    if not isinstance(model, str) or not re.fullmatch(
        r"[A-Za-z0-9_][A-Za-z0-9_.:+-]{0,127}", model
    ):
        raise ValueError
    return port, model, False


def _settings(path):
    try:
        return _validate(json.loads(_private(path, 4096)))
    except FileNotFoundError:
        return None


def _store(path, config):
    _validate(config)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            f.write(json.dumps(config).encode())
            f.flush()
            os.fsync(f.fileno())
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def health(check_disabled=False, path=None):
    """Inspect the configured launcher and listener without opening a connection.
    Must run on a worker. A listener is not evidence that weights are loaded.
    """
    try:
        settings = _settings(Path(path) if path is not None else CONFIG)
        if not settings and not check_disabled:
            return "disabled", "Local advice off"
        if settings and not settings[2]:
            return "unknown", "Local llama.cpp enabled · availability unverified"
        port = settings[0] if settings else default_config()["port"]
        listening = _peer(port)
        prefix = "Qwen 35B enabled · " if settings else "Qwen 35B preset found · advice off · "
        return (
            "listening" if listening else "unavailable",
            prefix + ("local server listening" if listening else "local server unavailable"),
        )
    except (OSError, ValueError, RecursionError):
        return "unavailable", "Local advice unavailable · check configuration"


def usage(reply):
    """Optional provider counters. Never infer decode speed from round-trip time."""
    out = {}
    counters = reply.get("usage")
    if isinstance(counters, dict):
        for source, name in [
            ("prompt_tokens", "promptTokens"),
            ("completion_tokens", "completionTokens"),
            ("total_tokens", "totalTokens"),
        ]:
            n = counters.get(source)
            if type(n) is int and 0 <= n <= 10**9:
                out[name] = n
        if "promptTokens" in out and "completionTokens" in out:
            total = out["promptTokens"] + out["completionTokens"]
            if out.get("totalTokens", total) != total:
                out.clear()
            else:
                out["totalTokens"] = total
    timings = reply.get("timings")
    if isinstance(timings, dict):
        phases = {}
        for source, key in (
            ("queue_ms", "queueMs"), ("prompt_ms", "prefillMs"),
            ("predicted_ms", "decodeMs"), ("time_to_first_token_ms", "firstTokenMs"),
        ):
            value = timings.get(source)
            if type(value) in (int, float) and 0 <= value <= 10**9:
                phases[key] = value
        if phases:
            out["phases"] = phases
        speed = timings.get("predicted_per_second")
        count = timings.get("predicted_n")
        ms = timings.get("predicted_ms")
        if (
            speed is None
            and type(count) is int
            and 0 < count <= 10**9
            and type(ms) in (float, int)
            and 0 < ms <= 10**9
        ):
            speed = count * 1000 / ms
        if type(speed) in (float, int) and 0 < speed <= 10**7 and math.isfinite(speed):
            out["tps"] = speed
    return out


def _request(port, model, preset, incident, resident=False):
    if resident and not preset:
        raise ValueError
    deadline = 45.0 if preset else TIMEOUT
    guide = {
        "integrity": "Integrity means file baseline or journal verification. Refer to Downloads and comparing SHA-256 with a trusted original. Do not speculate about hardware.",
        "cpu": "Refer to the processor load history and process ranking. Utilization cannot identify an attacker.",
        "disk": "Compare local free bytes to the configured reserve in Storage. Do not suggest deletion.",
        "thermal": "Refer to the reported thermal pressure. No invented temperature measurements.",
        "battery": "Check actual power input, charge direction and battery flow.",
    }.get(incident["kind"], "")
    payload = json.dumps(
        dict(
            model=model,
            stream=False,
            temperature=0,
            max_tokens=96,
            messages=[
                dict(role="system", content=PROMPT + " " + guide),
                dict(role="user", content=json.dumps(incident)),
            ],
        )
    )
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(deadline)

        # A socket timeout alone permits an indefinitely slow trickle of bytes.
        def expire():
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        timer = threading.Timer(deadline, expire)
        timer.daemon = True
        conn = transport_events.LocalConnection("127.0.0.1", port, timeout=deadline)
        try:
            timer.start()
            conn.dial(sock)
            headers = {"Content-Type": "application/json", "Connection": "close"}
            if preset:
                headers["Authorization"] = _authorization(sock, port, resident)
            conn.request("POST", "/v1/chat/completions", payload, headers)
            with conn.getresponse() as response:
                if (
                    response.status != 200
                    or response.headers.get_content_type() != "application/json"
                ):
                    raise ValueError
                raw = response.read(MAX_REPLY + 1)
                if len(raw) > MAX_REPLY:
                    raise ValueError
        finally:
            timer.cancel()
            conn.close()
    reply = json.loads(raw)
    choice = reply["choices"][0]
    message = choice["message"]
    if (
        choice.get("finish_reason") != "stop"
        or message.get("role") != "assistant"
        or message.get("tool_calls")
        or message.get("function_call")
    ):
        raise ValueError
    text = message["content"]
    if (
        not isinstance(text, str)
        or not 0 < len(text.strip()) <= 500
        or re.search(r"[<>`]|://", text)
    ):
        raise ValueError
    text = " ".join(text.split())
    if not text.isprintable():
        raise ValueError
    return text, usage(reply)


def advise(event, path=None, *, resident=False):
    """Return state, reason, display-only advice and any validated usage counters."""
    path = Path(path) if path is not None else CONFIG
    try:
        settings = _settings(path)
    except (OSError, ValueError, RecursionError):
        return _result("invalid", "Check the local llama.cpp configuration.")
    if not settings:
        return _result("disabled", "Local advice is off.")
    incident = payload(event)
    if incident is None:
        return _result("invalid", "An open warning or critical incident is required.")
    if not _busy.acquire(blocking=False):
        return _result("unavailable", "A local request is already pending.")
    try:
        text, counters = _request(*settings, incident, resident=resident)
        if _settings(path) != settings:
            return _result("disabled", "Local advice settings changed.")
        return dict(_result("ready", advice=text), **counters)
    except (
        OSError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        RecursionError,
        http.client.HTTPException,
    ):
        return _result("unavailable", "No usable response from local llama.cpp.")
    finally:
        _busy.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--enable", nargs=2, metavar=("PORT", "MODEL"))
    action.add_argument("--enable-default", action="store_true")
    action.add_argument("--disable", action="store_true")
    args = parser.parse_args()
    try:
        if args.enable:
            port, model = args.enable
            _store(
                args.config, dict(enabled=True, backend="llama.cpp", port=int(port), model=model)
            )
            result = _result("enabled", "Local advice enabled. Server availability unverified.")
        elif args.enable_default:
            result = enable_default(args.config)
        elif args.disable:
            result = disable(args.config)
        else:
            data = sys.stdin.buffer.read(8193)
            if len(data) > 8192:
                raise ValueError
            result = advise(json.loads(data), args.config)
    except (OSError, ValueError, RecursionError):
        result = _result(
            "invalid", "Check the event, port, local model alias or configuration path."
        )
    print(json.dumps(result))
    return 2 if result["state"] == "invalid" else 0


if __name__ == "__main__":
    sys.exit(main())
