import os, sys, tempfile, contextlib, json, io, zipfile, hashlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import packed as b, receive


def check():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        src = root / "src"
        dst = root / "dest"
        box = root / "stage"
        cache = root / "cache"
        for p in src, dst, box:
            p.mkdir()
        (box / "proof").write_text("test")
        (src / "dir").mkdir()
        for i in range(256):
            (src / "dir" / str(i)).write_text(str(i))
        (src / "link").symlink_to("dir/1")
        rows = [(str(p.relative_to(src)), b.fp(p)) for p in src.rglob("*")]
        old = b.COUNT
        b.COUNT = 130
        parts = list(b.batches(src, rows, cache, lambda p: None, lambda: None))
        b.COUNT = old
        assert len(parts) == 2
        for p, items in parts:
            (box / (p.name + ".part")).write_bytes(p.read_bytes()[:111])
            b.upload(p, box, lambda: None)
        req = dict(
            dest=str(dst),
            box=str(box),
            marker="proof",
            proof="test",
            archives=[p.stem for p, _ in parts],
        )

        def run():
            with contextlib.redirect_stdout(io.StringIO()) as out:
                receive.run(req)
            return [json.loads(x) for x in out.getvalue().splitlines()]

        def reject():
            try:
                run()
            except ValueError:
                return
            raise AssertionError("invalid job accepted")

        assert sum(x["counts"]["created"] for x in run()) == 256
        assert sum(x["counts"]["existing"] for x in run()) == 256
        req["verify"] = True
        (dst / "dir/1").unlink()
        assert sum(len(x["exceptions"]) for x in run()) == 1 and not (dst / "dir/1").exists()
        req["verify"] = False
        (dst / "dir/1").write_text("edited")
        assert (
            sum(len(x["exceptions"]) for x in run()) == 1
            and (dst / "dir/1").read_text() == "edited"
        )
        (dst / "dir").rename(dst / "orig")
        (dst / "dir").symlink_to(src)
        assert sum(len(x["exceptions"]) for x in run()) == 256
        assert (src / "1").exists() == False
        (box / "PAUSE").touch()
        reject()
        (box / "PAUSE").unlink()
        (box / "proof").write_text("wrong")
        reject()
        (box / "proof").write_text("test")
        (box / parts[0][0].name).write_bytes(b"broken")
        reject()
        with zipfile.ZipFile(box / "bad", "w") as z:
            z.writestr("../escape", "x")
        key = b.sha(box / "bad")
        (box / "bad").rename(box / (key + ".zip"))
        req["archives"] = [key]
        reject()
        assert not (root / "escape").exists()
        print(
            "PASS: batches, prefix resume, SHA-256, restart, edited target, link and traversal refusal, pause, share mismatch, corrupt archive"
        )


if __name__ == "__main__":
    check()
