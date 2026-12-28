"""Describe observed transport processes. Names never prove a file transfer or identity."""

GIT = frozenset({
    "git", "git-lfs", "git-remote", "git-remote-http", "git-remote-https", "git-remote-ftp",
    "git-remote-ftps", "git-fetch-pack", "git-upload-pack", "git-receive-pack",
})
CLI = frozenset({"scp", "sftp", "curl", "wget", "wget2", "aria2c", "rsync", "rclone"})
TERMINALS = frozenset({"Terminal", "iTerm2", "WezTerm", "Ghostty", "Alacritty", "kitty"})
SHELLS = frozenset({"sh", "zsh", "bash", "ksh", "dash", "fish"})
# Categories describe the process family, never a claim about its payload.
_FAMILIES = {
    "Git": GIT,
    "CLI": CLI,
    "SSH": {"ssh"},
    "Package": {
        "brew", "npm", "pnpm", "yarn", "pip", "pip3", "pipx", "uv", "cargo", "rustup",
        "conda", "mamba", "micromamba", "gem", "bundler", "composer", "port", "apt-get",
        "softwareupdate", "softwareupdated", "App Store", "storeassetd",
    },
    "Sync": {
        "Dropbox", "DropboxMacUpdate", "OneDrive", "OneDriveStandaloneUpdater",
        "Google Drive", "Google Drive File Stream", "Nextcloud", "nextcloud",
        "owncloud", "syncthing", "Syncthing", "bird", "cloudd",
    },
    "Container": {
        "docker", "dockerd", "com.docker.backend", "docker-compose", "docker-buildx",
        "containerd", "container", "buildkitd", "buildctl", "podman", "colima", "nerdctl",
    },
    "Browser": {
        "Safari", "Safari Technology Preview", "Firefox", "firefox", "Google Chrome",
        "Chrome", "Google Chrome Helper", "Chromium", "Chromium Helper", "Microsoft Edge",
        "Microsoft Edge Helper", "Brave Browser", "Brave Browser Helper", "Arc", "Arc Helper",
    },
    # WebKit and URL session activity may be shared by unrelated applications.
    "App": TERMINALS | {"com.apple.WebKit.Networking", "nsurlsessiond", "Other"},
}
_KIND = {name: kind for kind, names in _FAMILIES.items() for name in names}
TOOLS = frozenset(_KIND)
KINDS = frozenset(_FAMILIES) | {"SMB"}


def classify_name(name, *, complete=False):
    """Use fixed labels. nettop can trim git-remote-https to git-remote-http."""
    if not complete and name == "git-remote-http":
        name = "git-remote"
    tool = name if type(name) is str and name in TOOLS else "Other"
    return dict(kind=_KIND[tool], tool=tool, parent=None)


def ancestor(pid, jobs):
    # Never bridge unrelated launchers, reparenting, or a newer incarnation of a PID.
    seen = {pid}
    for _ in range(6):
        parent, _, start = jobs[pid]
        if parent in seen or parent not in jobs or jobs[parent][2] >= start:
            break
        name = jobs[parent][1]
        if name in TOOLS and name != "Other":
            return name
        if name not in SHELLS:
            break
        seen.add(parent)
        pid = parent
    return None


def classify(s, flows, meta):
    """Join an existing traffic sample to the same user's already sampled process tree."""
    if not flows or not s.get("processScanValid") or not meta:
        return {}
    now, at = s.get("ts"), flows.get("ts")
    births = flows.get("births")
    if (type(now) is not int or type(at) is not int or not 0 <= now - at < 18
            or not isinstance(births, dict) or not births):
        return {}
    jobs = {}
    for row in s.get("jobs", ()):
        if not isinstance(row, (list, tuple)) or len(row) < 11:
            continue
        pid, parent, name = row[1], row[2], row[10]
        if type(pid) is not int or pid <= 1 or type(parent) is not int or type(name) is not str:
            continue
        ident = meta.get(pid)
        if (isinstance(ident, (tuple, list)) and len(ident) >= 2
                and type(ident[1]) is int and ident[1] > 0):
            jobs[pid] = (parent, name, ident[1])
    result = {}
    for pid, (_, name, start) in jobs.items():
        if births.get(pid) != str(start):
            continue
        label = classify_name(name, complete=True)
        if label["tool"] == "Other":
            continue
        label["parent"] = ancestor(pid, jobs)
        if name == "ssh" and label["parent"] in GIT:
            label["kind"] = "Git"
        result[pid] = label
    return result
