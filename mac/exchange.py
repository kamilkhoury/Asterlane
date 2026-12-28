"""Optional paired capacity and fixed local recipes. No remote command strings."""

import sys
import os
import ssl
import socket
import subprocess
import ipaddress
import json
import time
import re
import threading
import hashlib
import sqlite3
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coordinated as gate


def context(c, server):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(c["ca"])
    ctx.load_cert_chain(c["cert"], c["key"])
    return ctx


def address(raw):
    ip = ipaddress.ip_address(raw)
    if not ip.is_private or ip.is_multicast or ip.is_unspecified:
        raise ValueError("Private address required")
    return str(ip)


def certificate(sock):
    return hashlib.sha256(sock.getpeercert(binary_form=True)).hexdigest()


def message(sock):
    with sock.makefile("rb") as f:
        line = f.readline(16385)
    if not line.endswith(b"\n") or len(line) > 16384:
        raise ValueError("Invalid frame")
    obj = json.loads(line)
    if not isinstance(obj, dict) or obj.get("v") != 1:
        raise ValueError("Incompatible protocol")
    return obj


def send(sock, obj):
    sock.sendall(json.dumps(dict(obj, v=1)).encode() + b"\n")


def call(c, name, request):
    peer = c["peers"][name]
    with socket.create_connection((address(peer["ip"]), peer["port"]), timeout=5) as raw:
        with context(c, False).wrap_socket(raw, server_hostname=peer["name"]) as sock:
            if certificate(sock) != peer["pin"]:
                raise ValueError("Peer mismatch")
            send(sock, request)
            return message(sock)


def revision(recipe):
    # Explicit catalog and input files. A digest mismatch prevents execution.
    cwd = Path(recipe["cwd"]).resolve(strict=True)
    argv = recipe["argv"]
    if (
        not Path(argv[0]).is_absolute()
        or not recipe.get("inputs")
        or recipe["kind"] not in gate.KINDS
    ):
        raise ValueError("Incomplete recipe")
    values = []
    for x in recipe["inputs"]:
        file = (cwd / x).resolve(strict=True)
        if not file.is_relative_to(cwd) or not file.is_file():
            raise ValueError("Invalid input")
        values.append([x, hashlib.sha256(file.read_bytes()).hexdigest()])
    return gate.digest([recipe["kind"], recipe["version"], argv[1:], values])


def db(root):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    d = sqlite3.connect(root / "exchange.sqlite", timeout=5, isolation_level=None)
    d.execute(
        "create table if not exists requests(id text primary key, recipe text, rev text, state text)"
    )
    d.execute("create table if not exists placement(id text primary key, target text)")
    return d


def authorized120(path, pin, name, recipe):
    if path is None:
        return False
    try:
        c = json.loads(path.read_text())
        return (pin is None or name in c["clients"][pin]) and c["recipes"][name] == recipe
    except (OSError, ValueError, KeyError, TypeError):
        return False


def run(root, req, recipe, path, pin):
    d = db(root)
    state = "Failed"
    try:
        # The worker itself holds the reservation for the full child lifetime.
        key = gate.digest(["recipe", req["recipe"], req["rev"]])
        rc = gate.wait(root, recipe["kind"], key, os.getpid(), "Paired recipe")
        if rc:
            state = "Duplicate"
        elif revision(recipe) != req["rev"]:
            state = "Inputs changed"
        elif not authorized120(path or root / "exchange.json", pin, req["recipe"], recipe):
            state = "Permission changed"
        else:
            d.execute("update requests set state='Running' where id=?", (req["id"],))
            import protection

            try:
                rc = protection.start(
                    root,
                    recipe["argv"],
                    cwd=recipe["cwd"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                ).wait()
            except PermissionError:
                state = "Launch blocked"
                return
            state = "Succeeded" if rc == 0 else "Exit " + str(rc)
    finally:
        d.execute("update requests set state=? where id=?", (state, req["id"]))
        d.close()


def handle(root, c, allow, req, path=None, pin=None):
    op = req["op"]
    if op == "capacity":
        q = gate.status(root, json.loads((root / "dispatch-health.json").read_text()))
        return dict(
            free=q["free"],
            used=q["used"],
            queued=len(q["rows"]) - sum(r[4] == "Running" for r in q["rows"]),
            recipes={k: revision(c["recipes"][k]) for k in allow},
        )
    key = req["id"]
    if (
        not isinstance(key, str)
        or not re.fullmatch("[a-zA-Z0-9_-]{8,80}", key)
        or req["recipe"] not in allow
    ):
        return dict(state="Denied")
    alias = key
    if pin:
        key = "peer:" + gate.digest([pin, key])
        req = dict(req, id=key)
    d = db(root)
    try:
        if pin and d.execute("select 1 from requests where id=?", (alias,)).fetchone():
            return dict(state="Review previous request")
        row = d.execute("select recipe,rev,state from requests where id=?", (key,)).fetchone()
        if row:
            return dict(state=row[2] if row[:2] == (req["recipe"], req["rev"]) else "Conflict")
        if op != "submit":
            return dict(state="Unknown")
        recipe = c["recipes"][req["recipe"]]
        if revision(recipe) != req["rev"]:
            return dict(state="Inputs changed")
        if (
            d.execute(
                "select count(*) from requests where state in ('Running','Queued')"
            ).fetchone()[0]
            >= 8
        ):
            return dict(state="Queue full")
        if not d.execute(
            "insert or ignore into requests values(?,?,?,'Queued')",
            (key, req["recipe"], req["rev"]),
        ).rowcount:
            return dict(state="Check status")
        threading.Thread(target=run, args=(root, req, recipe, path, pin), daemon=False).start()
        return dict(state="Queued")
    finally:
        d.close()


def serve(root, path, ready=None, stop=None):
    bind = json.loads(path.read_text())["listen"]
    with socket.socket(socket.AF_INET6 if ":" in bind[0] else socket.AF_INET) as server:
        server.bind((address(bind[0]), bind[1]))
        server.listen(5)
        server.settimeout(1)
        if ready:
            ready(server.getsockname()[1])
        while stop is None or not stop.is_set():
            try:
                raw, _ = server.accept()
            except socket.timeout:
                continue
            with raw:
                try:
                    c = json.loads(path.read_text())
                    raw.settimeout(5)
                    with context(c, True).wrap_socket(raw, server_side=True) as sock:
                        pin = certificate(sock)
                        if pin not in c["clients"]:
                            continue
                        req = message(sock)
                        if req.get("op") == "downloads":
                            import downloads85

                            pins = c.get("shareDownloadsWith", [])
                            view = (
                                downloads85.read(root / "downloads-summary.json", 12000)
                                if isinstance(pins, list) and pin in pins
                                else None
                            )
                            if isinstance(view, dict):
                                fields = (
                                    "ts",
                                    "host",
                                    "route",
                                    "ip",
                                    "network",
                                    "gateway",
                                    "rx",
                                    "count",
                                    "partialCount",
                                    "problems",
                                    "apps",
                                    "items",
                                    "mirrorTime",
                                    "activeRefs113",
                                )
                                if c.get("shareDownloadNames") is True and pin in c.get(
                                    "shareNamesWith", []
                                ):
                                    fields += ("partials",)
                                view = {k: view[k] for k in fields if k in view}
                            else:
                                view = None
                            send(sock, dict(summary=view))
                        else:
                            send(sock, handle(root, c, c["clients"][pin], req, path, pin))
                except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                    continue


def poll(root, c):
    rows = []
    for name in c["peers"]:
        try:
            v = call(c, name, dict(op="capacity"))
            rows.append([name, "Authenticated", int(v["free"]), int(v["used"]), int(v["queued"])])
        except Exception:
            rows.append([name, "Unavailable", None, None, None])
    gate.save(root / "peer-view.json", dict(ts=time.time(), rows=rows))
    snapshots = []
    for name, peer in c["peers"].items():
        if peer.get("watchDownloads") is not True:
            continue
        try:
            data = call(c, name, dict(op="downloads")).get("summary")
            if not isinstance(data, dict):
                data = None
        except Exception:
            data = None
        snapshots.append(
            dict(
                name=name,
                received120=time.time(),
                identity120=gate.digest(["pair", peer.get("pin")]),
                ip=peer.get("ip"),
                view=data,
            )
        )
    gate.save(root / "download-peers.json", dict(ts=time.time(), rows=snapshots))


def place(root, c, key, task, op):
    rev = revision(c["recipes"][task])
    d = db(root)
    try:
        prior = d.execute("select target from placement where id=?", (key,)).fetchone()
        if not prior:
            if op != "submit":
                return dict(state="Unknown")
            choices = {"local": handle(root, c, [task], dict(op="capacity"))["free"]}
            for name in c.get("peers", {}):
                try:
                    v = call(c, name, dict(op="capacity"))
                    if v["recipes"].get(task) == rev:
                        choices[name] = int(v["free"])
                except Exception:
                    continue
            chosen = max(choices, key=choices.get)
            record = (
                "local" if chosen == "local" else json.dumps([chosen, c["peers"][chosen]["pin"]])
            )
            d.execute("insert or ignore into placement values(?,?)", (key, record))
        target = d.execute("select target from placement where id=?", (key,)).fetchone()[0]
        if target != "local":
            try:
                target, expected = json.loads(target)
                if c["peers"][target]["pin"] != expected:
                    return dict(state="Pairing changed")
            except (KeyError, ValueError, TypeError):
                return dict(state="Review previous pairing")
        req = dict(op=op, id=key, recipe=task, rev=rev)
        answer = (
            handle(root, c, [task], req, root / "exchange.json")
            if target == "local"
            else call(c, target, req)
        )
        return dict(answer, target=target)
    finally:
        d.close()


if __name__ == "__main__":
    path = gate.ROOT / "exchange.json"
    if not path.exists():
        sys.exit("Coordination is off. See README for pairing.")
    op = sys.argv[1]
    if op == "serve":
        serve(gate.ROOT, path)
    elif op == "watch":
        while True:
            poll(gate.ROOT, json.loads(path.read_text()))
            time.sleep(15)
    elif op in ("submit", "status"):
        print(
            json.dumps(place(gate.ROOT, json.loads(path.read_text()), sys.argv[2], sys.argv[3], op))
        )
