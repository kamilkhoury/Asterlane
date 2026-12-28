"""Reproduce local model-card shortcuts without executing publisher code or HTML."""
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import time
from urllib.parse import quote


# Model Library 1.1.1 and 1.1.2, sorted by release path. Unknown publishers require review.
FILES = ("assets.json build.py capture.py capture.zsh catalog.py destinations.sha256 events.py "
         "generic.py intake.py journal.py profiles.py publish.py receipts.py runner.py safeio.py "
         "style.css sync.py terminal.py ui.js").split()
RELEASE = "149ddbc72e53cd5678561faa84245e82b8d1e049b11fb93f6751c8fbb6803b1d"
PUBLISHERS = {RELEASE, "9417cd81bd3d1ba68e24a72b7d3de4b2233f771b631903f96fefafdb019e3c1a"}
ROOT = "Drive 1/"
MAX_CARDS = 128


def _card(key):
    leaf = key[len(ROOT):]
    return key.startswith(ROOT) and "/" not in leaf and (
        leaf == "00 Model Cards.html" or leaf.endswith(" — Model Card.html")
    )


def observe_card(book, key, row):
    """Rebuild authority solely from preceding signed decisions during replay."""
    if not _card(key):
        return
    if not hasattr(book, "card_approvals"):
        book.card_approvals = {}
    trusted = book.card_approvals
    review = row.get("review105")
    action = review.get("action") if isinstance(review, dict) else None
    proof = row.get("card124")
    identity = row.get("observedMeta")
    if row.get("state") != "Changed" or not isinstance(identity, list) or len(identity) != 7:
        trusted.pop(key, None)
        return
    candidate = (row.get("hash"), row.get("observed"), identity[:6])
    previous = book.rows.get(key, {})
    if (action == "acknowledge" and previous.get("card124") == proof
            and previous.get("review105") != review and isinstance(proof, dict)
            and proof.get("publisher") in PUBLISHERS
            and proof.get("shortcut") == row.get("observed") and proof.get("page")
            and len(trusted) < MAX_CARDS):
        trusted[key] = (candidate, proof["page"], identity[6])
    elif (action == "reopen" or trusted.get(key, (None,))[0] != candidate
          or (isinstance(proof, dict) and proof.get("page") != trusted[key][1])):
        trusted.pop(key, None)


def card_counts(monitor):
    return getattr(monitor, "_card_counts", None)


def _digest(raw):
    return sha256(raw).hexdigest()


def _require(ok):
    if not ok:
        raise ValueError("Unconfirmed model-card evidence")


def _identity(st):
    return [st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_mode, st.st_uid, st.st_gid, st.st_ino]


def _read(path, limit, private=True):
    st = path.lstat()
    _require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size <= limit)
    if private:
        _require(st.st_uid == os.getuid() and not st.st_mode & 0o077)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        _require(_identity(st) == _identity(os.fstat(f.fileno())))
        data = f.read(limit + 1)
        _require(len(data) == st.st_size and _identity(st) == _identity(os.fstat(f.fileno())))
    _require(_identity(st) == _identity(path.lstat()))
    return data, _identity(st)


def _outputs(inventory):
    routes = {"00 Model Cards.html": "00 Model Cards.html"}
    for item in inventory["models"].values():
        if item["drive"] != 1:
            continue
        key = item["key"]
        # Publisher truncation for unusually long model names needs separate review.
        if len(key.encode()) > 208:
            continue
        title, edition = ((key, item["id"][1:9]) if item.get("generic")
                          else (item["title"], item["edition"]))
        leaf = key + " — Model Card.html"
        _require(leaf not in routes and all(isinstance(v, str) and v.isprintable()
                 and v and "/" not in v and "\\" not in v for v in (key, title, edition)))
        routes[leaf] = "Model Cards/" + title + " — " + edition + ".html"
    return routes


def _pointer(target):
    url = quote("../" + target, safe="/-._~")
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Model library</title>\n'
            '<meta name="referrer" content="no-referrer"><meta http-equiv="refresh" content="0;url='
            + url + '">\n<a href="' + url + '">Open the current model card</a></html>').encode()


def _source(library):
    state, service = library / "state", library / "service"
    for path in (library, state, service):
        st = path.lstat()
        _require(stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() and not st.st_mode & 0o077
                 and path.resolve() == path)
    _require(not (state / "Drive1.pending").exists())
    code = "".join(_digest(_read(service / f, 512 * 1024)[0]) for f in FILES)
    publisher = _digest(code.encode())
    _require(publisher in PUBLISHERS)
    raw, _ = _read(state / "inventory.json", 8 * 1024**2)
    out, _ = _read(state / "Drive1.json", 512 * 1024)
    metadata, _ = _read(state / "Drive1.stats.json", 512 * 1024)
    return publisher, _outputs(json.loads(raw)), json.loads(out), json.loads(metadata), _digest(raw), _digest(out)


def _observed(path, limit, cache, remaining):
    st = path.lstat()
    identity = _identity(st)
    _require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size <= limit)
    previous = cache.get(path)
    stamp = (st.st_dev, identity)
    if previous and previous[0] == stamp:
        return previous[1], identity
    data, checked = _read(path, min(limit, remaining[0]), False)
    remaining[0] -= len(data)
    _require(identity == checked)
    digest = _digest(data)
    if len(cache) >= 2 * MAX_CARDS:
        cache.clear()
    cache[path] = stamp, digest
    return digest, checked


def _match(root, key, row, source, remaining, cache):
    publisher, routes, hashes, stamps, inventory, manifest = source
    leaf = key[len(ROOT):]
    name = routes[leaf]
    ref = root.parent / name
    _require(ref.parent.resolve() == ref.parent)
    # An initial proof or file-ID renewal always verifies bytes on both sides.
    if not row.get("card124"):
        cache.pop(root / leaf, None)
        cache.pop(ref, None)
    shortcut, identity = _observed(root / leaf, 4096, cache, remaining)
    out = "Drive1/AI/Weights/" + leaf
    target = "Drive1/AI/" + name
    _require(identity == row["observedMeta"] and shortcut == _digest(_pointer(name))
             and hashes[out] == row["observed"] == shortcut
             and stamps[out] == [identity[1], identity[0]])
    card, info = _observed(ref, 2 * 1024**2, cache, remaining)
    _require(hashes[target] == card and stamps[target] == [info[1], info[0]])
    return dict(publisher=publisher, shortcut=row["observed"], page=hashes[target],
                inventory=inventory, manifest=manifest, checked=int(time.time()),
                summary="Publication matched at review · page SHA-256 " + hashes[target])


def _inspect(root, library, rows, stop, cache):
    """Read bounded evidence off the journal lock. Never take the publisher's lock."""
    _require(root.name == "Weights" and root.resolve() == root and len(rows) <= MAX_CARDS)
    source = _source(library)
    remaining = [12 * 1024**2]
    matched = {}
    for key, row in rows.items():
        if stop.is_set():
            raise InterruptedError
        try:
            matched[key] = _match(root, key, row, source, remaining, cache)
        except (ValueError, OSError, KeyError, TypeError):
            continue
    state = library / "state"
    _require(not (state / "Drive1.pending").exists()
             and _digest(_read(state / "Drive1.json", 512 * 1024)[0]) == source[-1]
             and _digest(_read(state / "inventory.json", 8 * 1024**2)[0]) == source[-2])
    return matched


def _rows(book):
    return {k: r for k, r in book.rows.items() if r["state"] == "Changed" and _card(k)}


def _publish(monitor, rows, matched):
    # The signed observation is historical provenance. Only a human-confirmed
    # publication can authorize its own exact re-observation following ID churn.
    book = monitor.book
    if rows != _rows(book) or monitor.fail or monitor.stop.is_set():
        monitor._card_counts = None
        return
    updates = {}
    for key, proof in matched.items():
        row = rows[key]
        old = row.get("card124", {})
        if row.get("review105"):
            continue
        if all(old.get(k) == proof[k] for k in ("shortcut", "page", "publisher")):
            continue
        add = dict(row, card124=proof)
        prior = getattr(book, "card_approvals", {}).get(key)
        wanted = ((row["hash"], row["observed"], row["observedMeta"][:6]), proof["page"])
        if prior and prior[:2] == wanted and row["observedMeta"][6] != prior[2]:
            add["review105"] = dict(action="generated", at=proof["checked"], prior=proof["shortcut"])
        updates[key] = add
    if updates:
        monitor.commit(updates)
    decisions = [r.get("review105", {}).get("action") for r in _rows(book).values()]
    monitor._card_counts = dict(at=int(time.time()), candidates=len(rows), matched=len(matched),
                                automatic=decisions.count("generated"),
                                pending=sum(d in (None, "reopen") for d in decisions))


def reconcile_cards(monitor, cache):
    base = Path.home() / "Library/Application Support"
    if (monitor.d != base / "Asterlane" or monitor.low or not monitor.drive
            or not monitor.drive.is_mount() or monitor.fail):
        monitor._card_counts = None
        return
    root = monitor.drive / "AI/Weights"
    if monitor.roots.get("Drive 1") != root:
        monitor._card_counts = None
        return
    with monitor.lock:
        rows = _rows(monitor.book)
    start = time.monotonic()
    matched = _inspect(root, base / "Model Library", rows, monitor.stop,
                       cache.setdefault("cards124", {}))
    if time.monotonic() - start < 15 and monitor.drive.is_mount():
        with monitor.lock:
            _publish(monitor, rows, matched)
    else:
        monitor._card_counts = None
