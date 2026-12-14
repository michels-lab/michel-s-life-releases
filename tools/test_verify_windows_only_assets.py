import hashlib
import json
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from verify_windows_only_assets import verify, png_dimensions, UPGRADE_PINS, PRIOR_EXE_PINS, MINI_CHECKS, COMPLETION_CHECKS, OWNER_POLISH_CHECKS, RECOVERY_CHECKS, RESTART_CHECKS, MINI_COMMAND_CHECK, PALETTE_TEMPORAL_CHECK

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
        workflow=Path(".github/workflows/publish-life-windows-only-destination.yml").read_text()
        transaction=Path("tools/publish_windows_transaction.py").read_text()
        self.assertIn("tools/publish_windows_transaction.py --dist dist --notes notes.md",workflow)
        self.assertIn('"draft":True,"prerelease":False,"make_latest":"false"',transaction)
        self.assertIn('"draft":False,"make_latest":"false"',transaction)
        self.assertIn("expected_files(target,version)==files",transaction)
        self.assertIn("source_sha",workflow)
        self.assertNotIn("--clobber",workflow+transaction)
        self.assertNotIn("MichelsLife-Android-Direct-v0.2.24.apk",workflow+transaction)
        self.assertIn("android_feed",workflow+transaction)
        self.assertIn("select_windows",transaction)
        self.assertNotIn("assemble_windows_update_unified.py",workflow)
        self.assertNotIn("apksigner",workflow+transaction)


class NextWindowsTests(unittest.TestCase):
    def setUp(self):
        self.f=VerifyTests("test_exact_package_and_native_proof")
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        f=self.f
        for kind in ("Setup-","Portable-",""):
            old=f"MichelsLife-{kind}v3.0.236.exe";new=f"MichelsLife-{kind}v3.0.237.exe"
            (f.windows/old).rename(f.windows/new)
            (f.windows/(old+".sha256")).unlink()
            (f.windows/(new+".sha256")).write_text(f"{sha(f.windows/new)}  {new}\n")
        f.manifest["checks"]+=sorted(MINI_CHECKS | COMPLETION_CHECKS)
        f.manifest["startup_metrics"]={k:True for k in ("coverPainted","coverFrontmostBeforeNavigation","defaultBackgroundMatched","releasedAfterReady","coverDisposed")}
        f.manifest["startup_metrics"]["elapsedMs"]=2600
        from PIL import Image, ImageDraw
        image=Image.new("RGB",(308,142),(16,23,40))
        draw=ImageDraw.Draw(image);draw.rectangle((177,59,290,93),fill=(117,228,255))
        for i in range(20):draw.rectangle((17+i*5,60,20+i*5,90),fill=(180+i*3,220,235))
        mini=f.visual/"windows-mini-pomodoro.png";image.save(mini,compress_level=0)
        f.manifest["mini_capture"]=dict(path=mini.name,capture_method="native-composited-screen",width=308,height=142,sha256=sha(mini))
        notice=Image.new("RGB",(360,160),(16,23,40))
        draw=ImageDraw.Draw(notice);draw.rectangle((16,119,175,149),fill=(117,228,255))
        for i in range(24):draw.rectangle((17+i*9,39,21+i*9,64),fill=(180+i*2,220,235))
        completion=f.visual/"windows-focus-completion.png";notice.save(completion,compress_level=0)
        f.manifest["focus_completion_capture"]=dict(path=completion.name,capture_method="native-composited-screen",width=360,height=160,sha256=sha(completion))
        f.write_manifest()
        f.migration.update(from_version="3.0.236",prior_release_tag="v3.0.236",to_version="3.0.237",
            prior_setup_sha256=UPGRADE_PINS["3.0.237"][2])
        f.migration["checks"].append("upgraded-startup-samples-clean")
        self.cold=f.visual/"cold-startup-frames.json";self.prior=f.upgrade/"prior-startup-frames.json";self.warm=f.upgrade/"upgraded-startup-frames.json"
        self.sample(self.cold,f.manifest["installed_executable_sha256"])
        self.sample(self.prior,PRIOR_EXE_PINS["3.0.237"],white=True)
        self.sample(self.warm,f.manifest["installed_executable_sha256"])
        f.migration.update(prior_startup_frame_sha256=sha(self.prior),candidate_startup_frame_sha256=sha(self.warm));f.write_migration()
    def sample(self,path,exe,white=False):
        samples=[dict(ms=1000+i*80,kind=("white" if white and i==0 else "cover" if i<5 else "content"),valid=96,distinct=(1 if i<5 else 15)) for i in range(15)]
        path.write_text(json.dumps(dict(schema="michelslab-windows-startup-samples-v1",executable_sha256=exe,sample_count=15,
            white_count=int(white),black_count=0,content_count=10,max_gap_ms=80,coverage_ok=True,clean=not white,samples=samples)))
    def run_next(self):
        f=self.f;verify(f.windows,f.visual,f.upgrade,f.dist,"3.0.237",SHA,123,ANDROID)
    def test_next_exact_and_previous_still_supported(self):
        self.run_next()
        p=json.loads((self.f.dist/"release-provenance.json").read_text())
        self.assertEqual(len(list(self.f.dist.iterdir())),9)
        self.assertEqual(p["upgrade_from_public_tag"],"v3.0.236")
        self.assertEqual(p["native_mini_capture_sha256"],self.f.manifest["mini_capture"]["sha256"])
        self.assertEqual(p["native_focus_completion_capture_sha256"],self.f.manifest["focus_completion_capture"]["sha256"])
    def test_old_mini_only_evidence_rejected(self):
        self.f.manifest["checks"]=[c for c in self.f.manifest["checks"] if c not in COMPLETION_CHECKS]
        self.f.manifest.pop("focus_completion_capture")
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_next()
    def test_missing_notice_capture_rejected(self):
        self.f.manifest.pop("focus_completion_capture");self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"completion capture missing"):self.run_next()
    def test_notice_wrong_hash_rejected(self):
        self.f.manifest["focus_completion_capture"]["sha256"]="b"*64;self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"completion capture digest"):self.run_next()
    def test_notice_browser_capture_rejected(self):
        self.f.manifest["focus_completion_capture"]["capture_method"]="headless-browser";self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"completion capture missing"):self.run_next()
    def test_notice_wrong_dimensions_rejected(self):
        self.f.manifest["focus_completion_capture"]["width"]=361;self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"completion capture dimensions"):self.run_next()
    def test_notice_missing_break_checkpoint_rejected(self):
        self.f.manifest["checks"].remove("native-focus-completion-single-event-and-break-distinction");self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_next()
    def test_startup_returning_to_cover_rejected(self):
        m=json.loads(self.cold.read_text());m["samples"][-1]["kind"]="cover";m["content_count"]-=1
        self.cold.write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError,"coverage or verdict invalid"):self.run_next()
    def test_notice_unrelated_render_rejected(self):
        from PIL import Image, ImageDraw
        path=self.f.visual/"windows-focus-completion.png"
        im=Image.new("RGB",(360,160),(100,60,30));ImageDraw.Draw(im).rectangle((0,0,179,159),fill=(230,220,200))
        im.save(path,compress_level=0)
        self.f.manifest["focus_completion_capture"]["sha256"]=sha(path);self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"completion brand colors"):self.run_next()
    def test_missing_mini_rejected(self):
        self.f.manifest.pop("mini_capture");self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"mini capture missing"):self.run_next()
    def test_missing_close_check_rejected(self):
        self.f.manifest["checks"].remove("native-floating-focus-close-keeps-app-and-session");self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_next()
    def test_browser_mini_rejected(self):
        self.f.manifest["mini_capture"]["capture_method"]="headless-browser";self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"mini capture missing"):self.run_next()
    def test_false_lifecycle_rejected(self):
        self.f.manifest["startup_metrics"]["coverPainted"]=1;self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"lifecycle proof"):self.run_next()
    def test_white_candidate_rejected(self):
        self.sample(self.cold,self.f.manifest["installed_executable_sha256"],white=True)
        with self.assertRaisesRegex(ValueError,"white/black flash"):self.run_next()
    def test_summary_forgery_rejected(self):
        m=json.loads(self.cold.read_text());m["white_count"]=3;self.cold.write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError,"summary inconsistent"):self.run_next()
    def test_warm_wrong_executable_rejected(self):
        self.sample(self.warm,"b"*64)
        with self.assertRaisesRegex(ValueError,"executable mismatch"):self.run_next()
    def test_migration_sample_hash_rejected(self):
        self.f.migration["candidate_startup_frame_sha256"]="b"*64;self.f.write_migration()
        with self.assertRaisesRegex(ValueError,"manifest digest mismatch"):self.run_next()

class RecoveryWindowsTests(unittest.TestCase):
    version="3.0.238"
    prior="3.0.237"
    def setUp(self):
        self.base=NextWindowsTests("test_next_exact_and_previous_still_supported")
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.f=self.base.f
        f=self.f
        for kind in ("Setup-","Portable-",""):
            old=f"MichelsLife-{kind}v3.0.237.exe";new=f"MichelsLife-{kind}v{self.version}.exe"
            (f.windows/old).rename(f.windows/new)
            (f.windows/(old+".sha256")).unlink()
            (f.windows/(new+".sha256")).write_text(f"{sha(f.windows/new)}  {new}\n")
        f.manifest["checks"]+=sorted(OWNER_POLISH_CHECKS | RECOVERY_CHECKS | {MINI_COMMAND_CHECK,PALETTE_TEMPORAL_CHECK})
        self.palette_path=f.visual/"palette-temporal.json"
        self.palette_raw=dict(status="PASS",frames=600,brandFrames=600,headingFrames=400,badFrames=0,elapsedMs=12000,maxGapMs=50,firstBad=None)
        self.palette_path.write_text(json.dumps(self.palette_raw))
        f.manifest["palette_temporal"]=dict(path=self.palette_path.name,sha256=sha(self.palette_path),
            frames=600,brand_frames=600,heading_frames=400,bad_frames=0,elapsed_ms=12000,max_gap_ms=50)
        f.manifest["recovery_restart"]=dict(first_pid=10,second_pid=11,profile_removed_before_restart=True,
                                           profile_recreated=True,checks=list(RESTART_CHECKS))
        f.manifest["interruption"]=dict(pid=10,forced_termination=True,exit_code=-1,stage_verified_before_stop=True)
        f.manifest["startup_metrics"]["officialBrandPainted"]=True
        from PIL import Image, ImageDraw
        im=Image.new("RGB",(640,480),(16,23,40))
        draw=ImageDraw.Draw(im)
        for i in range(32):
            draw.rectangle((170+i*9,160,176+i*9,330),fill=(130+i,180,230))
        brand=f.visual/"windows-startup-brand.png";im.save(brand,compress_level=0)
        f.manifest["startup_brand_capture"]=dict(path=brand.name,capture_method="native-composited-screen",width=640,height=480,sha256=sha(brand))
        f.write_manifest()
        f.migration.update(from_version=self.prior,prior_release_tag="v"+self.prior,to_version=self.version,
                           prior_setup_sha256=UPGRADE_PINS[self.version][2])
        self.base.sample(self.base.prior,PRIOR_EXE_PINS[self.version])
        f.migration["prior_startup_frame_sha256"]=sha(self.base.prior)
        f.migration.update(stage="complete",candidate_portable_sha256=f.manifest["installed_executable_sha256"])
        f.write_migration()
        self.stage_path=f.upgrade/"upgrade-stage.json"
        self.stage=dict(schema="michelslab-windows-upgrade-stage-v1",source_commit=SHA,stage="complete",
                        pid=123,updated_utc="2026-12-10T14:00:00.1234567Z")
        self.stage_path.write_text(json.dumps(self.stage))
    def run_recovery(self):
        f=self.f;verify(f.windows,f.visual,f.upgrade,f.dist,self.version,SHA,123,ANDROID)
    def test_exact_recovery_candidate(self):
        self.run_recovery()
        p=json.loads((self.f.dist/"release-provenance.json").read_text())
        self.assertEqual(p["upgrade_from_public_tag"],"v"+self.prior)
        self.assertEqual(p["native_recovery_checks"],sorted(RECOVERY_CHECKS))
        self.assertEqual(p["native_recovery_restart"],self.f.manifest["recovery_restart"])
        self.assertEqual(p["native_interruption"],self.f.manifest["interruption"])
        self.assertEqual(p["native_startup_brand_capture_sha256"],self.f.manifest["startup_brand_capture"]["sha256"])
        self.assertEqual(len(list(self.f.dist.iterdir())),9)
    def test_complete_upgrade_stage_and_payload_are_mandatory(self):
        self.stage_path.unlink()
        with self.assertRaisesRegex(ValueError,"stage receipt missing"):self.run_recovery()
        for changes in ({"schema":"other"},{"source_commit":"b"*40},{"stage":"candidate-launch"},
                        {"pid":True},{"pid":0},{"updated_utc":"yesterday"},{"updated_utc":"2026-12-10T14:00:00"}):
            with self.subTest(changes=changes):
                self.stage_path.write_text(json.dumps({**self.stage,**changes}))
                with self.assertRaisesRegex(ValueError,"upgrade stage"):self.run_recovery()
                self.assertFalse(self.f.dist.exists())
        self.stage_path.write_text(json.dumps(self.stage))
        self.f.migration["stage"]="candidate-launch";self.f.write_migration()
        with self.assertRaisesRegex(ValueError,"stage identity"):self.run_recovery()
        self.f.migration["stage"]="complete"
        self.f.migration["candidate_portable_sha256"]="b"*64;self.f.write_migration()
        with self.assertRaisesRegex(ValueError,"Portable payload mismatch"):self.run_recovery()
    def test_known_mini_extension_only_and_provenance(self):
        original=list(self.f.manifest["checks"])
        for checks in (original+["unknown"], original+[MINI_COMMAND_CHECK,MINI_COMMAND_CHECK],
                       original[1:], [c for c in original if c!=MINI_COMMAND_CHECK],
                       [c for c in original if c!=PALETTE_TEMPORAL_CHECK]):
            self.f.manifest["checks"]=checks;self.f.write_manifest()
            with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
        self.f.manifest["checks"]=original;self.f.write_manifest()
        self.run_recovery()
        p=json.loads((self.f.dist/"release-provenance.json").read_text())
        self.assertEqual(p["native_mini_command_checks"],[MINI_COMMAND_CHECK])
        self.assertEqual(p["installed_upgrade_stage_sha256"],sha(self.stage_path))
        self.assertEqual(p["native_palette_temporal"],self.f.manifest["palette_temporal"])
    def test_palette_temporal_rejects_missing_and_tampered_artifact(self):
        original=self.f.manifest.pop("palette_temporal")
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"palette temporal"):self.run_recovery()
        self.f.manifest["palette_temporal"]=original;self.f.write_manifest()
        self.palette_path.write_text("{}")
        with self.assertRaisesRegex(ValueError,"palette temporal artifact"):self.run_recovery()
    def test_palette_temporal_rejects_false_or_inconsistent_proof(self):
        original=dict(self.f.manifest["palette_temporal"])
        for field,value in (("frames",49),("heading_frames",601),("bad_frames",1),("elapsed_ms",9999),("max_gap_ms",1501),("brand_frames",True)):
            self.f.manifest["palette_temporal"]={**original,field:value};self.f.write_manifest()
            with self.assertRaisesRegex(ValueError,"palette temporal"):self.run_recovery()
        for raw in ({**self.palette_raw,"status":"FAIL"},{**self.palette_raw,"firstBad":["synthetic mismatch"]},
                    {**self.palette_raw,"frames":601}):
            self.palette_path.write_text(json.dumps(raw))
            self.f.manifest["palette_temporal"]={**original,"sha256":sha(self.palette_path)};self.f.write_manifest()
            with self.assertRaisesRegex(ValueError,"palette temporal"):self.run_recovery()
    def test_each_new_checkpoint_is_required(self):
        checks=list(self.f.manifest["checks"])
        for check in sorted(OWNER_POLISH_CHECKS | RECOVERY_CHECKS | {MINI_COMMAND_CHECK,PALETTE_TEMPORAL_CHECK}):
            with self.subTest(check=check):
                self.f.manifest["checks"]=[c for c in checks if c!=check]
                self.f.write_manifest()
                with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
                self.assertFalse(self.f.dist.exists())
    def test_prior_manifest_without_exact_consent_and_mini_checkpoint_is_rejected(self):
        # Actual 2035837a PR added exactly these checks. Do not silently
        # accept arbitrary extra names or the older complete proof.
        missing={"native-device-alarm-local-copy-explicit-cancel-and-consent",
                 "native-device-alarm-stale-consent-rejected",
                 "native-mini-close-checkpoint-suspension-preserves-session"}
        self.assertTrue(missing.issubset(set(self.f.manifest["checks"])))
        self.f.manifest["checks"]=[x for x in self.f.manifest["checks"] if x not in missing]
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
    def test_prior_complete_recovery_without_actual_dialogs_is_not_238_release_evidence(self):
        # Explicitly reject the previous all-green installed manifest: direct
        # synthetic restore and store checks do not prove the user's real dialogs.
        missing={"native-recovery-board-dialog-cancel-restore-safety-point",
                 "native-recovery-resume-warning-default-no-explicit-yes",
                 "native-recovery-exit-warning-default-no-explicit-yes"}
        self.assertTrue(missing.issubset(set(self.f.manifest["checks"])))
        self.f.manifest["checks"]=[x for x in self.f.manifest["checks"] if x not in missing]
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
    def test_previous_manifest_without_first_write_preference_and_domain_evidence_rejected(self):
        # The previous complete installed report did not prove these P0 paths.
        missing={"native-recovery-preference-only-resume",
                 "native-recovery-first-write-two-generations",
                 "native-recovery-domain-records-restored"}
        self.assertTrue(missing.issubset(set(self.f.manifest["checks"])))
        self.f.manifest["checks"]=[x for x in self.f.manifest["checks"] if x not in missing]
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
    def test_previous_manifest_cannot_certify_current_recovery(self):
        # Hard-code the earlier evidence schema, independently of RECOVERY_CHECKS:
        # an old successful native run is not proof of archived/confirmed resume.
        previous_recovery={"native-recovery-two-verified-generations",
                           "native-webview-storage-clean-freezes-recovery",
                           "native-recovery-canonical-restore-and-reload",
                           "native-device-alarm-recovery-disabled-and-reloaded"}
        self.f.manifest["checks"]=[c for c in self.f.manifest["checks"]
                                    if c not in RECOVERY_CHECKS or c in previous_recovery]
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
    def test_prior_palette_and_audio_manifests_cannot_certify_converged_recovery(self):
        added={"native-device-alarm-damaged-selection-explicit-recovery","native-inactive-account-vaults-archived","native-inactive-account-vaults-survive-clean","native-inactive-account-vaults-survive-full-profile-restart"}
        original=list(self.f.manifest["checks"])
        self.assertTrue(added.issubset(set(original)))
        # A prior green candidate predates these real installed checks.
        self.f.manifest["checks"]=[c for c in original if c not in added]
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
        self.f.manifest["checks"]=original
        self.f.manifest["recovery_restart"]["checks"]=[c for c in RESTART_CHECKS if c!="native-inactive-account-vaults-survive-full-profile-restart"]
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"restart proof incomplete"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
    def test_previous_manifest_without_device_language_recovery_rejected(self):
        old={"native-device-language-explicit-choice-persisted","native-device-language-localstorage-clean-recovery","native-device-language-full-profile-restart"}
        self.f.manifest["checks"]=[x for x in self.f.manifest["checks"] if x not in old]
        self.f.manifest["recovery_restart"]["checks"]=list(RESTART_CHECKS[:-1])
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
    def test_missing_exact_board_export_or_alarm_external_roundtrip_rejected(self):
        original=list(self.f.manifest["checks"])
        for required in ("native-recovery-exact-content-selection-and-export","native-device-alarm-external-roundtrip-disabled-idempotent","native-device-alarm-schedule-dialog-compact-cancel-export-import"):
            with self.subTest(required=required):
                self.f.manifest["checks"]=[x for x in original if x != required]
                self.f.write_manifest()
                with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
                self.assertFalse(self.f.dist.exists())
        self.f.manifest["checks"]=original
    def test_prior_audio_manifest_without_integrity_isolation_and_export_rejected(self):
        old={"native-device-audio-same-metadata-conflicts-preserved","native-device-focus-damaged-neighbor-isolated","native-device-focus-export-dialog-cancel-save-verified","native-device-alarm-export-dialog-cancel-save-verified"}
        original=list(self.f.manifest["checks"])
        for required in old:
            with self.subTest(required=required):
                self.f.manifest["checks"]=[x for x in original if x != required]
                self.f.write_manifest()
                with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
                self.assertFalse(self.f.dist.exists())
        self.f.manifest["checks"]=original
    def test_aggregate_archive_pass_without_step_evidence_rejected(self):
        old={"native-device-audio-archive-cancel-keeps-selected","native-device-audio-archive-first-restore-verified"}
        self.f.manifest["checks"]=[x for x in self.f.manifest["checks"] if x not in old]
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
    def test_prior_audio_manifest_without_archive_selection_rejected(self):
        old={"native-device-audio-archive-confirm-cancel-restore","native-device-audio-archive-reuses-generations-and-keeps-schedules"}
        self.f.manifest["checks"]=[x for x in self.f.manifest["checks"] if x not in old]
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
    def test_prior_recovery_manifest_without_audio_evidence_rejected(self):
        old={"native-device-audio-import-and-legacy-migration","native-device-audio-idb-clean-recovery","native-device-audio-full-profile-restart"}
        self.f.manifest["checks"]=[x for x in self.f.manifest["checks"] if x not in old]
        self.f.manifest["recovery_restart"]["checks"]=list(RESTART_CHECKS[:-1])
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"persistence proof missing"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
    def test_prior_recovery_manifest_without_restart_rejected(self):
        proof=self.f.manifest.pop("recovery_restart")
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"restart provenance missing"):self.run_recovery()
        self.assertFalse(self.f.dist.exists())
    def test_interruption_requires_exact_forced_process_and_stage(self):
        proof=dict(self.f.manifest["interruption"])
        for changes in (None,{"pid":11},{"pid":True},{"forced_termination":False},{"exit_code":0},{"exit_code":True},{"stage_verified_before_stop":False}):
            with self.subTest(changes=changes):
                if changes is None:self.f.manifest.pop("interruption",None)
                else:self.f.manifest["interruption"]={**proof,**changes}
                self.f.write_manifest()
                with self.assertRaisesRegex(ValueError,"native interruption"):self.run_recovery()
                self.assertFalse(self.f.dist.exists())
        self.f.manifest["interruption"]=proof
    def test_restart_requires_distinct_capture_bound_processes(self):
        proof=dict(self.f.manifest["recovery_restart"])
        for changes in ({"second_pid":10},{"first_pid":999},{"first_pid":True},{"second_pid":0}):
            with self.subTest(changes=changes):
                self.f.manifest["recovery_restart"]={**proof,**changes};self.f.write_manifest()
                with self.assertRaisesRegex(ValueError,"restart process identity"):self.run_recovery()
    def test_restart_requires_full_cleanup_and_exact_checks(self):
        proof=dict(self.f.manifest["recovery_restart"])
        for changes in ({"profile_removed_before_restart":False},{"profile_recreated":False},
                        {"checks":[RESTART_CHECKS[0],RESTART_CHECKS[0]]},{"checks":[RESTART_CHECKS[0]]},{"checks":list(RESTART_CHECKS[:-1])}):
            with self.subTest(changes=changes):
                self.f.manifest["recovery_restart"]={**proof,**changes};self.f.write_manifest()
                with self.assertRaisesRegex(ValueError,"restart proof incomplete"):self.run_recovery()
    def test_brand_lifecycle_required(self):
        self.f.manifest["startup_metrics"]["officialBrandPainted"]=False
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"official startup brand"):self.run_recovery()
    def test_wrong_brand_hash_rejected(self):
        self.f.manifest["startup_brand_capture"]["sha256"]="b"*64
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"startup brand capture digest"):self.run_recovery()
    def test_browser_brand_rejected(self):
        self.f.manifest["startup_brand_capture"]["capture_method"]="headless-browser"
        self.f.write_manifest()
        with self.assertRaisesRegex(ValueError,"native startup brand capture"):self.run_recovery()
    def test_brand_duplicate_home_capture_rejected(self):
        from shutil import copyfile
        f=self.f
        capture=f.manifest["captures"][0]
        copyfile(f.visual/capture["path"],f.visual/"windows-startup-brand.png")
        f.manifest["startup_brand_capture"].update(width=capture["width"],height=capture["height"],sha256=capture["sha256"])
        f.write_manifest()
        with self.assertRaisesRegex(ValueError,"startup brand capture"):self.run_recovery()
    def test_wrong_predecessor_executable_rejected(self):
        self.base.sample(self.base.prior,PRIOR_EXE_PINS["3.0.237"])
        self.f.migration["prior_startup_frame_sha256"]=sha(self.base.prior)
        self.f.write_migration()
        with self.assertRaisesRegex(ValueError,"executable"):self.run_recovery()

class HorizontalWindowsTests(RecoveryWindowsTests):
    version="3.0.239"
    prior="3.0.238"
    def setUp(self):
        super().setUp()
        from PIL import Image,ImageDraw
        f=self.f
        f.manifest["startup_metrics"].update(installLanguage="en",developerCredit="Developed by",
            startupBrandDpi=96,startupCompactBrandDpi=96)
        f.manifest["startup_spanish_metrics"]={**f.manifest["startup_metrics"],
            "installLanguage":"es","developerCredit":"Desarrollado por"}
        for key,filename,width,height,lang in (
                ("startup_brand_capture","windows-startup-brand.png",1000,700,"en"),
                ("startup_brand_compact_capture","windows-startup-brand-compact.png",800,600,"en"),
                ("startup_brand_spanish_capture","windows-startup-brand-es.png",1000,700,"es"),
                ("startup_brand_spanish_compact_capture","windows-startup-brand-es-compact.png",800,600,"es")):
            im=Image.new("RGB",(width,height),(5,8,22));draw=ImageDraw.Draw(im)
            top=(height-218)/2;cy=top+80
            for center in (width/2-96,width/2+96):
                x=int(center-80);y=int(cy-80)
                for n in range(32):
                    draw.rectangle((x+2*n,y,x+2*n+1,y+159),fill=(120+n,180+n,230))
            draw.text((int(width/2+20),int(top+205)), "Developed by" if lang=="en" else "Desarrollado por",fill=(192,204,227))
            path=f.visual/filename;im.save(path,compress_level=0)
            f.manifest[key]=dict(path=filename,layout="horizontal-v3-equal",language=lang,dpi=96,
                capture_method="native-composited-screen",width=width,height=height,sha256=sha(path))
        f.write_manifest()
    def test_horizontal_requires_both_actual_surfaces(self):
        f=self.f
        for key in ("startup_brand_compact_capture","startup_brand_spanish_capture","startup_brand_spanish_compact_capture"):
            original=f.manifest.pop(key);f.write_manifest()
            with self.assertRaisesRegex(ValueError,"horizontal startup capture identity"):self.run_recovery()
            f.manifest[key]=original
        f.write_manifest();self.run_recovery()
        p=json.loads((f.dist/"release-provenance.json").read_text())
        self.assertEqual(p["native_startup_brand_layout"],"horizontal-v3-equal")
        self.assertEqual(p["native_startup_languages"],["en","es"])
        for suffix in ("compact","spanish","spanish_compact"):
            self.assertEqual(p["native_startup_brand_"+suffix+"_capture_sha256"],
                             f.manifest["startup_brand_"+suffix+"_capture"]["sha256"])
    def test_wrong_language_metadata_rejected(self):
        f=self.f;f.manifest["startup_spanish_metrics"]["developerCredit"]="Developed by";f.write_manifest()
        with self.assertRaisesRegex(ValueError,"native installer language"):self.run_recovery()
    def test_old_layout_rejected(self):
        f=self.f;f.manifest["startup_brand_capture"]["layout"]="horizontal-v2";f.write_manifest()
        with self.assertRaisesRegex(ValueError,"horizontal startup capture identity"):self.run_recovery()
    def test_old_vertical_or_missing_logo_rejected(self):
        from PIL import Image,ImageDraw
        f=self.f;cap=f.manifest["startup_brand_compact_capture"]
        path=f.visual/cap["path"]
        im=Image.new("RGB",(cap["width"],cap["height"]),(5,8,22))
        draw=ImageDraw.Draw(im);draw.rectangle((350,200,438,288),fill=(120,180,230))
        draw.rectangle((377,340,420,383),fill=(100,120,230))
        im.save(path,compress_level=0);cap["sha256"]=sha(path);f.write_manifest()
        with self.assertRaisesRegex(ValueError,"horizontal startup mark absent"):self.run_recovery()
    def test_absent_credit_rejected(self):
        from PIL import Image,ImageDraw
        f=self.f;cap=f.manifest["startup_brand_spanish_compact_capture"];path=f.visual/cap["path"]
        with Image.open(path) as source:im=source.copy()
        top=(cap["height"]-218)/2
        ImageDraw.Draw(im).rectangle((cap["width"]//2,int(top+202),cap["width"]//2+188,int(top+224)),fill=(5,8,22))
        im.save(path,compress_level=0);cap["sha256"]=sha(path);f.write_manifest()
        with self.assertRaisesRegex(ValueError,"localized startup credit missing"):self.run_recovery()

class RuntimeRepairEvidenceTests(unittest.TestCase):
    def setUp(self):
        from verify_windows_only_assets import RUNTIME_REPAIR_FLAGS
        self.receipt={k:True for k in RUNTIME_REPAIR_FLAGS}
        self.receipt.update(status="PASS",frames_sha256="a"*64)
    def test_corrective_version_pins_rejected_public_predecessor(self):
        self.assertEqual(UPGRADE_PINS["3.0.240"],("3.0.239","v3.0.239",
            "e798592a1d2948bbfca592fa293355e5e95f71172d1c5febfcf3cd4d4ea4d0b6"))
        self.assertEqual(PRIOR_EXE_PINS["3.0.240"],
            "3efa4f54b2e8eae4c9b1ca3755d0e0de6564e1a99bcb7c15de0945b5b4c1b7d5")
    def test_exact_240_full_verifier_requires_runtime_repair_and_frames(self):
        fixture=HorizontalWindowsTests("test_horizontal_requires_both_actual_surfaces")
        fixture.version="3.0.240";fixture.prior="3.0.239"
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        f=fixture.f
        with self.assertRaisesRegex(ValueError,"runtime repair evidence"):fixture.run_recovery()
        path=f.upgrade/"runtime-repair-startup-frames.json"
        fixture.base.sample(path,f.manifest["installed_executable_sha256"])
        f.migration["runtime_repair"]=dict(self.receipt,frames_sha256="b"*64)
        f.write_migration()
        with self.assertRaisesRegex(ValueError,"runtime repair frame digest mismatch"):fixture.run_recovery()
        f.migration["runtime_repair"]["frames_sha256"]=sha(path)
        f.write_migration()
        launch=f.upgrade/"runtime-repair-launch.txt"
        launch.write_text("LAUNCH PASS: fixture")
        with self.assertRaisesRegex(ValueError,"runtime repair launch proof missing"):fixture.run_recovery()
        launch.write_text("LAUNCH PASS: fixture\nMINIMIZE/RELAUNCH PASS: fixture")
        fixture.run_recovery()
        provenance=json.loads((f.dist/"release-provenance.json").read_text())
        self.assertEqual(provenance["installed_runtime_repair"],f.migration["runtime_repair"])
    def test_no_runtime_repair_boolean_can_be_faked(self):
        from verify_windows_only_assets import validate_runtime_repair,RUNTIME_REPAIR_FLAGS
        self.assertEqual(validate_runtime_repair(self.receipt),self.receipt)
        for key in RUNTIME_REPAIR_FLAGS:
            for bad in (False,1,"true",None):
                with self.subTest(key=key,bad=bad),self.assertRaisesRegex(ValueError,"runtime repair evidence"):
                    validate_runtime_repair(dict(self.receipt,**{key:bad}))
            missing=dict(self.receipt);missing.pop(key)
            with self.assertRaisesRegex(ValueError,"runtime repair evidence"):validate_runtime_repair(missing)
        for bad in (None,{},dict(self.receipt,status="FAIL"),dict(self.receipt,frames_sha256="wrong")):
            with self.assertRaisesRegex(ValueError,"runtime repair evidence"):validate_runtime_repair(bad)

class ChapterPreparationTests(unittest.TestCase):
    def test_exact_241_pins_and_guard_receipts(self):
        from verify_windows_only_assets import validate_setup_timings, CHAPTER_CHECKS
        self.assertEqual(UPGRADE_PINS["3.0.241"],("3.0.240","v3.0.240",
            "3dc4e2a7bb107c558eca0e4c007e3d22a57a6c2348745d5130c882e005c75e8e"))
        self.assertEqual(PRIOR_EXE_PINS["3.0.241"],"1f881300740b224f9dbb97b93214574bf4cf74d96a266ae46718e40dc23f7859")
        self.assertEqual(CHAPTER_CHECKS,{"native-chapter-decoded-art-retained-wide","native-chapter-decoded-art-retained-compact"})
        rows=[
            dict(label="predecessor",elapsed_ms=8000,exit_code=0,prepare_markers=[]),
            dict(label="locked-target",elapsed_ms=1200,exit_code=7,prepare_markers=["MLV_PREPARE_BEGIN","MLV_PREPARE_BLOCKED_LOCK"]),
            dict(label="candidate",elapsed_ms=7000,exit_code=0,prepare_markers=["MLV_PREPARE_BEGIN","MLV_PREPARE_CLEAR_EXISTING"])
        ]
        self.assertEqual(validate_setup_timings(rows),rows)
        import copy
        for index,key,value in [(1,"exit_code",0),(1,"exit_code",True),(1,"elapsed_ms",30001),
                                (1,"elapsed_ms",0),(1,"elapsed_ms",True),(1,"prepare_markers",[]),
                                (1,"prepare_markers",["MLV_PREPARE_BEGIN","MLV_PREPARE_CLEAR_EXISTING"]),
                                (2,"prepare_markers",["MLV_PREPARE_CLEAR_EXISTING"]),
                                (2,"prepare_markers",["MLV_PREPARE_BEGIN","MLV_PREPARE_BLOCKED_LOCK"]),
                                (2,"elapsed_ms","7000"),(0,"label","candidate")]:
            bad=copy.deepcopy(rows);bad[index][key]=value
            with self.subTest(index=index,key=key,value=value), self.assertRaises(ValueError):
                validate_setup_timings(bad)
        for bad in (None,[],rows[:2],rows[::-1],rows+[rows[2]]):
            with self.assertRaises(ValueError):validate_setup_timings(bad)

class AutomaticClosePreparationTests(unittest.TestCase):
    def test_242_requires_both_running_paths_and_no_foreign_close(self):
        import copy
        from verify_windows_only_assets import validate_auto_close_timings,AUTO_CLOSE_CHECKS
        self.assertEqual(UPGRADE_PINS["3.0.242"],("3.0.241","v3.0.241",
            "c1ee028b50324899e1a7141ec5594d224bac353e9150cd3b85d039919efe0163"))
        self.assertEqual(PRIOR_EXE_PINS["3.0.242"],"5443682c9c4401dda984feeec6776cd29e2c6faebce76791a3e96d17124ea2e2")
        self.assertEqual(len(AUTO_CLOSE_CHECKS),3)
        begin="MLV_PREPARE_BEGIN";clear="MLV_PREPARE_CLEAR_EXISTING";done="MLV_PREPARE_CLOSE_COMPLETED"
        rows=[dict(label=label,exit_code=code,elapsed_ms=5000,prepare_markers=marks) for label,code,marks in [
            ("predecessor",0,[begin,"MLV_PREPARE_CLEAR_ABSENT"]),
            ("locked-target",7,[begin,"MLV_PREPARE_BLOCKED_LOCK"]),
            ("candidate",0,[begin,clear]),("legacy-reinstall",0,[begin,clear]),
            ("running-predecessor",0,[begin,"MLV_PREPARE_CLOSE_REQUESTED_LEGACY",done,clear]),
            ("running-candidate",0,[begin,"MLV_PREPARE_CLOSE_REQUESTED_VERIFIED",done,"MLV_PREPARE_CLOSE_RELEASE_WAIT",clear])]]
        self.assertEqual(validate_auto_close_timings(rows),rows)
        legacy_delayed=copy.deepcopy(rows)
        legacy_delayed[4]["prepare_markers"].insert(-1,"MLV_PREPARE_CLOSE_RELEASE_WAIT")
        self.assertEqual(validate_auto_close_timings(legacy_delayed),legacy_delayed)
        for index,key,value in [(1,"prepare_markers",[begin,"MLV_PREPARE_CLOSE_REQUESTED_LEGACY","MLV_PREPARE_BLOCKED_LOCK"]),
                                (4,"prepare_markers",[begin,clear]),
                                (5,"prepare_markers",[begin,"MLV_PREPARE_CLOSE_REQUESTED_LEGACY",done,clear]),
                                (5,"prepare_markers",[begin,"MLV_PREPARE_CLOSE_REQUESTED_VERIFIED",done,clear]),
                                (4,"prepare_markers",[begin,"MLV_PREPARE_CLOSE_RELEASE_WAIT","MLV_PREPARE_CLOSE_REQUESTED_LEGACY",done,clear]),
                                (4,"prepare_markers",[begin,"MLV_PREPARE_CLOSE_REQUESTED_LEGACY",done,"MLV_PREPARE_CLOSE_RELEASE_WAIT","MLV_PREPARE_CLOSE_RELEASE_WAIT",clear]),
                                (5,"exit_code",7),(4,"elapsed_ms",120001),(5,"elapsed_ms",True)]:
            bad=copy.deepcopy(rows);bad[index][key]=value
            with self.subTest(index=index,key=key,value=value),self.assertRaises(ValueError):
                validate_auto_close_timings(bad)
        for bad in (rows[:3],rows[:-1],rows[::-1],rows+[rows[-1]]):
            with self.assertRaises(ValueError):validate_auto_close_timings(bad)

class AlarmLayout243EvidenceTests(unittest.TestCase):
    def test_243_requires_cooperative_predecessor_and_native_layout_checks(self):
        import copy
        from verify_windows_only_assets import validate_auto_close_timings,auto_close_checks,ALARM_LAYOUT_CHECKS
        self.assertEqual(UPGRADE_PINS["3.0.243"],("3.0.242","v3.0.242","af14576d3994c4c2095c3d6b6a6b012144c4b9607545465a476ae42a4d90e18e"))
        self.assertEqual(PRIOR_EXE_PINS["3.0.243"],"9ab887c69240147c8a856e22c586101bd4a26e0611aa747a276d6913671113e1")
        self.assertEqual(len(ALARM_LAYOUT_CHECKS),5)
        self.assertIn("running-predecessor-verified-checkpoint-close",auto_close_checks("3.0.243"))
        self.assertNotIn("running-predecessor-verified-checkpoint-close",auto_close_checks("3.0.242"))
        b="MLV_PREPARE_BEGIN";c="MLV_PREPARE_CLEAR_EXISTING";done="MLV_PREPARE_CLOSE_COMPLETED"
        rows=[dict(label=label,exit_code=code,elapsed_ms=5000,prepare_markers=marks) for label,code,marks in [
            ("predecessor",0,[b,"MLV_PREPARE_CLEAR_ABSENT"]),
            ("locked-target",7,[b,"MLV_PREPARE_BLOCKED_LOCK"]),
            ("candidate",0,[b,c]),("predecessor-reinstall",0,[b,c]),
            ("running-predecessor",0,[b,"MLV_PREPARE_CLOSE_REQUESTED_VERIFIED",done,c]),
            ("running-candidate",0,[b,"MLV_PREPARE_CLOSE_REQUESTED_VERIFIED",done,"MLV_PREPARE_CLOSE_RELEASE_WAIT",c])]]
        self.assertEqual(validate_auto_close_timings(rows,"3.0.243"),rows)
        delay=copy.deepcopy(rows);delay[4]["prepare_markers"].insert(-1,"MLV_PREPARE_CLOSE_RELEASE_WAIT")
        self.assertEqual(validate_auto_close_timings(delay,"3.0.243"),delay)
        for i,key,value in [(3,"label","legacy-reinstall"),(4,"prepare_markers",[b,"MLV_PREPARE_CLOSE_REQUESTED_LEGACY",done,c]),(5,"prepare_markers",[b,"MLV_PREPARE_CLOSE_REQUESTED_VERIFIED",done,c])]:
            bad=copy.deepcopy(rows);bad[i][key]=value
            with self.assertRaises(ValueError):validate_auto_close_timings(bad,"3.0.243")
        with self.assertRaises(ValueError):validate_auto_close_timings(rows,"3.0.242")

class NativeOnly244EvidenceTests(unittest.TestCase):
    def test_verified_predecessor_and_language_reseed(self):
        from verify_windows_only_assets import validate_language_redundancy,auto_close_checks
        self.assertEqual(UPGRADE_PINS["3.0.244"],("3.0.243","v3.0.243","63deff19685c5d2d26a6cecc80bd2443a8d0e4867b04422fc409f2f1abf52f17"))
        self.assertEqual(PRIOR_EXE_PINS["3.0.244"],"082c9fd67373fe259df42e1bceae5342de351723406eaf2fa3ba5cbd1ee10328")
        self.assertIn("running-predecessor-verified-checkpoint-close",auto_close_checks("3.0.244"))
        good=dict(missing_before_restart=True,active_before_sha256="a"*64,active_after_sha256="a"*64,
                  reseeded_sha256="a"*64,held_before_sha256="b"*64,held_after_sha256="b"*64)
        self.assertEqual(validate_language_redundancy(good),good)
        for key,value in (("missing_before_restart",False),("reseeded_sha256","b"*64),("active_after_sha256","b"*64),
                          ("held_after_sha256","a"*64),("held_before_sha256","bad")):
            with self.subTest(key=key),self.assertRaises(ValueError):
                validate_language_redundancy(dict(good,**{key:value}))
        for key in good:
            with self.subTest(missing=key),self.assertRaises(ValueError):
                validate_language_redundancy({k:v for k,v in good.items() if k!=key})

class Convergence245EvidenceTests(unittest.TestCase):
    def test_245_predecessor_and_native_proof_are_strict(self):
        from verify_windows_only_assets import CONVERGENCE_245_CHECKS,validate_convergence_245_checks
        self.assertEqual(UPGRADE_PINS["3.0.245"],("3.0.244","v3.0.244","6c4cd1e53e116609d9730d253adee2f166f0dee6b016cebf7ac57df496cc7b8c"))
        self.assertEqual(PRIOR_EXE_PINS["3.0.245"],"4fd332fdb3a049fa895f38f435da540b5cbf7eab1da816e2b25fc8a2b794ae7d")
        good=sorted(CONVERGENCE_245_CHECKS)
        self.assertEqual(len(good),3)
        self.assertEqual(validate_convergence_245_checks(good),good)
        for missing in good:
            with self.subTest(missing=missing),self.assertRaises(ValueError):
                validate_convergence_245_checks([x for x in good if x!=missing])
        for bad in (None,{},good[::-1],good+[good[0]],good+["unrelated"]):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                validate_convergence_245_checks(bad)

class Convergence246EvidenceTests(unittest.TestCase):
    def test_pin_and_compositor_proof(self):
        from verify_windows_only_assets import verify_compositor_246
        self.assertEqual(UPGRADE_PINS["3.0.246"],("3.0.245","v3.0.245","8c0cba973cf3e3ea16dd3ffb7adf874a4971c4f053c9e62ecd0394a1820ace38"))
        self.assertEqual(PRIOR_EXE_PINS["3.0.246"],"1328e22f0019c4e640e08d8d609cddf917526bb307cbdf0ccab1bae045a7d597")
        good={k:{"compositorFrameVerified":True} for k in ("startup_metrics","startup_spanish_metrics")}
        self.assertTrue(verify_compositor_246(good)["native_compositor_handoff_verified"])
        for k in good:
            for bad in (None,False,"true",1):
                with self.assertRaises(ValueError):verify_compositor_246({**good,k:{"compositorFrameVerified":bad}})

    def test_actual_chapter_catalogue_and_receipt(self):
        import io
        from PIL import Image,ImageStat
        from verify_windows_only_assets import (verify_chapter_246,validate_246_provenance,
            chapter_246_paths,CHAPTER_246_WORLDS,CHAPTER_246_REPAIRED,CHAPTER_246_PHASES,CHAPTER_246_METHOD)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);paths=chapter_246_paths(CHAPTER_246_WORLDS,CHAPTER_246_PHASES)
            repair=chapter_246_paths(CHAPTER_246_REPAIRED,("night","late"))
            files={};meta={};rows=[]
            for path in sorted(paths):
                tone=55 if path.endswith("/late.jpg") else 85 if path.endswith("/night.jpg") else 120
                im=Image.new("RGB",(96,64));im.putdata([(tone+x,tone+y,tone) for y in range(64) for x in range(96)])
                b=io.BytesIO();im.save(b,format="JPEG",quality=94);data=b.getvalue();files[path]=data
                with Image.open(io.BytesIO(data)) as decoded:
                    sample=decoded.convert("RGB").resize((64,36),Image.Resampling.BILINEAR).convert("L")
                    low,high=sample.getextrema();stat=ImageStat.Stat(sample)
                meta[path]=dict(width=96,height=64,min=low,max=high,range=high-low,
                    mean=round(stat.mean[0],3),stddev=round(stat.stddev[0],3),sha256=hashlib.sha256(data).hexdigest())
            for path in sorted(repair):
                donor=path.rsplit("/",1)[0]+"/afternoon.jpg"
                rows.append(dict(path=path,source=donor,method=CHAPTER_246_METHOD,old_sha256="0"*64,
                    source_sha256=meta[donor]["sha256"],new_sha256=meta[path]["sha256"],before={"max":8},
                    after={k:v for k,v in meta[path].items() if k!="sha256"}))
            receipt=dict(method=CHAPTER_246_METHOD,historical_originals_recovered=False,count=12,
                         catalogue_validated=77,catalogue=meta,regenerated=rows)
            def write_zip(members):
                with zipfile.ZipFile(root/"AppBundle.zip","w") as z:
                    for n,b in members.items():z.writestr(n,b)
            write_zip(files)
            rp=root/"chapter-night-art-receipt.json"
            rp.write_text(json.dumps(receipt))
            proof=verify_chapter_246(root)
            validate_246_provenance({**proof,"native_compositor_handoff_verified":True})
            with self.assertRaises(ValueError):validate_246_provenance(proof)
            for path in (next(iter(repair)),next(iter(paths-repair))):
                im=Image.new("RGB",(96,64),(2,3,4));b=io.BytesIO();im.save(b,format="JPEG")
                write_zip({**files,path:b.getvalue()})
                with self.assertRaisesRegex(ValueError,"near-black"):verify_chapter_246(root)
            write_zip(files)
            rp.write_text(json.dumps({**receipt,"regenerated":rows[:-1]}))
            with self.assertRaisesRegex(ValueError,"inventory"):verify_chapter_246(root)

if __name__=="__main__":
    unittest.main()
