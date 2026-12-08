import hashlib
import json
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from verify_windows_only_assets import verify, png_dimensions

SHA = "a" * 40
VERSION = "3.0.236"
ANDROID = "v3.0.235-android-v0.2.24"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def png(path, width, height, tone, *, blank=False, corrupt=False):
    def chunk(kind, payload):
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))
    low, high = bytes([16+tone,40,70]), bytes([180,160,200])
    if blank:
        row = bytes([tone,12,30]) * width
        raw = (b"\x00" + row) * height
    else:
        rows = [b"".join((low,high)[((x//24)+phase)%2] for x in range(width)) for phase in (0,1)]
        raw = b"".join(b"\x00" + rows[(y//24)%2] for y in range(height))
    payload = zlib.compress(raw) if not corrupt else b"invalid compressed image data" * 250
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB",width,height,8,2,0,0,0)) + chunk(b"IDAT",payload) + chunk(b"IEND",b""))

class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.windows = self.root / "windows"
        self.visual = self.root / "visual"
        self.upgrade = self.root / "upgrade"
        self.dist = self.root / "dist"
        self.windows.mkdir()
        self.visual.mkdir()
        self.upgrade.mkdir()
        (self.windows / "windows-source-sha.txt").write_text(SHA)
        for name in (f"MichelsLife-Setup-v{VERSION}.exe",f"MichelsLife-Portable-v{VERSION}.exe",f"MichelsLife-v{VERSION}.exe"):
            p = self.windows / name
            p.write_bytes(b"MZ" + b"x" * 2000)
            (self.windows / (name+".sha256")).write_text(f"{sha(p)}  {name}\n")
        for name in ("MichelsLife-Installed-launch.txt","MichelsLife-Portable-launch.txt"):
            (self.windows / name).write_text("LAUNCH PASS: fixture\nMINIMIZE/RELAUNCH PASS: fixture")
        with zipfile.ZipFile(self.windows / "AppBundle.zip","w") as z:
            z.writestr("index.html","fixture")
        (self.windows / "michels_life_icon.ico").write_bytes(b"fixture")
        self.manifest={"schema":"michelslab-windows-native-webview2-v2","status":"PASS","source_commit":SHA,
                       "setup_sha256":sha(self.windows / f"MichelsLife-Setup-v{VERSION}.exe"),
                       "installed_executable_sha256":sha(self.windows / f"MichelsLife-Portable-v{VERSION}.exe"),"onboarding_confirmed":True,"unexpected_dialog":False,
                       "checks":["fresh-onboarding-confirmed-and-persisted","synthetic-alarm-created","synthetic-alarm-persisted-after-reload"],"captures":[]}
        for i,(viewport,w,h) in enumerate((("wide",1500,950),("compact",1200,800))):
            for j,surface in enumerate(("home","about")):
                name=f"windows-{viewport}-{surface}.png"
                path=self.visual/name
                png(path,w,h,i*2+j)
                self.manifest["captures"].append({"surface":surface,"viewport":viewport,"path":name,
                     "width":w,"height":h,"sha256":sha(path),"capture_method":"native-webview2-capturepreview","pid":10,"hwnd":20})
        self.manifest["resize_metrics"]=[
            dict(viewport=slot,requestedWidth=w+16,requestedHeight=h+39,
                 actualWindowWidth=w+16,actualWindowHeight=h+39,webWidth=w,webHeight=h,
                 viewportWidth=w,viewportHeight=h,workWidth=1920,workHeight=1040,dpi=96,windowState="Normal")
            for slot,w,h in (("wide",1500,950),("compact",1200,800))]
        self.manifest["about_metrics"]=[
            dict(pane=True,avatar=True,lab=True,product=True,author=True,
                 productInViewport=True,portraitInViewport=True,
                 portrait=dict(width=1440,height=1920,renderWidth=210,renderHeight=280),
                 labSize=dict(width=2172,height=724,renderWidth=132,renderHeight=44),
                 productSize=dict(width=300,height=113,renderWidth=352,renderHeight=118),
                 socialCount=5,socialIcons=5,viewportWidth=w,viewportHeight=h)
            for w,h in ((1500,950),(1200,800))]
        self.display={"schema":"michelslab-native-display-preflight-v1","status":"PASS",
                      "final":{"width":1920,"height":1080,"workWidth":1920,"workHeight":1040}}
        self.write_display()
        self.write_manifest()
        self.migration={"schema":"michelslab-windows-upgrade-v1","status":"PASS","source_commit":SHA,"from_version":"3.0.235","prior_release_tag":ANDROID,"to_version":VERSION,
                        "candidate_setup_sha256":sha(self.windows / f"MichelsLife-Setup-v{VERSION}.exe"),"prior_setup_sha256":"2c60bfaeed2a857cf3e9352c992d11945e3cb7b473dcc3b52a508c6f5fafab51",
                        "synthetic_backup_sha256":"d"*64,"profile_files_verified":3,
                        "checks":["prior-stable-installed-and-launched","in-place-upgrade-preserves-prior-profile-bytes","synthetic-backup-preserved","upgraded-executable-launched","synthetic-backup-survives-relaunch","uninstall-preserves-synthetic-backup"]}
        self.write_migration()
        for name in ("prior-launch.txt","upgraded-launch.txt"):
            (self.upgrade/name).write_text("LAUNCH PASS: fixture\nMINIMIZE/RELAUNCH PASS: fixture")
    def write_migration(self):
        (self.upgrade/"upgrade-manifest.json").write_text(json.dumps(self.migration))
    def tearDown(self):
        self.tmp.cleanup()
    def write_display(self):
        (self.visual/"display-preflight.json").write_text(json.dumps(self.display))
    def test_missing_display_preflight_rejected(self):
        (self.visual/"display-preflight.json").unlink()
        with self.assertRaisesRegex(ValueError,"missing real display"): self.run_verify()
    def test_failed_display_preflight_rejected(self):
        self.display["status"]="FAIL";self.write_display()
        with self.assertRaisesRegex(ValueError,"preflight not accepted"): self.run_verify()
    def test_identical_css_viewports_rejected(self):
        self.manifest["resize_metrics"][1]["viewportWidth"]=1500
        self.manifest["resize_metrics"][1]["viewportHeight"]=950
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"CSS viewport separation"): self.run_verify()
    def test_wrong_webview_dimensions_rejected(self):
        self.manifest["resize_metrics"][1]["webWidth"]=1201
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"dimensions disagree"): self.run_verify()
    def write_manifest(self):
        (self.visual/"manifest.json").write_text(json.dumps(self.manifest))
    def run_verify(self):
        verify(self.windows,self.visual,self.upgrade,self.dist,VERSION,SHA,123,ANDROID)
    def test_exact_package_and_native_proof(self):
        self.run_verify()
        self.assertEqual(len(list(self.dist.iterdir())),9)
        p=json.loads((self.dist/"release-provenance.json").read_text())
        self.assertEqual(p["preserve_android_latest"],ANDROID)
        self.assertEqual(len(p["assets_sha256"]),8)
    def test_blank_capture_with_valid_crc_and_updated_hash_rejected(self):
        c = self.manifest["captures"][0]
        p = self.visual/c["path"]
        png(p,c["width"],c["height"],7,blank=True)
        c["sha256"]=sha(p); self.write_manifest()
        with self.assertRaisesRegex(ValueError,"visually near-uniform"): self.run_verify()
    def test_crc_valid_nondecodable_capture_rejected(self):
        c = self.manifest["captures"][0]
        p = self.visual/c["path"]
        png(p,c["width"],c["height"],7,corrupt=True)
        c["sha256"]=sha(p); self.write_manifest()
        with self.assertRaisesRegex(ValueError,"PNG decode failed"): self.run_verify()
    def test_small_capture_rejected(self):
        p=self.visual/"tiny.png"
        png(p,640,480,7,blank=True)
        with self.assertRaisesRegex(ValueError,"implausibly small"): png_dimensions(p)
    def test_old_false_green_about_manifest_rejected(self):
        for m in self.manifest["about_metrics"]:
            m.pop("productInViewport")
            m.pop("portraitInViewport")
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"identity outside viewport"): self.run_verify()
    def test_offscreen_product_rejected(self):
        self.manifest["about_metrics"][0]["productInViewport"]=False
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"identity outside viewport"): self.run_verify()
    def test_offscreen_portrait_rejected(self):
        self.manifest["about_metrics"][1]["portraitInViewport"]=False
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"identity outside viewport"): self.run_verify()
    def test_non_boolean_visibility_rejected(self):
        self.manifest["about_metrics"][0]["productInViewport"]=1
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"identity outside viewport"): self.run_verify()
    def test_missing_about_identity_rejected(self):
        self.manifest.pop("about_metrics")
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"About identity metrics missing"): self.run_verify()
    def test_single_about_identity_rejected(self):
        self.manifest["about_metrics"].pop()
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"About identity metrics missing"): self.run_verify()
    def test_hidden_about_identity_rejected(self):
        self.manifest["about_metrics"][1]["author"]=False
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"About identity incomplete"): self.run_verify()
    def test_wrong_portrait_rejected(self):
        self.manifest["about_metrics"][0]["portrait"]["width"]=1439
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"canonical portrait missing"): self.run_verify()
    def test_missing_brand_mark_rejected(self):
        self.manifest["about_metrics"][0]["labSize"]["renderWidth"]=0
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"About logo missing"): self.run_verify()
    def test_missing_social_label_or_icon_rejected(self):
        self.manifest["about_metrics"][1]["socialIcons"]=4
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"social labels/icons missing"): self.run_verify()
    def test_swapped_about_viewports_rejected(self):
        self.manifest["about_metrics"].reverse()
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"About viewport mismatch"): self.run_verify()
    def test_wrong_source(self):
        self.manifest["source_commit"]="c"*40
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"candidate mismatch"): self.run_verify()
    def test_failed_visual_gate(self):
        self.manifest["status"]="FAIL"
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"not accepted"): self.run_verify()
    def test_tampered_png(self):
        p=self.visual/self.manifest["captures"][0]["path"]
        p.write_bytes(p.read_bytes()[:-1])
        self.manifest["captures"][0]["sha256"]=sha(p)
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"truncated"): self.run_verify()
    def test_duplicate_capture(self):
        self.manifest["captures"][1]=self.manifest["captures"][0]
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"duplicate"): self.run_verify()
    def test_tampered_exe(self):
        p=self.windows/f"MichelsLife-Setup-v{VERSION}.exe"
        p.write_bytes(p.read_bytes()+b"x")
        with self.assertRaisesRegex(ValueError,"checksum mismatch"): self.run_verify()
    def test_installed_payload_must_match_portable(self):
        self.manifest["installed_executable_sha256"]="b"*64
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"differs from canonical"): self.run_verify()
    def test_semantic_runtime_persistence_required(self):
        self.manifest["checks"]=[]
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"): self.run_verify()
    def test_old_or_missing_onboarding_proof_rejected(self):
        self.manifest.pop("onboarding_confirmed")
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"onboarding confirmation proof"): self.run_verify()
    def test_unexpected_dialog_never_accepted(self):
        self.manifest["unexpected_dialog"]=True
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"onboarding confirmation proof"): self.run_verify()
    def test_duplicate_runtime_checkpoint_rejected(self):
        self.manifest["checks"].append("synthetic-alarm-created")
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"): self.run_verify()
    def test_duplicate_upgrade_checkpoint_rejected(self):
        self.migration["checks"].append(self.migration["checks"][0])
        self.write_migration()
        with self.assertRaisesRegex(ValueError,"upgrade checks incomplete"): self.run_verify()
    def test_browser_surrogate_rejected(self):
        self.manifest["captures"][0]["capture_method"]="headless-browser"
        self.write_manifest()
        with self.assertRaisesRegex(ValueError,"unexpected capture source"): self.run_verify()
    def test_failed_upgrade_proof_rejected(self):
        self.migration["status"]="FAIL"
        self.write_migration()
        with self.assertRaisesRegex(ValueError,"upgrade proof not accepted"): self.run_verify()
    def test_wrong_upgrade_setup_rejected(self):
        self.migration["candidate_setup_sha256"]="a"*64
        self.write_migration()
        with self.assertRaisesRegex(ValueError,"upgrade Setup mismatch"): self.run_verify()
    def test_wrong_predecessor_version_rejected(self):
        self.migration["from_version"]="3.0.234"
        self.write_migration()
        with self.assertRaisesRegex(ValueError,"source/version mismatch"): self.run_verify()
    def test_wrong_predecessor_digest_rejected(self):
        self.migration["prior_setup_sha256"]="c"*64
        self.write_migration()
        with self.assertRaisesRegex(ValueError,"prior public Setup digest mismatch"): self.run_verify()
    def test_upgrade_must_preserve_existing_profile(self):
        self.migration["profile_files_verified"]=0
        self.write_migration()
        with self.assertRaisesRegex(ValueError,"profile byte proof missing"): self.run_verify()
    def test_upgrade_missing_uninstall_preservation_rejected(self):
        self.migration["checks"].pop()
        self.write_migration()
        with self.assertRaisesRegex(ValueError,"upgrade checks incomplete"): self.run_verify()
    def test_workflow_preserves_android_latest(self):
        text=Path(".github/workflows/publish-life-windows-only-destination.yml").read_text()
        self.assertIn("--draft=false --latest=false",text)
        self.assertIn("--draft --latest=false",text)
        self.assertIn("cmp -s",text)
        self.assertIn("source_sha",text)
        self.assertNotIn("--clobber",text)
        self.assertNotIn("MichelsLife-Android-Direct-v0.2.24.apk",text)
        self.assertIn("(.assets|length)==9",text)
        self.assertNotIn("assemble_windows_update_unified.py",text)
        self.assertIn("android_feed",text)
        self.assertIn("select_windows",text)
        self.assertNotIn("apksigner",text)

if __name__=="__main__":
    unittest.main()
