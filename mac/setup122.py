"""Stage the existing, verified CPU-only Qwen session and Asterlane at next login.

python3 -B setup122.py               read-only preflight
python3 -B setup122.py --stage       opt in on a Mac with private launch settings
python3 -B setup122.py --rollback    remove only unchanged files from this setup

No launch, unload, logout, system-wide service, chmod, copied credentials or
changes to application preferences. A refusing preflight leaves the live
service alone. Other platforms may import the pure argument builder for tests.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import sys
import tempfile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from asterlane_core.permissions import private_bytes

SESSION = "local.asterlane.qwen.session64"
LOGIN = "local.asterlane.monitor.login"
RECEIPT = ".asterlane-login122.json"


def installation(home):
    """Resolve one user-owned direct launch definition without reading keys."""
    home = Path(home)
    fallback = home / "Asterlane", "local.asterlane.hermes.direct"
    folder = home / "Library/LaunchAgents"
    match = None
    try:
        if folder.resolve(strict=True) != folder:
            return fallback
        with os.scandir(folder) as entries:
            for index, entry in enumerate(entries):
                if index >= 512:
                    return fallback
                if not entry.name.endswith(".direct.plist"):
                    continue
                try:
                    path = Path(entry.path)
                    data = plistlib.loads(private_bytes(path, 65536))
                    label = data["Label"]
                    root = Path(data["WorkingDirectory"])
                    args = data["ProgramArguments"]
                    if (
                        root.parent != home
                        or root.name == ".."
                        or label != path.stem
                        or not re.fullmatch(r"[A-Za-z0-9_.-]{1,180}", label)
                        or not isinstance(args, list)
                        or not args
                        or args[0] != str(root / "AI/Weights/Qwen4-GGUF/llama-server")
                        or "--offline" not in args
                        or not all(isinstance(arg, str) for arg in args)
                    ):
                        continue
                    options = {
                        "--host": "127.0.0.1",
                        "--models-preset": str(root / "AI/Runtime/models.ini"),
                        "--api-key-file": str(root / "AI/Private/key"),
                    }
                    if any(
                        args.count(k) != 1 or args[args.index(k) + 1 : args.index(k) + 2] != [v]
                        for k, v in options.items()
                    ):
                        continue
                    owned(root, directory=True)
                    if match:
                        return fallback
                    match = root, label
                except (
                    OSError,
                    ValueError,
                    TypeError,
                    KeyError,
                    plistlib.InvalidFileException,
                    RuntimeError,
                    OverflowError,
                ):
                    continue
    except (OSError, RuntimeError):
        return fallback
    return match or fallback


def expected(home):
    root, _ = installation(home)
    ai = root / "AI"
    base = ai / "Weights/Qwen4-GGUF"
    return [
        str(base / "llama-server"),
        "--host",
        "127.0.0.1",
        "--port",
        "11439",
        "--api-key-file",
        str(ai / "Private/key"),
        "--model",
        str(base / "Qwen4-35B-A3B-Mix-33G.gguf"),
        "--alias",
        "qwen4-local:latest",
        "--offline",
        "--no-webui",
        "-ngl",
        "0",
        "--no-warmup",
        "-c",
        "4096",
        "-np",
        "1",
        "-t",
        "2",
        "-tb",
        "2",
        "--prio",
        "-1",
        "--cache-ram",
        "0",
        "--jinja",
        "--reasoning",
        "off",
        "--chat-template-kwargs",
        '{"enable_thinking":false}',
        "--sleep-idle-seconds",
        "300",
    ]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def owned(path, directory=False, private=False):
    st = path.lstat()
    require(
        (stat.S_ISDIR if directory else stat.S_ISREG)(st.st_mode)
        and path.resolve(strict=True) == path
        and st.st_uid == os.getuid()
        and not st.st_mode & (0o077 if private else 0o022),
        "Unsafe ownership, permissions or link at " + path.name,
    )
    return st


def command(*args):
    return subprocess.check_output(
        args, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True, timeout=10
    )


def verified(home):
    """Validate metadata, running launch definition and process argv. Never read the key."""
    home = Path(home)
    args = expected(home)
    root, legacy = installation(home)
    for path in (
        home,
        root,
        root / "AI",
        root / "AI/Weights",
        Path(args[0]).parent,
        Path(args[6]).parent,
        home / "Applications",
    ):
        owned(path, directory=True)
    require(owned(Path(args[0])).st_mode & stat.S_IXUSR, "Server executable unavailable")
    require(0 < owned(Path(args[6]), private=True).st_size <= 4096, "Missing or unsafe key file")
    require(owned(Path(args[8])).st_size > 0, "Missing model")
    app = home / "Applications/Asterlane.app"
    owned(app, directory=True)
    owned(app / "Contents/MacOS/Asterlane")
    command(
        "/usr/bin/codesign",
        "--verify",
        "--deep",
        "--strict",
        '-R=identifier "local.asterlane.monitor"',
        str(app),
    )
    domain = "gui/" + str(os.getuid())
    state = command("/bin/launchctl", "print", domain + "/" + SESSION)
    match = re.search(r"(?ms)^\s*arguments = \{\n(.*?)^\s*\}\s*$", state)
    pid = re.search(r"(?m)^\s*pid = ([1-9][0-9]*)$", state)
    require(
        pid
        and match
        and re.search(r"(?m)^\s*state = running$", state)
        and [x.strip() for x in match[1].splitlines() if x.strip()] == args,
        "Running session does not match the supported offline preset",
    )
    process = command("/bin/ps", "-ww", "-p", pid[1], "-o", "command=").strip()
    require(process == " ".join(args), "Process arguments differ from the login preset")
    overrides = command("/bin/launchctl", "print-disabled", domain)
    require(
        '"' + legacy + '" => disabled' in overrides, "Existing legacy launch service may conflict"
    )
    for label in (SESSION, LOGIN):
        require(
            '"' + label + '" => disabled' not in overrides,
            "A selected login item is disabled in macOS",
        )
    return args


def definitions(home):
    return {
        SESSION + ".plist": dict(
            Label=SESSION,
            ProgramArguments=expected(home),
            RunAtLoad=True,
            KeepAlive=True,
            ThrottleInterval=60,
            LimitLoadToSessionType="Aqua",
        ),
        LOGIN + ".plist": dict(
            Label=LOGIN,
            ProgramArguments=["/usr/bin/open", "-g", str(home / "Applications/Asterlane.app")],
            RunAtLoad=True,
            KeepAlive=False,
            LimitLoadToSessionType="Aqua",
        ),
    }


def directory(home):
    for path in (home, home / "Library", home / "Library/LaunchAgents"):
        owned(path, directory=True)
    return path


def install_file(path, raw):
    # Link, never overwrite, even when a competing installer creates the target.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        pending = Path(f.name)
        try:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            os.link(pending, path)
        finally:
            pending.unlink(missing_ok=True)


def matches(path, raw):
    st = owned(path, private=True)
    return st.st_nlink == 1 and st.st_size == len(raw) and path.read_bytes() == raw


def stage(home, action="dry-run"):
    require(action in ("dry-run", "stage", "rollback"), "Invalid action")
    if action != "rollback":
        verified(home)
    files = {name: plistlib.dumps(data) for name, data in definitions(home).items()}
    receipt = json.dumps(
        {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}, sort_keys=True
    ).encode()
    try:
        folder = directory(home)
    except (ValueError, OSError) as exc:
        if action == "dry-run":
            return dict(verified=True, canStage=False, reason=str(exc), changed=False)
        raise
    record = folder / RECEIPT
    if os.path.lexists(record):
        require(matches(record, receipt), "Unknown login receipt. Nothing changed.")
        for name, raw in files.items():
            p = folder / name
            if os.path.lexists(p):
                require(matches(p, raw), "Login item changed. Nothing removed.")
        if action == "rollback":
            for name in files:
                (folder / name).unlink(missing_ok=True)
            record.unlink()
            return dict(changed=True, staged=False)
        require(
            all((folder / k).exists() for k in files),
            "Incomplete staging. Roll back before retrying.",
        )
        return dict(changed=False, staged=True, verified=True)
    if action == "rollback":
        return dict(changed=False, staged=False)
    require(
        not any(os.path.lexists(folder / k) for k in files),
        "An existing login item would be overwritten",
    )
    if action == "dry-run":
        return dict(verified=True, canStage=True, changed=False)
    install_file(record, receipt)
    created = []
    try:
        for name, raw in files.items():
            target = folder / name
            install_file(target, raw)
            created.append((target, raw))
            require(matches(target, raw), "Login item verification failed")
    except Exception:
        for target, raw in created:
            if matches(target, raw):
                target.unlink()
        record.unlink()
        raise
    return dict(verified=True, changed=True, staged=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choices = parser.add_mutually_exclusive_group()
    for action in ("dry-run", "stage", "rollback"):
        choices.add_argument("--" + action, dest="action", action="store_const", const=action)
    args = parser.parse_args()
    try:
        require(
            sys.platform == "darwin" and os.getuid() != 0, "Needs an ordinary signed-in macOS user"
        )
        import pwd

        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        print(json.dumps(stage(home, args.action or "dry-run")))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(
            str(error)
            if isinstance(error, ValueError)
            else "Login setup unavailable. Check the session, app and files.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
