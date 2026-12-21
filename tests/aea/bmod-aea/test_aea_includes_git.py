# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v3.1.0 slice 2: version-pinned git `includes:` baselines and the `sync` command in aea_includes.py.
Git sources need `ref` pinned to a tag or a full commit SHA, `sync` fetches them into <repo>/.aea-cache/includes/<id>/,
and check / preflight / pr-check read only that copy, never git or the network. Every git repository used here is made
inside a temporary folder and reached through a file:// URL, so the suite runs offline.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_includes_git.py"""

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
import test_aea_polyrepo_v2 as poly  # noqa: E402

aea_model = base.aea_model
aea_includes = aea_model.aea_includes
HAS_GIT = shutil.which("git") is not None
SHA_LEN = 40


def git(cwd: Path, *args) -> str:
    """git in a temporary folder only, with a fixed identity and no inherited repository variables."""
    env = {k: v for k, v in os.environ.items() if k not in aea_includes.GIT_ENV_DROP}
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"})
    proc = subprocess.run(["git", "-c", "user.name=aea-test", "-c", "user.email=aea-test@example.invalid", "-c", "core.autocrlf=false",
                           "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
                          cwd=str(cwd), env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if proc.returncode != 0:
        raise AssertionError(f"git {args} failed: {proc.stderr}")
    return proc.stdout.strip()


@unittest.skipUnless(HAS_GIT, "git is not installed")
class GitTestCase(poly.PolyRepoTestCase):
    def setUp(self):
        super().setUp()
        self.upstream = self.make_git_repo("baseline", self.baseline, subdir="architecture")
        self.url = (self.root / "remotes" / "baseline.git").as_uri()

    def make_git_repo(self, name: str, content: Path, subdir: str | None = None, manifest: dict | None = None) -> Path:
        """A working repository holding `content` (at `subdir`), committed and tagged v1.0.0, cloned bare to remotes/<name>.git."""
        work = self.root / "work" / name
        dest = work / subdir if subdir else work
        shutil.copytree(content, dest)
        if manifest is not None:
            poly.write_manifest(dest, manifest)
        git(work, "init", "--quiet")
        git(work, "add", "-A")
        git(work, "commit", "--quiet", "-m", "baseline")
        git(work, "tag", "v1.0.0")
        bare = self.root / "remotes" / f"{name}.git"
        bare.parent.mkdir(parents=True, exist_ok=True)
        git(self.root, "clone", "--quiet", "--bare", str(work), str(bare))
        return work

    def head(self, work: Path | None = None) -> str:
        return git(work or self.upstream, "rev-parse", "HEAD")

    def git_include(self, **extra) -> dict:
        entry = {"id": "enterprise-core", "source": self.url, "ref": "v1.0.0", "subdir": "architecture", **extra}
        return {"schema_version": "2.0", "includes": [{k: v for k, v in entry.items() if v is not None}]}

    def sync(self, *extra, repo: Path | None = None):
        return self.run_cli("sync", "--repository", str(repo or self.repo), *extra)

    def cache(self, bid: str = "enterprise-core") -> Path:
        return aea_includes.cache_directory(self.repo, bid)


# ---------------------------------------------------------------- offline resolution


class OfflineResolutionTest(GitTestCase):
    def test_unsynced_git_include_blocks_and_names_the_sync_command(self):
        self.manifest(self.git_include())
        code, result = self.check()
        self.assertEqual(code, 1)
        (finding,) = [f for f in result["findings"] if f["rule"] == "include-not-synced"]
        self.assertEqual(finding["severity"], "error")
        self.assertIn("aea_model.py sync --repository", finding["message"])

    def test_check_preflight_and_pr_check_never_run_git(self):
        self.manifest(self.git_include())
        self.assertEqual(self.sync()[0], 0)
        with mock.patch.object(subprocess, "run", side_effect=AssertionError("git ran during a read-only command")), \
             mock.patch.object(subprocess, "Popen", side_effect=AssertionError("a process ran during a read-only command")):
            code, result = self.check("--phase", "b")
            self.assertEqual(code, 0, result["findings"])
            code, result = self.run_cli("pr-check", "--repository", str(self.repo))
            self.assertNotIn("include-not-synced", json.dumps(result))
            code, result = self.run_cli("preflight", "--repository", str(self.repo))
            self.assertNotIn("include-not-synced", json.dumps(result))

    def test_unsynced_include_also_blocks_pr_check(self):
        self.manifest(self.git_include())
        code, result = self.run_cli("pr-check", "--repository", str(self.repo))
        self.assertEqual(code, 1)
        self.assertIn("include-not-synced", json.dumps(result))

    def test_synced_baseline_resolves_with_ref_sha_subdir_and_origin(self):
        self.manifest(self.git_include())
        self.sync()
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        (inc,) = result["includes"]
        self.assertEqual((inc["source"], inc["ref"], inc["subdir"], inc["resolved_sha"]), (self.url, "v1.0.0", "architecture", self.head()))
        self.assertEqual(inc["elements"], 8)
        self.assertNotIn("include-ref-recorded", self.rules(result))
        _, model, _ = aea_model.load(str(self.repo), None)
        origin = next(el["_origin"] for el in model.elements.values() if el.get("_included"))
        self.assertEqual((origin["include"], origin["source"], origin["ref"]), ("enterprise-core", self.url, "v1.0.0"))

    def test_changed_ref_subdir_or_source_makes_the_copy_stale(self):
        self.manifest(self.git_include())
        self.sync()
        for change in ({"ref": "v2.0.0"}, {"subdir": "other"}, {"source": self.url + "/"}):
            with self.subTest(change=change):
                self.manifest(self.git_include(**change))
                code, result = self.check()
                self.assertEqual(code, 1)
                self.assertIn("include-not-synced", self.rules(result, "error"))

    def test_corrupt_or_shaless_record_is_not_synced(self):
        self.manifest(self.git_include())
        self.sync()
        record = self.cache() / aea_includes.SYNC_RECORD
        for text in ("not json", json.dumps({**json.loads(record.read_text(encoding="utf-8")), "resolved_sha": "abc"})):
            with self.subTest(text=text):
                record.write_text(text, encoding="utf-8")
                self.assertIn("include-not-synced", self.rules(self.check()[1], "error"))

    def test_scope_applies_to_a_git_baseline(self):
        self.manifest(self.git_include(scope=["strategy"]))
        self.sync()
        _, model, _ = aea_model.load(str(self.repo), None)
        self.assertEqual(set(model.includes[0]["files"]), {"strategy"})

    def test_local_redefinition_of_a_git_baseline_id_is_blocked(self):
        self.manifest(self.git_include())
        self.sync()
        local = poly.split_model()[1]
        local["business"]["elements"].append({"id": "cap-kyc", "type": "Business Capability", "name": "KYC again", "source": "assumption"})
        poly.write_model(self.repo, local)
        self.manifest(self.git_include())
        self.assertIn("include-id-conflict", self.rules(self.check()[1], "error"))


# ---------------------------------------------------------------- ref pinning


class PinningTest(GitTestCase):
    def test_floating_or_missing_refs_are_unpinned_errors(self):
        for ref in (None, "main", "master", "HEAD", "develop", "latest", "refs/heads/release", "origin/main"):
            with self.subTest(ref=ref):
                entry = {"id": "core", "source": self.url, **({"ref": ref} if ref else {})}
                self.manifest({"includes": [entry]})
                code, result = self.check()
                self.assertEqual(code, 1)
                self.assertIn("include-ref-unpinned", self.rules(result, "error"))
                self.assertNotIn("include-not-synced", self.rules(result))
                code, result = self.sync()
                self.assertEqual((code, result["includes"][0]["status"]), (1, "blocked"))

    def test_sync_rejects_a_branch_that_looks_like_a_tag(self):
        git(self.upstream, "branch", "release-1")
        git(self.upstream, "push", "--quiet", str(self.root / "remotes" / "baseline.git"), "release-1")
        self.manifest(self.git_include(ref="release-1"))
        code, result = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("include-ref-unpinned", self.rules(result, "error"))
        self.assertFalse(self.cache().exists())

    def test_sync_rejects_an_abbreviated_commit(self):
        self.manifest(self.git_include(ref=self.head()[:10]))
        code, result = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("include-ref-unpinned", self.rules(result, "error"))

    def test_full_sha_and_refs_tags_forms_sync(self):
        for ref in (self.head(), self.head().upper(), "refs/tags/v1.0.0"):
            with self.subTest(ref=ref):
                self.manifest(self.git_include(ref=ref))
                code, result = self.sync()
                self.assertEqual(code, 0, result["findings"])
                self.assertEqual(result["includes"][0]["resolved_sha"], self.head())
                self.assertEqual(self.check("--phase", "b")[0], 0)

    def test_missing_tag_or_commit_is_sync_failed(self):
        for ref in ("v9.9.9", "0" * SHA_LEN):
            with self.subTest(ref=ref):
                self.manifest(self.git_include(ref=ref))
                code, result = self.sync()
                self.assertEqual(code, 1)
                self.assertIn("include-sync-failed", self.rules(result, "error"))

    def test_subdir_entry_problems_are_schema_errors(self):
        for entry in ({"id": "core", "source": self.url, "ref": "v1.0.0", "subdir": "../x"},
                      {"id": "core", "source": self.url, "ref": "v1.0.0", "subdir": "/abs"},
                      {"id": "core", "source": self.url, "ref": "v1.0.0", "subdir": ""},
                      {"id": "core", "source": poly_baseline(), "subdir": "architecture"}):
            with self.subTest(entry=entry):
                self.manifest({"includes": [entry]})
                code, result = self.check()
                self.assertEqual(code, 1)
                self.assertIn("`subdir`", " ".join(f["message"] for f in result["findings"] if f["rule"] == "schema"))


def poly_baseline() -> str:
    return "../../enterprise-baseline/architecture"


# ---------------------------------------------------------------- the sync command


class SyncCommandTest(GitTestCase):
    def test_sync_writes_the_copy_record_and_gitignore(self):
        self.manifest(self.git_include())
        code, result = self.sync()
        self.assertEqual(code, 0, result["findings"])
        (row,) = result["includes"]
        self.assertEqual((row["id"], row["ref"], row["subdir"], row["status"]), ("enterprise-core", "v1.0.0", "architecture", "synced"))
        self.assertEqual(row["resolved_sha"], self.head())
        record = json.loads((self.cache() / aea_includes.SYNC_RECORD).read_text(encoding="utf-8"))
        self.assertEqual(record, {"id": "enterprise-core", "source": self.url, "ref": "v1.0.0", "resolved_sha": self.head(), "subdir": "architecture"})
        self.assertTrue((self.cache() / "architecture" / "model").is_dir())
        self.assertFalse((self.cache() / ".git").exists())
        self.assertEqual((self.repo / ".aea-cache" / ".gitignore").read_text(encoding="utf-8").splitlines()[-1], "*")
        self.assertEqual([p.name for p in self.cache().parent.iterdir()], ["enterprise-core"])  # scratch folders removed

    def test_second_sync_is_up_to_date_without_running_git(self):
        self.manifest(self.git_include())
        self.sync()
        fail = mock.Mock(side_effect=AssertionError("git ran for an up-to-date copy"))
        result = aea_includes.sync_repository(self.repo, poly.yaml.safe_load((self.repo / "manifest.yaml").read_text(encoding="utf-8")), git=fail)
        self.assertTrue(result["ok"], result["findings"])
        self.assertEqual(result["includes"][0]["status"], "up-to-date")
        self.assertEqual(result["counts"]["up-to-date"], 1)

    def test_failed_sync_keeps_the_previous_copy(self):
        self.manifest(self.git_include())
        self.sync()
        self.manifest(self.git_include(ref="v9.9.9"))
        self.assertEqual(self.sync()[0], 1)
        self.assertEqual(json.loads((self.cache() / aea_includes.SYNC_RECORD).read_text(encoding="utf-8"))["ref"], "v1.0.0")

    def test_wrong_subdir_is_include_missing_and_writes_nothing(self):
        self.manifest(self.git_include(subdir="docs"))
        code, result = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("include-missing", self.rules(result, "error"))
        self.assertFalse(self.cache().exists())

    def test_baseline_at_the_repository_root_needs_no_subdir(self):
        self.make_git_repo("flat", self.baseline)
        url = (self.root / "remotes" / "flat.git").as_uri()
        self.manifest({"includes": [{"id": "flat-core", "source": url, "ref": "v1.0.0"}]})
        code, result = self.sync()
        self.assertEqual(code, 0, result["findings"])
        self.assertNotIn("subdir", result["includes"][0])
        self.assertEqual(self.check("--phase", "b")[0], 0)

    def test_relative_dot_git_path_source(self):
        self.manifest({"includes": [{"id": "enterprise-core", "source": "../../remotes/baseline.git", "ref": "v1.0.0", "subdir": "architecture"}]})
        code, result = self.sync()
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(self.check("--phase", "b")[0], 0)

    def test_nested_git_baselines_are_synced_and_resolved(self):
        nested_url = (self.root / "remotes" / "baseline.git").as_uri()
        hub = {"includes": [{"id": "enterprise-core", "source": nested_url, "ref": "v1.0.0", "subdir": "architecture"}]}
        empty = self.root / "empty-hub"
        poly.write_model(empty, {})
        (empty / "model" / ".gitkeep").write_text("", encoding="utf-8")  # git keeps no empty folder
        self.make_git_repo("hub", empty, manifest=hub)
        self.manifest({"includes": [{"id": "hub", "source": (self.root / "remotes" / "hub.git").as_uri(), "ref": "v1.0.0"}]})
        code, result = self.sync()
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual([(r["id"], r["status"]) for r in result["includes"]], [("hub", "synced"), ("enterprise-core", "synced")])
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual({i["alias"]: i.get("via") for i in result["includes"]}, {"hub": None, "enterprise-core": "hub"})

    def test_same_id_with_two_pins_is_a_sync_conflict(self):
        self.manifest({"includes": [{"id": "core", "source": self.url, "ref": "v1.0.0", "subdir": "architecture"},
                                    {"id": "core", "source": self.url, "ref": self.head(), "subdir": "architecture"}]})
        code, result = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("include-sync-conflict", self.rules(result, "error"))

    def test_local_includes_are_listed_not_fetched(self):
        self.manifest(self.include())
        code, result = self.sync()
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["includes"][0]["status"], "local")
        self.assertFalse((self.repo / ".aea-cache").exists())

    def test_markdown_format(self):
        self.manifest(self.git_include())
        out = __import__("io").StringIO()
        with __import__("contextlib").redirect_stdout(out):
            self.assertEqual(aea_model.main(["sync", "--repository", str(self.repo), "--format", "md"]), 0)
        self.assertIn("# Include sync", out.getvalue())
        self.assertIn("| `enterprise-core` |", out.getvalue())


class SyncEdgeTest(poly.PolyRepoTestCase):
    def test_no_manifest_or_no_includes_is_ok_and_empty(self):
        code, result = self.run_cli("sync", "--repository", str(self.repo))
        self.assertEqual(code, 0)
        self.assertEqual((result["ok"], result["includes"]), (True, []))

    def test_missing_repository_exits_2(self):
        self.assertEqual(self.run_cli("sync", "--repository", str(self.root / "nowhere"))[0], 2)

    def test_missing_git_binary_is_a_sync_failed_finding(self):
        self.manifest({"includes": [{"id": "core", "source": "https://example.invalid/org/baseline.git", "ref": "v1.0.0"}]})
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("git")):
            code, result = self.run_cli("sync", "--repository", str(self.repo))
        self.assertEqual(code, 1)
        self.assertIn("include-sync-failed", {f["rule"] for f in result["findings"]})
        self.assertIn("git is not installed", json.dumps(result))

    def test_non_git_remote_stays_unsupported(self):
        self.manifest({"includes": [{"id": "core", "source": "me@host:org/baseline", "ref": "v1.0.0"}]})
        self.assertIn("include-source-unsupported", self.rules(self.check()[1], "error"))
        self.assertIn("include-source-unsupported", self.rules(self.run_cli("sync", "--repository", str(self.repo))[1], "error"))


# ---------------------------------------------------------------- pure helpers


class GitHelperTest(unittest.TestCase):
    def test_git_source_detection(self):
        for source in ("https://h/x", "http://h/x", "ssh://git@h/x", "git@h:org/x", "file:///srv/x", "../x.git", "X.GIT/"):
            self.assertTrue(aea_includes.is_git_source(source), source)
        for source in ("../baseline", "C:/work/baseline", "me@host:path", "ftp://h/x", None, 3):
            self.assertFalse(aea_includes.is_git_source(source), source)

    def test_pin_problem(self):
        for ref in ("v2.4.0", "release-2024.1", "refs/tags/v1", "a" * SHA_LEN, "A1" * 20):
            self.assertIsNone(aea_includes.pin_problem(ref), ref)
        for ref in (None, "main", "Master", "HEAD", "develop", "latest", "refs/heads/x", "refs/remotes/origin/x", "origin/x", "refs/pull/1"):
            self.assertIsNotNone(aea_includes.pin_problem(ref), ref)

    def test_subdir_normalization_and_problems(self):
        self.assertEqual(aea_includes.normalize_subdir("./a\\b/"), "a/b")
        self.assertIsNone(aea_includes.normalize_subdir("."))
        self.assertIsNone(aea_includes.normalize_subdir(None))
        self.assertEqual(aea_includes.subdir_problems("docs/architecture"), [])
        for bad in ("", "../up", "a/../../b", "/abs", "C:/x", 3):
            self.assertTrue(aea_includes.subdir_problems(bad), bad)

    def test_sync_mismatch(self):
        key = {"id": "c", "source": "s", "ref": "v1", "subdir": None}
        self.assertIsNotNone(aea_includes.sync_mismatch(None, key))
        self.assertIsNone(aea_includes.sync_mismatch({**key, "resolved_sha": "f" * SHA_LEN}, key))
        self.assertIn("ref", aea_includes.sync_mismatch({**key, "ref": "v0", "resolved_sha": "f" * SHA_LEN}, key))
        self.assertIn("commit", aea_includes.sync_mismatch(dict(key), key))

    def test_versions_stay_at_3_0_1(self):
        self.assertEqual(base.MODULE_VERSION, "3.1.4")


if __name__ == "__main__":
    unittest.main()
