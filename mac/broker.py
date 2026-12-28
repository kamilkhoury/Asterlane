"""Bounded loopback chat queue. No prompt logging. No retransmission after dispatch."""

import os
import time
import json
import threading
import collections
import secrets
import http.server
import contextlib
import socket
import select
from statistics import mean
from diagnostics import GuardedLock
from asterlane_core import transport_events
from asterlane_core.transport_events import LocalConnection

G = 2**30


class Result:
    def __init__(self):
        self.closed = False
        self.reasons = {}
        self.seen = set()
        self.bad = False

    def consume(self, chunk, stream):
        if stream:
            if not chunk.startswith(b"data:"):
                return
            chunk = chunk[5:].strip()
            if chunk == b"[DONE]":
                self.closed = True
                return
        try:
            data = json.loads(chunk)
            if data.get("error") or self.closed:
                self.bad = True
            for i, item in enumerate(data.get("choices", [])):
                key = item.get("index", i)
                self.seen.add(key)
                if item.get("finish_reason"):
                    self.reasons[key] = item["finish_reason"]
        except Exception:
            self.bad = True

    def verdict(self, status, stream):
        if status != 200 or self.bad:
            return "Failed or malformed"
        if stream and not self.closed:
            return "Stream interrupted"
        if not self.seen or set(self.reasons) != self.seen:
            return "No final reason"
        if any(x == "length" for x in self.reasons.values()):
            return "Limit reached"
        if any(x in ("tool_calls", "function_call") for x in self.reasons.values()):
            return "Tool step pending"
        return (
            "Response finished"
            if all(x == "stop" for x in self.reasons.values())
            else "Unconfirmed finish"
        )


class Slots:
    def __init__(self, policy, maximum=1):
        self.lock = threading.Condition(GuardedLock("inference slots"))
        self.wait = []
        self.active = 0
        self.max = maximum
        self.policy = policy
        self.last = collections.deque(maxlen=100)
        self.closing = False
        self.handlers = 0
        self.finish = False
        self.lastUse = time.monotonic()

    def status(self):
        with self.lock:
            now = time.monotonic()

            def stat(lane):
                r = [x for x in self.last if x["lane"] == lane]

                def avg(key):
                    a = [x[key] for x in r if x[key] != None]
                    return round(mean(a), 2) if a else None

                return dict(
                    count=len(r),
                    failed=sum(x["status"] != 200 for x in r),
                    wait=avg("wait"),
                    first=avg("first"),
                    elapsed=avg("elapsed"),
                    tokens=sum(x["tokens"] or 0 for x in r),
                    known=sum(x["tokens"] != None for x in r),
                )

            return dict(
                active=self.active,
                handlers=self.handlers,
                finish=self.finish,
                maximum=self.max,
                waiting=[dict(lane=x[1], seconds=int(now - x[0])) for x in self.wait],
                stats={l: stat(l) for l in ["interactive", "background"]},
                recent=list(self.last)[:10],
                closing=self.closing,
            )

    @contextlib.contextmanager
    def take(self, lane, timeout=90, alive=lambda: True):
        req = (time.monotonic(), lane, secrets.token_hex(5))
        with self.lock:
            if self.closing or len(self.wait) >= 24:
                raise BufferError()
            self.wait.append(req)
            try:
                while True:
                    now = time.monotonic()
                    if now - req[0] >= timeout or not alive() or self.closing:
                        raise TimeoutError()
                    pol = self.policy()
                    limit = 0 if pol.get("block", True) else 1 if pol.get("busy") else self.max
                    if pol.get("planned", 0) > 0:
                        limit = min(limit, int((pol.get("budget") or 0) // pol["planned"]))
                    choices = [
                        q
                        for q in self.wait
                        if not (pol.get("backgroundHold") and q[1] == "background")
                    ]
                    if (
                        self.active < limit
                        and choices
                        and min(
                            choices, key=lambda q: (q[1] == "background" and now - q[0] < 45, q[0])
                        )
                        == req
                    ):
                        break
                    self.lock.wait(0.3)
                self.active += 1
            finally:
                self.wait.remove(req)
        r = dict(
            result="Interrupted",
            lane=lane,
            wait=round(now - req[0], 3),
            status=502,
            first=None,
            elapsed=None,
            tokens=None,
        )
        try:
            yield r
        finally:
            with self.lock:
                self.completed = getattr(self, "completed", 0) + 1
                if self.finish and r.get("result") != "Response finished":
                    self.uncertain = True
                r["elapsed"] = round(time.monotonic() - req[0], 3)
                self.lastUse = time.monotonic()
                self.last.appendleft(r)
                self.active -= 1
                self.lock.notify_all()


def read_policy(d):
    try:
        v = json.loads((d / "admission.json").read_bytes())
        if 0 <= time.time() - v["ts"] < 20:
            return v
    except Exception:
        pass
    return {"block": True}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(12)

    def alive(self):
        return not select.select([self.connection], [], [], 0)[0] or bool(
            self.connection.recv(1, socket.MSG_PEEK)
        )

    def short(self, status):
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        self.request_model(False)

    def do_POST(self):
        self.request_model(True)

    def request_model(self, post):
        server = self.server
        key = self.headers.get("Authorization", "").encode()
        lane = None
        for name, secret in server.tokens.items():
            if secrets.compare_digest(key, b"Bearer " + secret):
                lane = name
        if not lane:
            return self.short(401)
        if self.path != ("/v1/chat/completions" if post else "/v1/models"):
            return self.short(404)
        data = None
        if post:
            try:
                n = int(self.headers["Content-Length"])
                if not 0 < n <= 8 * 1024 * 1024:
                    return self.short(413)
                data = self.rfile.read(n)
                payload = json.loads(data)
                if not isinstance(payload["messages"], list) or not isinstance(
                    payload["model"], str
                ):
                    raise ValueError()
            except Exception:
                return self.short(400)
        sent = False
        try:
            with (
                server.slots.take(lane, server.deadline, self.alive)
                if post
                else contextlib.nullcontext({})
            ) as r:
                start = time.monotonic()
                c = LocalConnection("127.0.0.1", server.backend, timeout=240)
                try:
                    c.request(
                        "POST" if post else "GET",
                        self.path,
                        data,
                        {
                            "Content-Type": "application/json",
                            "Authorization": b"Bearer " + server.tokens["interactive"],
                        },
                    )
                    response = c.getresponse()
                    r["status"] = response.status
                    stream = "text/event-stream" in response.getheader("Content-Type", "")
                    self.send_response(response.status)
                    self.send_header(
                        "Content-Type", "text/event-stream" if stream else "application/json"
                    )
                    self.send_header("Connection", "close")
                    self.end_headers()
                    sent = True
                    result = Result()
                    while True:
                        buf = response.readline(2**20) if stream else response.read(16 * 2**20)
                        if not buf:
                            break
                        if post:
                            result.consume(buf, stream)
                            try:
                                obj = json.loads(
                                    buf[5:] if stream and buf.startswith(b"data:") else buf
                                )
                                if type((obj.get("usage") or {}).get("completion_tokens")) is int:
                                    r["tokens"] = obj["usage"]["completion_tokens"]
                                if (
                                    stream
                                    and r["first"] == None
                                    and obj["choices"][0].get("delta", {}).get("content")
                                ):
                                    r["first"] = round(time.monotonic() - start + r["wait"], 3)
                            except Exception:
                                pass
                        self.wfile.write(buf)
                        self.wfile.flush()
                        if not stream:
                            break
                    if post:
                        r["result"] = (
                            result.verdict(r["status"], stream)
                            if not response.length
                            else "Short body"
                        )
                except Exception:
                    r["status"] = 502
                    raise
                finally:
                    c.close()
        except BufferError:
            self.short(429)
        except Exception as e:
            if not sent:
                self.short(503 if isinstance(e, TimeoutError) else 502)


class LocalServer(http.server.ThreadingHTTPServer):
    def handle_error(self, *a):
        pass

    def process_request(self, request, address):
        with self.slots.lock:
            if self.slots.closing:
                return self.shutdown_request(request)
            self.slots.handlers += 1
        try:
            super().process_request(request, address)
        except Exception:
            with self.slots.lock:
                self.slots.handlers -= 1
            raise

    def finish_request(self, request, address):
        observation = transport_events.connected(request, "Local inference", accepted=True)
        try:
            super().finish_request(request, address)
        finally:
            observation.finish(request)

    def process_request_thread(self, *args):
        try:
            super().process_request_thread(*args)
        finally:
            with self.slots.lock:
                self.slots.handlers -= 1
                self.slots.lastUse = time.monotonic()


def make(backend, port, key, background, policy, maximum=1):
    if not key or not background or key == background or backend == port:
        raise ValueError()
    server = LocalServer(("127.0.0.1", port), Handler)
    server.backend = backend
    server.tokens = {"interactive": key, "background": background}
    server.slots = Slots(policy, maximum)
    server.deadline = 90
    return server


class Service:
    def __init__(self, d, root):
        self.d = d
        self.root = root
        self.server = None
        self.message = "Off"
        self.lock = GuardedLock("router service")

    def run(self, on):
        with self.lock:
            if on and not self.server:
                try:
                    key = (self.root / "AI/Private/key").read_bytes().strip()
                    path = self.d / "background.key"
                    if not path.exists():
                        with path.open("x") as f:
                            f.write(secrets.token_hex(32))
                    self.server = make(
                        int(os.environ.get("ASTERLANE_PORT", "11439")),
                        11449,
                        key,
                        path.read_bytes().strip(),
                        lambda: read_policy(self.d),
                        2,
                    )
                    threading.Thread(target=self.server.serve_forever, daemon=True).start()
                    self.message = "Listening"
                except Exception:
                    self.message = "Unavailable · check local key and port"
            elif not on and self.server:
                srv = self.server
                with srv.slots.lock:
                    if srv.slots.handlers or srv.slots.active or srv.slots.wait:
                        self.message = "Busy · finish requests before stopping"
                        return
                    srv.slots.closing = True
                srv.shutdown()
                srv.server_close()
                self.server = None
                self.message = "Off"

    def finish_mode(self, enable):
        with self.lock:
            if not self.server:
                return
            slots = self.server.slots
            with slots.lock:
                slots.finish = enable
                slots.lastUse = time.monotonic()
                slots.armCount = getattr(slots, "completed", 0)
                slots.uncertain = False
                self.message = "Waiting for a finished response" if enable else "Listening"

    def retire(self, now=None):
        with self.lock:
            srv = self.server
            if not srv:
                return
            slots = srv.slots
            with slots.lock:
                if (
                    not slots.finish
                    or slots.closing
                    or slots.active
                    or slots.wait
                    or slots.handlers
                ):
                    return
                if getattr(slots, "uncertain", False):
                    self.message = "Kept open · incomplete or multi-step response"
                    return
                if not slots.last or getattr(slots, "completed", 0) <= slots.armCount:
                    return
                if (time.monotonic() if now == None else now) - slots.lastUse < 60:
                    return
                slots.closing = True
            srv.shutdown()
            srv.server_close()
            self.server = None
            self.message = "Queue closed after confirmed response"

    def status(self):
        with self.lock:
            return dict(
                message=self.message,
                online=bool(self.server),
                **(self.server.slots.status() if self.server else {}),
            )


class Advisor:
    def __init__(self, service):
        self.service = service
        self.reply = None
        self.busy = False

    def ask(self, raw, s):
        q = json.loads(raw)
        key = str(q["id"])[:30]
        if self.busy or not self.service.server:
            self.reply = {"id": key, "text": "Local queue busy or offline. Use Check readings."}
            return
        self.busy = True
        summary = {
            k: s.get(k)
            for k in (
                "cpu",
                "gpu",
                "ram",
                "pressure",
                "thermal",
                "swap",
                "wait",
                "liveRate",
                "local",
            )
        }
        summary["power"] = {
            k: s.get("power", {}).get(k) for k in ("ac", "net", "load", "input", "level")
        }
        summary["stage"] = s.get("continuity", {}).get("stage")
        model = s.get("ai", {}).get("model") or "qwen4-local:latest"
        token = self.service.server.tokens["interactive"]

        def infer():
            c = LocalConnection("127.0.0.1", 11449, timeout=150)
            try:
                payload = dict(
                    model=model,
                    messages=[
                        dict(
                            role="system",
                            content="Answer only as a read-only diagnostics assistant. No tools. Use these measurements only. Storage and memory are bytes, power in watts, wait in seconds. Be concise. "
                            + json.dumps(summary),
                        ),
                        dict(role="user", content=str(q["text"])[:400]),
                    ],
                    max_tokens=400,
                )
                c.request(
                    "POST",
                    "/v1/chat/completions",
                    json.dumps(payload),
                    {"Authorization": b"Bearer " + token, "Content-Type": "application/json"},
                )
                res = c.getresponse()
                text = json.loads(res.read())["choices"][0]["message"]["content"]
                if not text:
                    raise ValueError()
                self.reply = dict(id=key, text="Local model · " + text[:2500])
            except Exception:
                self.reply = dict(
                    id=key,
                    text="Model did not return an answer. Check the queue or use Check readings.",
                )
            finally:
                c.close()
                self.busy = False

        threading.Thread(target=infer, daemon=True).start()
