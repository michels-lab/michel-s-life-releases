"""Distribution-only progress receipt; offline and no release side effects."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "michels-lab/michel-s-life-releases"

def validate(data, markdown):
    rows = data.get("milestone_status")
    if data.get("repository") != REPO or data.get("state") != "measured" or not isinstance(rows, list) or not rows:
        raise ValueError("wrong repository or missing measured route")
    ids = set()
    checked = 0
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] in ids or row.get("status") not in ("verified", "pending"):
            raise ValueError("invalid or duplicate milestone")
        ids.add(row["id"])
        if row["status"] == "verified":
            links = row.get("evidence")
            if not isinstance(links, list) or not links or any(not isinstance(link, str) or not link.startswith("https://github.com/" + REPO + "/") for link in links):
                raise ValueError("verified milestone lacks distribution-owned evidence")
            checked += 1
    total = len(rows)
    percent = round(100 * checked / total)
    for key, value in (("verified_milestones", checked), ("total_milestones", total), ("progress_percent", percent)):
        if type(data.get(key)) is not int or data[key] != value:
            raise ValueError("milestone counts disagree")
    if percent == 100 and (data.get("owner_acceptance") is not True or data.get("pending")):
        raise ValueError("false completion")
    if f"{percent}%" not in markdown or f"{checked}/{total}" not in markdown:
        raise ValueError("human report disagrees")

class TestReceipt(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / ".michelslab/project-progress.json").read_text())
        self.md = (ROOT / "docs/PROJECT_PROGRESS.md").read_text()

    def test_receipt(self):
        validate(self.data, self.md)

    def test_invented_percent(self):
        self.data["progress_percent"] = 100
        with self.assertRaises(ValueError):
            validate(self.data, self.md)

    def test_foreign_evidence(self):
        self.data["milestone_status"][0]["evidence"] = ["https://github.com/michels-lab/michel-s-life/pull/1"]
        with self.assertRaises(ValueError):
            validate(self.data, self.md)

    def test_duplicate_milestone(self):
        self.data["milestone_status"][1]["id"] = self.data["milestone_status"][0]["id"]
        with self.assertRaises(ValueError):
            validate(self.data, self.md)

if __name__ == "__main__":
    unittest.main()
