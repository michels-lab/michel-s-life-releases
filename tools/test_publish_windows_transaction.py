"""Synthetic-only retry and fail-closed tests; no GitHub mutation."""
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch,MagicMock
import publish_windows_transaction as p

VERSION="3.0.239"
SHA="b"*40
NOTES="Official Windows notes."
TAG="v"+VERSION
TITLE="Michel's Life — Windows v"+VERSION


class Fake:
    def __init__(self, directory):
        self.dir=directory
        self.rows=[]
        self.calls=[]
        self.fail_after=None
        self.android={}
    def latest(self):return self.android
    def releases(self):return copy.deepcopy(self.rows)
    def by_id(self, release_id):
        return copy.deepcopy(next(r for r in self.rows if r["id"]==release_id))
    def require_absent(self, tag):self.calls.append(("absent",tag))
    def create(self, tag, title, body):
        self.calls.append(("create",tag))
        row={"id":11,"tag_name":tag,"name":title,"body":body,"target_commitish":"main",
             "draft":True,"prerelease":False,"published_at":None,"assets":[]}
        self.rows.append(row)
        return copy.deepcopy(row)
    def upload(self, release_id, tag, path):
        self.calls.append(("upload",path.name))
        if self.fail_after is not None and len(self.rows[0]["assets"])>=self.fail_after:
            raise RuntimeError("synthetic interrupted upload")
        self.rows[0]["assets"].append({"name":path.name,"size":path.stat().st_size,
            "digest":"sha256:"+p.sha(path),"state":"uploaded",
            "browser_download_url":f"https://github.com/{p.REPO}/releases/download/{TAG}/{path.name}"})
    def download(self, tag, target):
        self.calls.append(("download",tag))
        for asset in self.rows[0]["assets"]:
            shutil.copyfile(self.dir/asset["name"],target/asset["name"])
    def publish(self, release_id):
        self.calls.append(("publish",release_id))
        self.rows[0]["draft"]=False
        self.rows[0]["published_at"]="2026-12-11T00:00:00Z"


class Transactions(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir=Path(self.tmp.name)
        for kind in ("Setup-","Portable-",""):
            n=f"MichelsLife-{kind}v{VERSION}.exe"
            (self.dir/n).write_text(n)
            (self.dir/(n+".sha256")).write_text("fixture")
        (self.dir/"AppBundle.zip").write_text("bundle")
        (self.dir/"michels_life_icon.ico").write_text("icon")
        (self.dir/"release-provenance.json").write_text(json.dumps(dict(source_repo=p.SOURCE,
             source_sha=SHA,source_run=17,publisher_run=19,windows_version=VERSION)))
        self.gh=Fake(self.dir)
        self.guard=patch.object(p,"android_feed",side_effect=lambda latest: None if latest=={} else (_ for _ in ()).throw(ValueError("Android moved")))
        self.guard.start()
        self.addCleanup(self.guard.stop)
    def run_tx(self, notes=NOTES, run=19):
        return p.execute(self.gh,self.dir,notes,VERSION,SHA,17,run)
    def interrupt(self):
        self.gh.fail_after=3
        with self.assertRaisesRegex(RuntimeError,"interrupted"):self.run_tx()
        self.gh.fail_after=None
        self.gh.calls.clear()
    def test_interrupted_upload_resumes_only_missing_assets(self):
        self.interrupt()
        existing={a["name"] for a in self.gh.rows[0]["assets"]}
        self.run_tx()
        uploaded={v for k,v in self.gh.calls if k=="upload"}
        self.assertEqual(uploaded,set(p.expected_files(self.dir,VERSION))-existing)
        self.assertFalse(self.gh.rows[0]["draft"])
        self.assertNotIn(("create",TAG),self.gh.calls)
    def test_completed_retry_is_read_only(self):
        self.run_tx()
        self.gh.calls.clear()
        self.run_tx()
        self.assertEqual(self.gh.calls,[("download",TAG)])
    def test_foreign_draft_refused(self):
        self.interrupt()
        self.gh.rows[0]["body"]="different transaction"
        with self.assertRaisesRegex(ValueError,"exact transaction"):self.run_tx()
        self.assertEqual(self.gh.calls,[])
    def test_wrong_existing_bytes_not_overwritten(self):
        self.interrupt()
        self.gh.rows[0]["assets"][0]["digest"]="sha256:"+"0"*64
        with self.assertRaisesRegex(ValueError,"different bytes"):self.run_tx()
        self.assertEqual(self.gh.calls,[])
    def test_partial_upload_refused(self):
        self.interrupt()
        self.gh.rows[0]["assets"][0]["state"]="starter"
        with self.assertRaisesRegex(ValueError,"incomplete"):self.run_tx()
        self.assertEqual(self.gh.calls,[])
    def test_duplicate_tag_refused(self):
        self.interrupt()
        self.gh.rows.append(copy.deepcopy(self.gh.rows[0]))
        with self.assertRaisesRegex(ValueError,"duplicate"):self.run_tx()
        self.assertEqual(self.gh.calls,[])
    def test_unexpected_asset_refused(self):
        self.interrupt()
        self.gh.rows[0]["assets"][0]["name"]="unexpected.apk"
        with self.assertRaisesRegex(ValueError,"unexpected"):self.run_tx()
        self.assertEqual(self.gh.calls,[])
    def test_changed_notes_refused(self):
        self.interrupt()
        with self.assertRaisesRegex(ValueError,"exact transaction"):self.run_tx("changed")
        self.assertEqual(self.gh.calls,[])
    def test_wrong_publisher_run_refused(self):
        self.interrupt()
        with self.assertRaisesRegex(ValueError,"provenance"):self.run_tx(run=20)
        self.assertEqual(self.gh.calls,[])
    def test_android_channel_changed_no_mutation(self):
        self.gh.android={"moved":True}
        with self.assertRaisesRegex(ValueError,"Android moved"):self.run_tx()
        self.assertEqual(self.gh.calls,[])
    def test_failed_download_never_publishes(self):
        def corrupt(tag,target):
            Fake.download(self.gh,tag,target)
            (target/"AppBundle.zip").write_text("wrong")
        self.gh.download=corrupt
        with self.assertRaisesRegex(ValueError,"downloaded release bytes"):self.run_tx()
        self.assertTrue(self.gh.rows[0]["draft"])
        self.assertFalse(any(k=="publish" for k,_ in self.gh.calls))
    def test_public_foreign_tag_immutable(self):
        self.run_tx()
        self.gh.calls.clear()
        self.gh.rows[0]["body"]="foreign"
        with self.assertRaisesRegex(ValueError,"exact transaction"):self.run_tx()
        self.assertEqual(self.gh.calls,[])
    def test_transport_fixed_upload_host_stream_and_receipt(self):
        file=self.dir/"AppBundle.zip"
        response=MagicMock(status=201)
        response.read.return_value=json.dumps(dict(name=file.name,size=file.stat().st_size,
            state="uploaded",digest="sha256:"+p.sha(file))).encode()
        conn=MagicMock()
        conn.getresponse.return_value=response
        def verify(method,path,body,headers):
            self.assertEqual(method,"POST")
            self.assertEqual(path,f"/repos/{p.REPO}/releases/11/assets?name=AppBundle.zip")
            self.assertEqual(body.read(),file.read_bytes())
            self.assertEqual(headers["Content-Length"],str(file.stat().st_size))
            self.assertEqual(headers["Authorization"],"Bearer synthetic-only")
        conn.request.side_effect=verify
        with patch.dict(p.os.environ,{"GH_TOKEN":"synthetic-only"}),patch.object(p.http.client,"HTTPSConnection",return_value=conn) as transport:
            p.GitHub().upload(11,TAG,file)
            transport.assert_called_once_with("uploads.github.com",timeout=180)
            conn.close.assert_called_once()
            response.status=302
            with self.assertRaisesRegex(ValueError,"HTTP 201"):p.GitHub().upload(11,TAG,file)
    def test_new_workflow_uses_transaction(self):
        root=Path(__file__).resolve().parents[1]
        wf=(root/".github/workflows/publish-life-windows-only-destination.yml").read_text()
        self.assertIn("tools/publish_windows_transaction.py --dist dist --notes notes.md",wf)
        self.assertIn('source_gates(os.environ["SOURCE_SHA"]',wf)
        self.assertNotIn("--clobber",wf)
        self.assertNotIn("gh release delete",wf)


if __name__=="__main__":
    unittest.main()
