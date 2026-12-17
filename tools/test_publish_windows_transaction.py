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
        self.hide_drafts=False
        self.placeholder_on_create=False
        self.placeholder_on_rebind=False
    def latest(self):return self.android
    def releases(self):return copy.deepcopy([r for r in self.rows if not (self.hide_drafts and r["draft"])])
    def tag_owner(self, tag):
        rows=[r for r in self.rows if r["tag_name"]==tag]
        return rows[0]["id"] if rows else None
    def rebind(self,release_id,tag,body):
        self.calls.append(("rebind",release_id))
        row=next(r for r in self.rows if r["id"]==release_id)
        row["body"]=body
        if self.placeholder_on_rebind:row["tag_name"]="untagged-07044c093ab42f97ada2"
    def by_id(self, release_id):
        return copy.deepcopy(next(r for r in self.rows if r["id"]==release_id))
    def require_absent(self, tag):self.calls.append(("absent",tag))
    def create(self, tag, title, body):
        self.calls.append(("create",tag))
        row={"id":11,"tag_name":"untagged-07044c093ab42f97ada2" if self.placeholder_on_create else tag,"name":title,"body":body,"target_commitish":"main",
             "draft":True,"prerelease":False,"published_at":None,"assets":[]}
        self.rows.append(row)
        return copy.deepcopy(row)
    def upload(self, release_id, tag, path):
        self.calls.append(("upload",path.name))
        if self.fail_after is not None and len(self.rows[0]["assets"])>=self.fail_after:
            raise RuntimeError("synthetic interrupted upload")
        self.rows[0]["assets"].append({"id":100+len(self.rows[0]["assets"]),"name":path.name,"size":path.stat().st_size,
            "digest":"sha256:"+p.sha(path),"state":"uploaded",
            "browser_download_url":f"https://github.com/{p.REPO}/releases/download/{TAG}/{path.name}"})
    def download(self, row, target):
        self.calls.append(("download",row["tag_name"]))
        for asset in self.rows[0]["assets"]:
            shutil.copyfile(self.dir/asset["name"],target/asset["name"])
    def publish(self, release_id, tag):
        self.calls.append(("publish",release_id))
        self.rows[0]["tag_name"]=tag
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
             source_sha=SHA,source_run=17,publisher_run=19,windows_version=VERSION),indent=2)+"\n")
        self.gh=Fake(self.dir)
        self.guard=patch.object(p,"android_feed",side_effect=lambda latest: None if latest=={} else (_ for _ in ()).throw(ValueError("Android moved")))
        self.guard.start()
        self.addCleanup(self.guard.stop)
    def run_tx(self, notes=NOTES, run=19, recovery=None):
        return p.execute(self.gh,self.dir,notes,VERSION,SHA,17,run,recovery)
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
    def test_actual_github_untagged_draft_lifecycle(self):
        self.gh.placeholder_on_create=True
        self.run_tx()
        self.assertEqual(self.gh.rows[0]["tag_name"],TAG)
        self.assertFalse(self.gh.rows[0]["draft"])
    def test_observed_untagged_after_rebind(self):
        recovery=self.empty_recovery()
        self.gh.placeholder_on_rebind=True
        self.run_tx(run=20,recovery=recovery)
        self.assertEqual(self.gh.rows[0]["id"],11)
        self.assertEqual(self.gh.rows[0]["tag_name"],TAG)
        self.assertFalse(self.gh.rows[0]["draft"])
    def test_existing_placeholder_draft_resumes_same_run(self):
        self.gh.placeholder_on_create=True
        self.interrupt()
        self.run_tx()
        self.assertNotIn(("create",TAG),self.gh.calls)
        self.assertEqual(self.gh.rows[0]["tag_name"],TAG)
    def test_foreign_placeholder_draft_vetoes_new_creation(self):
        self.gh.placeholder_on_create=True
        self.interrupt()
        self.gh.rows[0]["body"]="foreign"
        with self.assertRaisesRegex(ValueError,"exact transaction"):self.run_tx()
        self.assertEqual(self.gh.calls,[])
    def test_public_untagged_is_never_accepted_by_inventory(self):
        self.run_tx()
        row=self.gh.rows[0]
        row["tag_name"]="untagged-07044c093ab42f97ada2"
        with self.assertRaisesRegex(ValueError,"exact transaction"):
            p.inventory(row,TAG,TITLE,row["body"],p.expected_files(self.dir,VERSION))
    def test_actual_catalog_lag_draft_id_is_authority(self):
        self.gh.hide_drafts=True
        self.run_tx()
        self.assertFalse(self.gh.rows[0]["draft"])
        self.assertEqual(sum(k=="create" for k,_ in self.gh.calls),1)
    def empty_recovery(self):
        self.gh.fail_after=0
        with self.assertRaisesRegex(RuntimeError,"interrupted"):self.run_tx()
        self.gh.fail_after=None
        marker=self.gh.rows[0]["body"].split("michelslife-windows-transaction:")[1].split(" ")[0]
        path=self.dir/"release-provenance.json"
        prior=json.loads(path.read_text())
        prior["publisher_run"]=20
        path.write_text(json.dumps(prior,indent=2)+"\n")
        self.gh.calls.clear()
        return dict(draft_id=11,previous_publisher_run=19,previous_intent_sha="c"*40,previous_marker=marker)
    def test_empty_failed_draft_explicit_rebind_preserves_id_and_assets(self):
        recovery=self.empty_recovery()
        self.gh.hide_drafts=True
        self.run_tx(run=20,recovery=recovery)
        self.assertEqual(self.gh.rows[0]["id"],11)
        self.assertEqual(self.gh.calls[0],("rebind",11))
        self.assertEqual(len(self.gh.rows[0]["assets"]),9)
        self.assertFalse(self.gh.rows[0]["draft"])
        self.gh.calls.clear()
        self.run_tx(run=20,recovery=recovery)
        self.assertEqual(self.gh.calls,[("download",TAG)])
    def test_rebind_rejects_wrong_marker_or_nonempty_draft(self):
        recovery=self.empty_recovery()
        with self.assertRaisesRegex(ValueError,"marker"):
            self.run_tx(run=20,recovery={**recovery,"previous_marker":"0"*64})
        self.assertEqual(self.gh.calls,[])
        self.gh.upload(11,TAG,self.dir/"AppBundle.zip")
        self.gh.calls.clear()
        with self.assertRaisesRegex(ValueError,"empty private draft"):
            self.run_tx(run=20,recovery=recovery)
        self.assertEqual(self.gh.calls,[])
    def test_id_endpoint_does_not_ignore_conflicting_tag(self):
        self.gh.hide_drafts=True
        self.gh.tag_owner=lambda tag:999
        with self.assertRaisesRegex(ValueError,"identity changed"):self.run_tx()
        self.assertFalse(any(k=="upload" for k,_ in self.gh.calls))
    def test_recovery_requires_exact_previous_failed_source(self):
        recovery=self.empty_recovery()
        old=dict(schema="michelslab.windows-only-stable-destination-intent.v1",stable_only=True,
                 windows_version=VERSION,source_sha=SHA,source_run=17,preserve_android_latest="v3.0.235-android-v0.2.24")
        run=dict(head_sha="c"*40,head_branch="main",event="push",
                 name="Publish verified Windows-only Michel's Life (destination-owned)",status="completed",conclusion="failure")
        blob=dict(encoding="base64",content=p.base64.b64encode(json.dumps(old).encode()).decode())
        with patch.object(p,"api",side_effect=[run,blob]):
            self.assertEqual(p.validate_recovery_intent(recovery,VERSION,SHA,17,20),recovery)
        with patch.object(p,"api",return_value={**run,"conclusion":"success"}),self.assertRaisesRegex(ValueError,"unsuccessfully"):
            p.validate_recovery_intent(recovery,VERSION,SHA,17,20)
        blob["content"]=p.base64.b64encode(json.dumps({**old,"source_sha":"a"*40}).encode()).decode()
        with patch.object(p,"api",side_effect=[run,blob]),self.assertRaisesRegex(ValueError,"approved source"):
            p.validate_recovery_intent(recovery,VERSION,SHA,17,20)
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
    def test_readback_retries_only_failed_asset_from_fresh_stage(self):
        file=self.dir/"AppBundle.zip"
        row={"assets":[dict(id=101,name=file.name,size=file.stat().st_size,digest="sha256:"+p.sha(file))]}
        target=self.dir/"readback"
        target.mkdir()
        seen=[]
        def transport(cmd,**kwargs):
            seen.append(cmd)
            self.assertEqual(kwargs["timeout"],240)
            self.assertEqual(kwargs["stdout"].tell(),0)
            if len(seen)==1:
                kwargs["stdout"].write(b"partial")
                raise p.subprocess.CalledProcessError(1,cmd)
            kwargs["stdout"].write(file.read_bytes())
        with patch.object(p.subprocess,"run",side_effect=transport),patch.object(p.time,"sleep") as wait:
            p.GitHub().download(row,target)
            wait.assert_called_once_with(2)
        self.assertEqual(len(seen),2)
        self.assertEqual(seen[0],seen[1])
        self.assertEqual(list(target.iterdir()),[target/file.name])
        self.assertEqual((target/file.name).read_bytes(),file.read_bytes())
    def test_readback_exhaustion_retains_no_partial_final(self):
        file=self.dir/"AppBundle.zip"
        target=self.dir/"readback"
        target.mkdir()
        row={"assets":[dict(id=101,name=file.name,size=file.stat().st_size,digest="sha256:"+p.sha(file))]}
        def interrupt(cmd,**kwargs):
            kwargs["stdout"].write(b"partial")
            raise p.subprocess.TimeoutExpired(cmd,240)
        with patch.object(p.subprocess,"run",side_effect=interrupt) as run,patch.object(p.time,"sleep"):
            with self.assertRaises(p.subprocess.TimeoutExpired):
                p.GitHub().download(row,target)
            self.assertEqual(run.call_count,3)
        self.assertEqual(list(target.iterdir()),[])
    def test_readback_wrong_bytes_fail_closed_without_retry(self):
        file=self.dir/"AppBundle.zip"
        target=self.dir/"readback"
        target.mkdir()
        row={"assets":[dict(id=101,name=file.name,size=file.stat().st_size,digest="sha256:"+p.sha(file))]}
        def corrupt(cmd,**kwargs):
            kwargs["stdout"].write(b"x"*file.stat().st_size)
        with patch.object(p.subprocess,"run",side_effect=corrupt) as run,patch.object(p.time,"sleep") as wait:
            with self.assertRaisesRegex(ValueError,"downloaded release bytes"):
                p.GitHub().download(row,target)
            run.assert_called_once()
            wait.assert_not_called()
        self.assertEqual(list(target.iterdir()),[])
    def test_new_workflow_uses_transaction(self):
        root=Path(__file__).resolve().parents[1]
        wf=(root/".github/workflows/publish-life-windows-only-destination.yml").read_text()
        self.assertIn("tools/publish_windows_transaction.py --dist dist --notes notes.md",wf)
        self.assertIn('source_gates(os.environ["SOURCE_SHA"]',wf)
        self.assertNotIn("--clobber",wf)
        self.assertNotIn("gh release delete",wf)


if __name__=="__main__":
    unittest.main()
