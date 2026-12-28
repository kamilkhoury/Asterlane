"""Local acquisition hashes are expectations only. The signed journal owns current evidence."""

from datetime import datetime
import json
import os
import re
import stat
import unicodedata
from pathlib import Path

FOLDERS = {
    "GLM53": {
        "zai-org/GLM-5.3": "GLM-5.3",
        "MoonMath-ai/GLM-5.3-Uncensored-FP8": "GLM-5.3-Uncensored-FP8-MoonMath",
    },
    "DS1214": {"deepseek-ai/DeepSeek-V4.1-Flash-1214": "DeepSeek-V4.1-Flash-1214"},
}
LIMIT = 2 * 1024 * 1024


def require(ok):
    if not ok:
        raise ValueError("Incomplete or ambiguous acquisition evidence")


def unique(items):
    result = dict(items)
    require(len(result) == len(items))
    return result


def check_owner(st):
    require(st.st_uid == os.getuid() and not st.st_mode & 0o022)


def read(directory, name, *, private=False):
    fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        st = os.fstat(fd)
        check_owner(st)
        if private:
            require(stat.S_IMODE(st.st_mode) == 0o600)
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size <= LIMIT)
        data = stream.read(LIMIT + 1)
        after = os.fstat(fd)
        require(len(data) == st.st_size and after.st_ctime_ns == st.st_ctime_ns)
        return json.loads(data, object_pairs_hook=unique)


def verified(value):
    # Older downloaders record a timestamp instead of a boolean.
    if value is True:
        return True
    if not isinstance(value, str) or "T" not in value or len(value) > 48:
        return False
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def expected(manifest, status, folders):
    require(isinstance(manifest, list) and 0 < len(manifest) <= len(folders))
    require(status["status"] == "Verified" and status["problems"] == {} and status["partialBytes"] == 0)
    repos = unique([(r["id"], r) for r in manifest])
    require(set(repos) == set(status["files"]) == set(status["shards"]))
    result = {}
    total = count = 0
    for name, repo in repos.items():
        folder = folders[name]
        require(re.fullmatch("[a-f0-9]{40}", repo["sha"]))
        records = status["files"][name]
        items = unique([(x["rfilename"], x) for x in repo["siblings"]])
        require(items and set(items) == set(records))
        require(sum(k.endswith(".safetensors") for k in items) == status["shards"][name])
        seen = set()
        for path, item in items.items():
            key = unicodedata.normalize("NFC", path).casefold()
            require(key not in seen and path.isprintable() and len(path) <= 1024)
            require(not set(path.split("/")).intersection({"", ".", ".."}) and "\\" not in path)
            seen.add(key)
            size = item["size"]
            require(type(size) is int and 0 <= size < 2**63 and type(records[path]["size"]) is int
                    and records[path]["size"] == size and verified(records[path].get("verified", True)))
            count += 1
            total += size
            lfs = item.get("lfs")
            digest = lfs["sha256"] if lfs else item["blobId"]
            require(records[path]["hash"] == digest)
            if lfs:
                require(lfs["size"] == size and re.fullmatch("[0-9a-f]{64}", digest))
                result[f"Drive 1/{folder}/{path}"] = (size, digest)
            else:
                # Git object IDs include a header and are not raw file hashes.
                require(re.fullmatch("[0-9a-f]{40}", digest))
    require(count == status["verifiedFiles"] and total == status["verifiedBytes"] == status["totalBytes"])
    return result


class Catalog(dict):
    """Receipt lookup plus bounded status. No private paths enter the renderer."""
    def __init__(self):
        super().__init__()
        self.providers = {}


def mappings(base):
    from .verification_scope import profile
    extra = profile(base / "Asterlane").get("providers", [])
    require(type(extra) is list and len(extra) <= 24)
    used = {v.casefold() for group in FOLDERS.values() for v in group.values()}
    services = set()
    for row in extra:
        require(set(row) == {"directory", "repository", "revision", "folder"})
        folder = row["folder"]
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ +()-]{0,95}", folder)
                and folder == folder.strip() and folder.casefold() not in used)
        require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", row["repository"])
                and re.fullmatch(r"[0-9a-f]{40}", row["revision"]))
        name = row["directory"]
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,95}", name)
                and name.casefold() not in services)
        services.add(name.casefold())
        used.add(folder.casefold())
    return extra


def load(home: Path):
    base = home / "Library/Application Support"
    result = Catalog()
    sources = [(service, folders, None) for service, folders in FOLDERS.items()]
    try:
        for row in mappings(base):
            sources.append((row["directory"], {row["repository"]: row["folder"]}, row["revision"]))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        result.providers["Additional sources"] = "Invalid configuration"
    for service, folders, revision in sources:
        state = "Missing"
        try:
            require(not base.is_symlink() and not base.parent.is_symlink())
            if revision:
                path = base / service
            else:
                configured = os.environ.get(f"ASTERLANE_{service}_DIR")
                if configured:
                    path = Path(configured).expanduser()
                    require(path.parent == base)
                else:
                    candidates = list(base.glob(f"*-{service}"))
                    if not candidates:
                        continue
                    path, = candidates
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                check_owner(os.fstat(fd))
                manifest = read(fd, "manifest.json")
                if revision:
                    require(len(manifest) == 1 and manifest[0]["sha"] == revision)
                receipts = expected(manifest, read(fd, "status.json"), folders)
                result.update(receipts)
                state = "Available"
            finally:
                os.close(fd)
        except FileNotFoundError:
            state = "Missing"
        except OSError:
            state = "Read error"
        except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError, RuntimeError):
            state = "Invalid or incomplete"
        finally:
            for folder in folders.values():
                result.providers[folder] = state
    return result
