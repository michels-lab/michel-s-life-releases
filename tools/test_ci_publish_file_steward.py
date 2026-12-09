import contextlib
import json
import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import ci_publish_file_steward as p

class PublicationTests(unittest.TestCase):
    def fixture(self):
        source = "a"*40
        proof = {"schema_version": 1, "repository": "michels-lab/Michel-Software-Standards",
                 "audited_head_sha": source, "scan_stage": "FILE_STEWARD_SCAN_COMPLETED",
                 "evidence_state": "ACTIONS_CLAIM_PENDING_EXTERNAL_VERIFICATION",
                 "inventory_fingerprint": "b"*64, "workflow_run_id": 10, "workflow_run_attempt": 1}
        return source, proof, {"audit_kind": "deterministic_full_tracked_tree", "inventory_fingerprint": "b"*64}

    def test_exact_source_and_matching_fingerprint(self):
        sha, proof, summary = self.fixture()
        p.validate_snapshot(proof, summary, sha)
        for altered in ({**proof, "audited_head_sha": "c"*40},
                        {**proof, "workflow_run_id": True},
                        {**proof, "inventory_fingerprint": "c"*64}):
            with self.assertRaises(p.PublicationBlocked):
                p.validate_snapshot(altered, summary, sha)

    def test_same_source_old_run_attempt_cannot_publish(self):
        sha, proof, summary = self.fixture()
        p.validate_snapshot(proof, summary, sha, expected_run=(10,1))
        for run in ((10,2),(11,1)):
            with self.assertRaisesRegex(p.PublicationBlocked,"snapshot_run_attempt_mismatch"):
                p.validate_snapshot(proof, summary, sha, expected_run=run)
        with self.assertRaises(p.PublicationBlocked):
            p.validate_snapshot(proof, {**summary,"audit_kind":"partial"}, sha)

    def test_unrelated_changes_can_reuse_exact_scan(self):
        with patch.object(p, "ancestor", return_value=True):
            self.assertTrue(p.publication_decision("a", "b", ["MASTER_LOG.md", "reports/FILE_GOVERNANCE_HEAD_MASTER.json"]))

    def test_any_competing_owned_output_blocks(self):
        with patch.object(p, "ancestor", return_value=True):
            for path in p.OUTPUTS:
                with self.subTest(path=path), self.assertRaises(p.PublicationBlocked):
                    p.publication_decision("a", "b", [path])

    def test_child_owns_only_local_outputs(self):
        repo="michels-lab/michel-s-life-releases"
        sha, proof, summary = self.fixture()
        with self.assertRaises(p.PublicationBlocked):
            p.validate_snapshot(proof, summary, sha, repository=repo)
        p.validate_snapshot({**proof, "repository": repo}, summary, sha, repository=repo)
        self.assertEqual(set(p.owned_outputs(repo)), set(p.LOCAL_OUTPUTS))
        self.assertNotIn("reports/FILE_GOVERNANCE_ECOSYSTEM.json",p.owned_outputs(repo))
        with patch.object(p,"ancestor",return_value=True):
            with self.assertRaises(p.PublicationBlocked):
                p.publication_decision("a","b",[p.PROOF],repository=repo)

    def test_child_publication_rejects_nonmain_or_foreign_actions(self):
        repo="michels-lab/michel-s-life-releases"
        sha="a"*40
        env={"GITHUB_ACTIONS":"true","GITHUB_REPOSITORY":repo,"GITHUB_SHA":sha,
             "GITHUB_REF":"refs/heads/main","GITHUB_EVENT_NAME":"push",
             "GITHUB_RUN_ID":"10","GITHUB_RUN_ATTEMPT":"1"}
        self.assertEqual(p.require_actions_context(sha,repo,env),(10,1))
        for changed in ({"GITHUB_REPOSITORY":p.REPO},{"GITHUB_SHA":"b"*40},
                        {"GITHUB_REF":"refs/heads/topic"},{"GITHUB_EVENT_NAME":"pull_request"},
                        {"GITHUB_ACTIONS":"false"},{"GITHUB_RUN_ID":"0"},{"GITHUB_RUN_ATTEMPT":"bad"}):
            with self.assertRaises(p.PublicationBlocked):
                p.require_actions_context(sha,repo,{**env,**changed})

    def test_divergent_history_blocks(self):
        with patch.object(p, "ancestor", return_value=False), self.assertRaises(p.PublicationBlocked):
            p.publication_decision("a", "b", [])


class RealGitPublicationTests(unittest.TestCase):
    """Actual two-clone races and denied pushes on an isolated bare remote."""
    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", *map(str, args)], cwd=cwd, text=True, stderr=subprocess.DEVNULL).strip()

    def put(self, root, rel, text):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.remote = self.root / "remote.git"
        self.writer = self.root / "writer"
        self.other = self.root / "other"
        self.repo = "michels-lab/michel-s-life-releases"
        self.git("init", "--bare", "-b", "main", self.remote)
        self.git("clone", self.remote, self.writer)
        self.git("config", "user.name", "QA", cwd=self.writer)
        self.git("config", "user.email", "qa@example.invalid", cwd=self.writer)
        self.put(self.writer, "README.md", "synthetic distribution only\n")
        self.git("add", "README.md", cwd=self.writer)
        self.git("commit", "-m", "source", cwd=self.writer)
        self.git("push", "origin", "main", cwd=self.writer)
        self.source = self.git("rev-parse", "HEAD", cwd=self.writer)
        self.git("clone", self.remote, self.other)
        self.git("config", "user.name", "Other", cwd=self.other)
        self.git("config", "user.email", "other@example.invalid", cwd=self.other)
        self.proof = {"schema_version": 1, "repository": self.repo,
                      "audited_head_sha": self.source, "scan_stage": "FILE_STEWARD_SCAN_COMPLETED",
                      "evidence_state": "ACTIONS_CLAIM_PENDING_EXTERNAL_VERIFICATION",
                      "inventory_fingerprint": "a" * 64, "workflow_run_id": 10, "workflow_run_attempt": 1}
        self.summary = {"audit_kind": "deterministic_full_tracked_tree",
                        "inventory_fingerprint": "a" * 64}
        for path in p.LOCAL_OUTPUTS:
            self.put(self.writer, path, "local generated fixture\n")
        self.put(self.writer, p.PROOF, json.dumps(self.proof) + "\n")
        self.put(self.writer, p.SUMMARY, json.dumps(self.summary) + "\n")
        self.git("add", "--", *p.LOCAL_OUTPUTS, cwd=self.writer)
        self.git("commit", "-m", "source-bound scan", cwd=self.writer)
        self.snapshot = self.git("rev-parse", "HEAD", cwd=self.writer)

    def remote_head(self):
        return self.git("--git-dir", self.remote, "rev-parse", "refs/heads/main")

    def other_change(self, path):
        self.put(self.other, path, "independent concurrent writer\n")
        self.git("add", "--", path, cwd=self.other)
        self.git("commit", "-m", "concurrent commit", cwd=self.other)
        self.git("push", "origin", "main", cwd=self.other)
        return self.git("rev-parse", "HEAD", cwd=self.other)

    def run_publish(self):
        with contextlib.chdir(self.writer):
            return p.publish(self.source, self.snapshot, repository=self.repo, expected_run=(10, 1))

    def test_real_concurrent_push_between_commit_and_push_preserves_both(self):
        original_git = p.git
        other_head = []
        def race(*args):
            output = original_git(*args)
            if args[0] == "commit" and not other_head:
                other_head.append(self.other_change("independent.txt"))
            return output
        with patch.object(p, "git", side_effect=race):
            self.assertEqual(self.run_publish(), 0)
        self.assertEqual(len(other_head), 1)
        remote = self.remote_head()
        self.assertEqual(self.git("--git-dir", self.remote, "rev-parse", remote + "^"), other_head[0])
        self.assertEqual(self.git("--git-dir", self.remote, "show", "main:independent.txt"), "independent concurrent writer")
        self.assertEqual(json.loads(self.git("--git-dir", self.remote, "show", "main:" + p.PROOF)), self.proof)
        self.assertEqual(set(self.git("--git-dir", self.remote, "diff-tree", "--no-commit-id", "--name-only", "-r", remote).splitlines()), set(p.LOCAL_OUTPUTS))
        self.assertNotEqual(self.source, other_head[0])  # No forged newer audit SHA.

    def test_competing_report_is_never_overwritten(self):
        other_head = self.other_change(p.PROOF)
        with self.assertRaisesRegex(p.PublicationBlocked, "competing_inventory_snapshot"):
            self.run_publish()
        self.assertEqual(self.remote_head(), other_head)

    def test_denied_push_fails_without_force_or_source_mutation(self):
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        before = self.remote_head()
        with self.assertRaisesRegex(p.PublicationBlocked, "publication_attempts_exhausted"):
            self.run_publish()
        self.assertEqual(self.remote_head(), before)

    def test_snapshot_with_unowned_changes_is_rejected(self):
        self.put(self.writer, "release-intent.txt", "must never be published by File Steward\n")
        self.git("add", "release-intent.txt", cwd=self.writer)
        self.git("commit", "--amend", "--no-edit", cwd=self.writer)
        self.snapshot = self.git("rev-parse", "HEAD", cwd=self.writer)
        before = self.remote_head()
        with self.assertRaisesRegex(p.PublicationBlocked, "snapshot_contains_unowned_changes"):
            self.run_publish()
        self.assertEqual(self.remote_head(), before)

if __name__ == "__main__":
    unittest.main()
