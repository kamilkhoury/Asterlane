"""Transport labels use existing process and socket observations only."""

from unittest import TestCase

from asterlane_core.transfer_origin import classify, classify_name


def sample(*names):
    jobs, meta = [], {}
    for pid, name in enumerate(names, 10):
        jobs.append(["private project", pid, pid - 1] + [None] * 7 + [name])
        meta[pid] = ("/private/project/" + name, pid * 10, 0)
    state = dict(ts=100, processScanValid=True, jobs=jobs)
    return state, dict(ts=100, births={pid: str(pid * 10)}), meta


class TransferOriginTests(TestCase):
    def test_truncated_nettop_name_does_not_establish_plain_http(self):
        self.assertEqual(classify_name("git-remote-http"),
                         dict(kind="Git", tool="git-remote", parent=None))
        for helper in ("git-remote-http", "git-remote-https", "git-lfs"):
            observed = classify(*sample("git", helper))
            self.assertEqual(observed, {11: dict(kind="Git", tool=helper, parent="git")})

    def test_ssh_requires_observed_git_ancestor(self):
        self.assertEqual(classify(*sample("git", "sh", "ssh"))[12],
                         dict(kind="Git", tool="ssh", parent="git"))
        self.assertEqual(classify(*sample("Terminal", "zsh", "ssh"))[12],
                         dict(kind="SSH", tool="ssh", parent="Terminal"))
        for chain in (("git", "unknown", "ssh"), ("git",) + ("sh",) * 6 + ("ssh",)):
            self.assertEqual(list(classify(*sample(*chain)).values()),
                             [dict(kind="SSH", tool="ssh", parent=None)])

    def test_terminal_is_context_not_a_download_receipt(self):
        for name in ("curl", "wget", "scp", "rsync", "sftp", "rclone", "aria2c"):
            self.assertEqual(classify(*sample("iTerm2", "bash", name)),
                             {12: dict(kind="CLI", tool=name, parent="iTerm2")})
        self.assertEqual(classify(*sample("Terminal"))[10]["kind"], "App")
        self.assertEqual(classify(*sample("git", "curl"))[11]["kind"], "CLI")

    def test_process_family_does_not_identify_the_payload(self):
        for name, kind in (("brew", "Package"), ("uv", "Package"), ("OneDrive", "Sync"),
                           ("com.docker.backend", "Container"), ("Google Chrome Helper", "Browser"),
                           ("nsurlsessiond", "App"), ("com.apple.WebKit.Networking", "App")):
            self.assertEqual(classify(*sample(name))[10], dict(kind=kind, tool=name, parent=None))
        for name in ("private", "node", "python3", "com.docker.back", "Dropbox folder"):
            self.assertEqual(classify_name(name), dict(kind="App", tool="Other", parent=None))
        self.assertEqual(classify(*sample("brew", "curl"))[11],
                         dict(kind="CLI", tool="curl", parent="brew"))

    def test_stale_invalid_and_recycled_pids(self):
        state, flows, meta = sample("git", "ssh")
        for token in ("109", "ps-earlier", None, 110):
            self.assertEqual(classify(state, dict(flows, births={11: token}), meta), {})
        for when in (82, 101, None):
            self.assertEqual(classify(state, dict(flows, ts=when), meta), {})
        self.assertIn(11, classify(state, dict(flows, ts=83), meta))
        self.assertEqual(classify(dict(state, processScanValid=False), flows, meta), {})
        self.assertEqual(classify(state, None, meta), {})
        self.assertEqual(classify(state, flows, {}), {})
        meta[10] = ("git", 111, 0)
        self.assertEqual(classify(state, flows, meta)[11],
                         dict(kind="SSH", tool="ssh", parent=None))

    def test_omit_paths_arguments_and_unknown_tools(self):
        for raw in ("/private/git", "git clone", "gitX", "ssh -v", "curl?token=123",
                    "git-remote-https\n", "https://example.invalid", "private", None, []):
            self.assertEqual(classify_name(raw), dict(kind="App", tool="Other", parent=None))
            if isinstance(raw, str):
                self.assertEqual(classify(*sample("Terminal", raw)), {})
        self.assertEqual(classify(*sample("private", "curl")),
                         {11: dict(kind="CLI", tool="curl", parent=None)})
