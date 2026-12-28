"""Launch a single chosen command, never edit persistent tool preferences."""

import os, sys, time
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
from bandwidth107 import Client

tools = "brew curl npm pnpm git pip pip3 uv wget aria2c rsync scp sftp cargo".split()


def main(args):
    if not args or args[0] not in tools + ["download", "transfer"]:
        print(
            "Asterlane.command download HTTPS_URL SHA256 NEW_FILE\nAsterlane.command transfer start SOURCE DESTINATION\nAsterlane.command TOOL [arguments] · "
            + " ".join(tools)
        )
        return
    tool, *args = args
    if tool in ("transfer", "download"):
        os.execv(sys.executable, [sys.executable, "-IB", str(here / (tool + ".py")), *args])
    c = Client("http")
    for i in range(16):
        policy = c.config()
        if i == 15 or policy.get("reason") not in (
            "SSH traffic protected",
            "Resource pressure",
            "Slow destination writes",
        ):
            break
        if not i:
            print("Asterlane · delaying launch for up to 15 seconds", file=sys.stderr)
        time.sleep(1)
    if policy:
        n = str(c.limit(3))
        if (
            tool in ("scp", "sftp")
            and args
            and not any(a.startswith(("-F", "-D", "-S", "-o")) for a in args)
        ):
            import adaptive112 as ar

            _, deadline = ar.limits(protected=ar.protected(c))
            args = [
                "-o",
                "ServerAliveInterval=" + str(max(8, deadline // 3)),
                "-o",
                "ServerAliveCountMax=3",
                *args,
            ]
        env = {
            "brew": "HOMEBREW_DOWNLOAD_CONCURRENCY",
            "npm": "npm_config_maxsockets",
            "pnpm": "npm_config_network_concurrency",
            "uv": "UV_CONCURRENT_DOWNLOADS",
        }.get(tool)
        if env:
            os.environ.setdefault(env, n)
        # Only built-in retry policies. Never repeat a whole command.
        import adaptive112 as ar

        _, timeout = ar.limits(protected=ar.protected(c))
        settings = {
            "pip": {"PIP_RETRIES": "5", "PIP_TIMEOUT": str(timeout)},
            "uv": {"UV_HTTP_RETRIES": "5", "UV_HTTP_TIMEOUT": str(timeout)},
            "npm": {
                "npm_config_fetch_retries": "4",
                "npm_config_fetch_timeout": str(timeout * 1000),
            },
            "pnpm": {"npm_config_fetch_retries": "4"},
            "cargo": {"CARGO_NET_RETRY": "4"},
            "brew": {"HOMEBREW_CURL_RETRIES": "4"},
        }
        for key, value in settings.get("pip" if tool == "pip3" else tool, {}).items():
            os.environ.setdefault(key, value)
        if tool == "curl" and len(args) == 1 and args[0].startswith("https://"):
            args = ["--connect-timeout", str(timeout), *args]
        if tool == "wget" and len(args) == 1 and args[0].startswith("https://"):
            args = ["--read-timeout=" + str(timeout), "--tries=5", *args]
        if tool == "aria2c" and len(args) == 1 and args[0].startswith("https://"):
            args = ["--timeout=" + str(timeout), "--max-tries=5", *args]
        if tool == "git":
            args = ["-c", "http.maxRequests=" + n, "-c", "lfs.concurrenttransfers=" + n, *args]
        if (
            tool == "curl"
            and ("--parallel" in args or "-Z" in args)
            and not any(x.startswith("--parallel-max") for x in args)
        ):
            args = ["--parallel-max", n, *args]
    os.execvp(tool, [tool, *args])


if __name__ == "__main__":
    main(sys.argv[1:])
