import unittest
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
import verify_windows_stable_release as v


def asset(tag,name,digest="a"*64):
    return dict(name=name,digest="sha256:"+digest,size=123,browser_download_url=f"https://github.com/{v.REPO}/releases/download/{tag}/{name}")


def release(tag,names):
    return dict(tag_name=tag,draft=False,prerelease=False,published_at="2026-12-08T12:00:00Z",
                assets=[asset(tag,n) for n in names])


def windows():
    names=[f"MichelsLife-{kind}v{v.WINDOWS_VERSION}.exe" for kind in ("Setup-","Portable-","")]
    return release(v.WINDOWS_TAG,[*names,*(n+".sha256" for n in names),"AppBundle.zip","michels_life_icon.ico","release-provenance.json"])


def android():
    p={**v.ANDROID_PINS,"release-provenance.json":v.OLD_PROVENANCE}
    r=release(v.OLD_TAG,[])
    r["assets"]=[asset(v.OLD_TAG,n,h) for n,h in p.items()]
    for kind in ("Setup-","Portable-",""):
        n=f"MichelsLife-{kind}v3.0.235.exe"
        r["assets"]+= [asset(v.OLD_TAG,n),asset(v.OLD_TAG,n+".sha256")]
    return r


class PublicChapterByteBinding(unittest.TestCase):
    def test_actual_downloaded_members_bound_to_receipt(self):
        import hashlib
        import tempfile
        import zipfile
        from verify_windows_only_assets import (chapter_246_paths,CHAPTER_246_WORLDS,
            CHAPTER_246_REPAIRED,CHAPTER_246_PHASES,CHAPTER_246_METHOD)
        expected=chapter_246_paths(CHAPTER_246_WORLDS,CHAPTER_246_PHASES)
        repaired=chapter_246_paths(CHAPTER_246_REPAIRED,("night","late"))
        # Synthetic member bytes: the public gate checks exact digests and
        # JPEG boundaries; independent artifact preflight decodes real pixels.
        members={n:b"\xff\xd8"+n.encode()+b"\xff\xd9" for n in expected}
        p=dict(native_compositor_handoff_verified=True,chapter_art_catalogue_count=77,
            chapter_art_repaired_count=12,chapter_art_method=CHAPTER_246_METHOD,
            chapter_art_receipt_sha256="a"*64,
            chapter_art_repaired_hashes={n:hashlib.sha256(members[n]).hexdigest() for n in repaired})
        target=sorted(repaired)[0]
        with tempfile.TemporaryDirectory() as tmp:
            bundle=Path(tmp)/"AppBundle.zip"
            def write(files,duplicate=False):
                with zipfile.ZipFile(bundle,"w") as z:
                    for n,data in files.items():z.writestr(n,data)
                    if duplicate:z.writestr(target.upper(),members[target])
            write(members)
            v.verify_public_chapter_246(bundle,p)
            write({**members,target:b"\xff\xd8changed\xff\xd9"})
            with self.assertRaisesRegex(ValueError,"differs from independent receipt"):
                v.verify_public_chapter_246(bundle,p)
            write({n:b for n,b in members.items() if n!=target})
            with self.assertRaisesRegex(ValueError,"catalogue incomplete"):
                v.verify_public_chapter_246(bundle,p)
            write({**members,target:b"not a JPEG"})
            with self.assertRaisesRegex(ValueError,"JPEG invalid"):
                v.verify_public_chapter_246(bundle,p)
            write(members,duplicate=True)
            with self.assertRaisesRegex(ValueError,"duplicate member"):
                v.verify_public_chapter_246(bundle,p)


class PublicChapterSuccessor(unittest.TestCase):
    def test_247_preserves_full_pinned_246_inventory_and_public_hashes(self):
        import tempfile,zipfile,hashlib
        import verify_windows_only_assets as a
        expected=a.chapter_246_paths(a.CHAPTER_246_WORLDS,a.CHAPTER_246_PHASES)
        files={n:b"\xff\xd8"+n.encode()+b"\xff\xd9" for n in expected}
        files.update({"index.html":b"build 3.0.246","i18n.js":b"old language","focus-immersive.js":b"approved focus"})
        target=sorted(expected)[0]
        with tempfile.TemporaryDirectory() as tmp:
            previous=Path(tmp)/"previous.zip";current=Path(tmp)/"current.zip"
            def write(path,rows,duplicate=False):
                with zipfile.ZipFile(path,"w") as z:
                    for n,data in rows.items():z.writestr(n,data)
                    if duplicate:z.writestr(target.upper(),rows[target])
            write(previous,files)
            updated={**files,"index.html":b"build 3.0.247","i18n.js":b"new language"}
            write(current,updated)
            with self.assertRaisesRegex(ValueError,"pinned predecessor"):
                a.verify_language_successor(previous,current)
            with patch.object(a,"PREVIOUS_246_BUNDLE_SHA",a.digest(previous)):
                receipt=a.verify_language_successor(previous,current)
                receipt["native_compositor_handoff_verified"]=True
                self.assertEqual(len(receipt["chapter_art_inherited_hashes"]),77)
                self.assertEqual(receipt["chapter_art_regenerated_count"],0)
                v.verify_public_chapter_247(current,receipt)
                for changed in ({target:b"\xff\xd8changed\xff\xd9"},{"focus-immersive.js":b"changed"},
                                {"index.html":b"redesign 3.0.247"},{"i18n.js":b"old language"},{"extra":b"unexpected"}):
                    write(current,{**updated,**changed})
                    with self.assertRaises(ValueError):a.verify_language_successor(previous,current)
                write(current,{n:b for n,b in updated.items() if n!=target})
                with self.assertRaises(ValueError):a.verify_language_successor(previous,current)
                write(current,updated,duplicate=True)
                with self.assertRaises(ValueError):a.verify_language_successor(previous,current)
                write(current,{**updated,target:b"\xff\xd8changed\xff\xd9"})
                with self.assertRaisesRegex(ValueError,"differs from independent inherited receipt"):
                    v.verify_public_chapter_247(current,receipt)
                write(current,updated)
                with self.assertRaises(ValueError):
                    v.verify_public_chapter_247(current,{**receipt,"chapter_art_repaired_count":12})
                with self.assertRaises(ValueError):
                    v.verify_public_chapter_247(current,{**receipt,"chapter_art_regenerated_count":12})
                with self.assertRaises(ValueError):
                    v.verify_public_chapter_247(current,{**receipt,"chapter_art_baseline_sha256":"0"*64})

class Native248Successor(unittest.TestCase):
    def test_native_248_preserves_every_non_version_byte(self):
        import tempfile,zipfile
        import verify_windows_only_assets as a
        expected=a.chapter_246_paths(a.CHAPTER_246_WORLDS,a.CHAPTER_246_PHASES)
        files={n:b"\xff\xd8"+n.encode()+b"\xff\xd9" for n in expected}
        files.update({"index.html":b"build 3.0.247","i18n.js":b"approved language","focus-immersive.js":b"approved focus"})
        updated={**files,"index.html":b"build 3.0.248"}
        with tempfile.TemporaryDirectory() as tmp:
            previous=Path(tmp)/"previous.zip";current=Path(tmp)/"current.zip"
            def write(path,rows):
                with zipfile.ZipFile(path,"w") as z:
                    for name,data in rows.items():z.writestr(name,data)
            write(previous,files);write(current,updated)
            with self.assertRaisesRegex(ValueError,"pinned predecessor"):
                a.verify_native_248_successor(previous,current)
            with patch.object(a,"PREVIOUS_247_BUNDLE_SHA",a.digest(previous)):
                receipt=a.verify_native_248_successor(previous,current)
                receipt["native_compositor_handoff_verified"]=True
                self.assertEqual(len(a.validate_248_provenance(receipt)),77)
                v.verify_public_chapter_247(current,receipt,"3.0.248")
                for changed in ({"i18n.js":b"changed"},{"focus-immersive.js":b"changed"},
                                {"index.html":b"redesign 3.0.248"},{sorted(expected)[0]:b"changed"},{"extra":b"extra"}):
                    write(current,{**updated,**changed})
                    with self.assertRaises(ValueError):a.verify_native_248_successor(previous,current)
                write(current,updated)
                with self.assertRaises(ValueError):
                    a.validate_248_provenance({**receipt,"chapter_art_inherited_from":"v3.0.246"})
                with self.assertRaises(ValueError):
                    a.validate_248_provenance({**receipt,"chapter_art_regenerated_count":1})

class SplitChannels(unittest.TestCase):
    def test_public_and_source_gate_import_without_site_packages(self):
        # Reproduce the destination runner's early source gate environment.
        # -S excludes site-packages, even when Pillow is installed for PNG tests.
        result = subprocess.run([sys.executable, "-S", "-c",
            "import verify_windows_stable_release as v; assert callable(v.source_gates); assert callable(v.verify)"],
            cwd=Path(__file__).resolve().parent, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_independent_windows_discovery_and_android_latest(self):
        w,a=windows(),android()
        v.android_feed(a)
        self.assertEqual(len(v.model(w)),9)
        self.assertEqual(v.select_windows([a,w],True),(v.WINDOWS_TAG,"MichelsLife-Setup-v3.0.236.exe"))
        self.assertEqual(v.select_windows([w,a],False),(v.WINDOWS_TAG,"MichelsLife-Portable-v3.0.236.exe"))

    def test_next_windows_version_and_extra_provenance(self):
        version="3.0.237";tag="v"+version
        names=[f"MichelsLife-{kind}v{version}.exe" for kind in ("Setup-","Portable-","")]
        w=release(tag,[*names,*(n+".sha256" for n in names),"AppBundle.zip","michels_life_icon.ico","release-provenance.json"])
        files=v.model(w,version)
        self.assertEqual(v.select_windows([windows(),w,android()],True),(tag,names[0]))
        _,old,old_hash=v.UPGRADE_PINS[version]
        p=dict(schema=1,platform="windows",source_repo=v.SOURCE,windows_version=version,
            preserve_android_latest=v.OLD_TAG,upgrade_from_public_tag=old,upgrade_from_public_setup_sha256=old_hash,
            source_sha="b"*40,source_run=12,publisher_run=34,installed_executable_sha256=files[names[1]],
            native_visual_manifest_sha256="c"*64,installed_upgrade_manifest_sha256="d"*64,native_display_preflight_sha256="e"*64,
            assets_sha256={n:h for n,h in files.items() if n!="release-provenance.json"})
        with self.assertRaisesRegex(ValueError,"startup/mini evidence digest"):v.validate_provenance(p,files,34,version)
        p.update({key:"f"*64 for key in v.NEXT_EVIDENCE_DIGESTS})
        self.assertEqual(v.validate_provenance(p,files,34,version),("b"*40,12,34))
        self.assertIn("native_focus_completion_capture_sha256",v.NEXT_EVIDENCE_DIGESTS)
        p.pop("native_focus_completion_capture_sha256")
        with self.assertRaisesRegex(ValueError,"native_focus_completion_capture_sha256"):v.validate_provenance(p,files,34,version)
        with self.assertRaisesRegex(ValueError,"unapproved Windows version"):v.model(w,"3.0.999")
    def test_recovery_version_requires_native_brand_and_exact_checkpoints(self):
        self.check_recovery_version("3.0.238")
    def test_horizontal_version_inherits_all_recovery_gates(self):
        self.check_recovery_version("3.0.239")
    def check_recovery_version(self,version):
        tag="v"+version
        names=[f"MichelsLife-{kind}v{version}.exe" for kind in ("Setup-","Portable-","")]
        w=release(tag,[*names,*(n+".sha256" for n in names),"AppBundle.zip","michels_life_icon.ico","release-provenance.json"])
        files=v.model(w,version)
        self.assertEqual(v.select_windows([windows(),w,android()],True),(tag,names[0]))
        _,old,old_hash=v.UPGRADE_PINS[version]
        p=dict(schema=1,platform="windows",source_repo=v.SOURCE,windows_version=version,
            preserve_android_latest=v.OLD_TAG,upgrade_from_public_tag=old,upgrade_from_public_setup_sha256=old_hash,
            source_sha="b"*40,source_run=12,publisher_run=34,installed_executable_sha256=files[names[1]],
            native_visual_manifest_sha256="c"*64,installed_upgrade_manifest_sha256="d"*64,native_display_preflight_sha256="e"*64,
            assets_sha256={n:h for n,h in files.items() if n!="release-provenance.json"})
        p.update({key:"f"*64 for key in v.NEXT_EVIDENCE_DIGESTS})
        with self.assertRaisesRegex(ValueError,"startup brand"):v.validate_provenance(p,files,34,version)
        p["native_startup_brand_capture_sha256"]="a"*64
        if version=="3.0.239":
            with self.assertRaisesRegex(ValueError,"bilingual horizontal startup evidence"):v.validate_provenance(p,files,34,version)
            p["native_startup_brand_layout"]="horizontal-v3-equal"
            p["native_startup_languages"]=["en","es"]
            p["native_startup_brand_compact_capture_sha256"]="b"*64
            p["native_startup_brand_spanish_capture_sha256"]="c"*64
            p["native_startup_brand_spanish_compact_capture_sha256"]="a"*64
            with self.assertRaisesRegex(ValueError,"bilingual horizontal startup evidence"):v.validate_provenance(p,files,34,version)
            p["native_startup_brand_spanish_compact_capture_sha256"]="d"*64
        with self.assertRaisesRegex(ValueError,"native recovery checkpoints"):v.validate_provenance(p,files,34,version)
        p["native_recovery_checks"]=sorted(v.RECOVERY_CHECKS)
        with self.assertRaisesRegex(ValueError,"restart provenance missing"):v.validate_provenance(p,files,34,version)
        p["native_recovery_restart"]=dict(first_pid=10,second_pid=11,profile_removed_before_restart=True,
            profile_recreated=True,checks=["native-inactive-account-vaults-survive-full-profile-restart","native-full-profile-restart-preserves-generations","native-full-profile-restart-restores-and-reloads","native-device-audio-full-profile-restart","native-device-language-full-profile-restart","native-interrupted-write-recovery-after-forced-process-stop"])
        with self.assertRaisesRegex(ValueError,"interruption provenance missing"):v.validate_provenance(p,files,34,version)
        p["native_interruption"]=dict(pid=10,forced_termination=True,exit_code=-1,stage_verified_before_stop=True)
        for changes in ({"pid":11},{"forced_termination":False},{"exit_code":0},{"stage_verified_before_stop":False}):
            original=dict(p["native_interruption"])
            p["native_interruption"].update(changes)
            with self.assertRaisesRegex(ValueError,"interruption process proof"):v.validate_provenance(p,files,34,version)
            p["native_interruption"]=original
        with self.assertRaisesRegex(ValueError,"final upgrade stage digest missing"):v.validate_provenance(p,files,34,version)
        p["installed_upgrade_stage_sha256"]="c"*64
        with self.assertRaisesRegex(ValueError,"invalid mini command evidence"):v.validate_provenance(p,files,34,version)
        for invalid in ([],["unknown"],[v.MINI_COMMAND_CHECK,v.MINI_COMMAND_CHECK]):
            p["native_mini_command_checks"]=invalid
            with self.assertRaisesRegex(ValueError,"invalid mini command evidence"):v.validate_provenance(p,files,34,version)
        p["native_mini_command_checks"]=[v.MINI_COMMAND_CHECK]
        with self.assertRaisesRegex(ValueError,"palette temporal"):v.validate_provenance(p,files,34,version)
        p["native_palette_temporal"]=dict(path="palette-temporal.json",sha256="d"*64,frames=600,
            brand_frames=600,heading_frames=400,bad_frames=0,elapsed_ms=12000,max_gap_ms=50)
        self.assertEqual(v.validate_provenance(p,files,34,version),("b"*40,12,34))
        p["native_palette_temporal"]["bad_frames"]=1
        with self.assertRaisesRegex(ValueError,"palette temporal"):v.validate_provenance(p,files,34,version)
        p["native_palette_temporal"]["bad_frames"]=0
        p["native_recovery_restart"]["second_pid"]=10
        with self.assertRaisesRegex(ValueError,"restart process identity"):v.validate_provenance(p,files,34,version)
        p["native_recovery_restart"]["second_pid"]=11
        original_restart=list(p["native_recovery_restart"]["checks"])
        p["native_recovery_restart"]["checks"]=[c for c in original_restart if c!="native-inactive-account-vaults-survive-full-profile-restart"]
        with self.assertRaisesRegex(ValueError,"restart proof incomplete"):v.validate_provenance(p,files,34,version)
        p["native_recovery_restart"]["checks"]=original_restart
        for required in ("native-device-alarm-archive-recovery-idempotent",
                         "native-recovery-stale-confirmation-rejected",
                         "native-recovery-confirmed-resume-rotates-and-reloads",
                         "native-save-hint-checkpoint-without-periodic-flush",
                         "native-full-profile-restart-preserves-generations",
                         "native-full-profile-restart-restores-and-reloads",
                         "native-device-audio-import-and-legacy-migration",
                         "native-device-audio-idb-clean-recovery",
                         "native-device-audio-full-profile-restart",
                         "native-recovery-exact-content-selection-and-export",
                         "native-device-alarm-external-roundtrip-disabled-idempotent",
                         "native-device-alarm-schedule-dialog-compact-cancel-export-import",
                         "native-device-alarm-local-copy-explicit-cancel-and-consent",
                         "native-device-alarm-stale-consent-rejected",
                         "native-mini-close-checkpoint-suspension-preserves-session",
                         "native-recovery-verified-staging-before-interruption",
                         "native-interrupted-write-recovery-after-forced-process-stop",
                         "native-recovery-close-checkpoint-verifies-both-stores",
                         "native-recovery-board-dialog-cancel-restore-safety-point",
                         "native-recovery-preference-only-resume",
                         "native-recovery-first-write-two-generations",
                         "native-recovery-domain-records-restored",
                         "native-recovery-resume-warning-default-no-explicit-yes",
                         "native-recovery-exit-warning-default-no-explicit-yes",
                         "native-device-audio-same-metadata-conflicts-preserved",
                         "native-device-focus-damaged-neighbor-isolated",
                         "native-device-focus-export-dialog-cancel-save-verified",
                         "native-device-alarm-export-dialog-cancel-save-verified",
                         "native-device-audio-archive-cancel-keeps-selected",
                         "native-device-audio-archive-first-restore-verified",
                         "native-device-audio-archive-confirm-cancel-restore",
                         "native-device-audio-archive-reuses-generations-and-keeps-schedules",
                         "native-device-language-explicit-choice-persisted",
                         "native-device-language-localstorage-clean-recovery",
                         "native-device-language-full-profile-restart",
                         "native-device-alarm-damaged-selection-explicit-recovery",
                         "native-inactive-account-vaults-archived",
                         "native-inactive-account-vaults-survive-clean",
                         "native-inactive-account-vaults-survive-full-profile-restart"):
            with self.subTest(required=required):
                self.assertIn(required,v.RECOVERY_CHECKS)
                p["native_recovery_checks"]=sorted(v.RECOVERY_CHECKS-{required})
                with self.assertRaisesRegex(ValueError,"native recovery checkpoints"):v.validate_provenance(p,files,34,version)
        p["native_recovery_checks"]=sorted(v.RECOVERY_CHECKS)
        p["native_recovery_checks"].append(p["native_recovery_checks"][0])
        with self.assertRaisesRegex(ValueError,"native recovery checkpoints"):v.validate_provenance(p,files,34,version)
        v.android_feed(android())

    def test_moving_latest_to_windows_rejected(self):
        with self.assertRaisesRegex(ValueError,"Android latest"):v.android_feed(windows())

    def test_android_asset_modified_rejected(self):
        a=android();a["assets"][0]["digest"]="sha256:"+"0"*64
        with self.assertRaisesRegex(ValueError,"asset changed"):v.android_feed(a)

    def test_android_asset_wrong_url_rejected(self):
        a=android();a["assets"][0]["browser_download_url"]="https://example.invalid/file"
        with self.assertRaisesRegex(ValueError,"asset changed"):v.android_feed(a)

    def test_no_android_asset_in_windows_inventory(self):
        w=windows();w["assets"].append(android()["assets"][0])
        with self.assertRaisesRegex(ValueError,"nine assets"):v.model(w)

    def test_missing_or_duplicate_windows_binary_rejected(self):
        w=windows();w["assets"][0]=w["assets"][1]
        with self.assertRaisesRegex(ValueError,"inventory differs"):v.model(w)

    def test_ambiguous_windows_tag_rejected(self):
        with self.assertRaisesRegex(ValueError,"ambiguous"):v.select_windows([windows(),windows()],True)

    def test_windows_preview_not_discovered(self):
        w=windows();w["prerelease"]=True
        self.assertEqual(v.select_windows([w,android()],True)[0],v.OLD_TAG)

    def test_provenance_matches_exact_public_bytes_and_publisher(self):
        files=v.model(windows())
        _,old,old_hash=v.UPGRADE_PINS[v.WINDOWS_VERSION]
        p=dict(schema=1,platform="windows",source_repo=v.SOURCE,windows_version=v.WINDOWS_VERSION,
            preserve_android_latest=v.OLD_TAG,upgrade_from_public_tag=old,upgrade_from_public_setup_sha256=old_hash,
            source_sha="b"*40,source_run=12,publisher_run=34,
            installed_executable_sha256=files["MichelsLife-Portable-v3.0.236.exe"],
            native_visual_manifest_sha256="c"*64,installed_upgrade_manifest_sha256="d"*64,native_display_preflight_sha256="e"*64,
            assets_sha256={n:h for n,h in files.items() if n!="release-provenance.json"})
        self.assertEqual(v.validate_provenance(p,files,34),("b"*40,12,34))
        with self.assertRaisesRegex(ValueError,"wrong completed"):v.validate_provenance(p,files,35)
        p["assets_sha256"]["AppBundle.zip"]="0"*64
        with self.assertRaisesRegex(ValueError,"asset provenance"):v.validate_provenance(p,files,34)

    def test_source_exact_main_and_all_shared_gates(self):
        sha="a"*40
        src=dict(head_sha=sha,head_branch="main",event="push",name="Windows first — exact candidate installer",status="completed",conclusion="success")
        jobs={"jobs":[dict(name=n,conclusion="success",status="completed") for n in v.JOBS]}
        checks={"workflow_runs":[dict(name=n,head_sha=sha,head_branch="main",event="push",status="completed",conclusion="success") for n in v.GATES]}
        with patch.object(v,"api",side_effect=[src,jobs,checks]):v.source_gates(sha,12)
        missing_visual={"jobs":[j for j in jobs["jobs"] if j["name"]!="installed-windows / native-visual"]}
        with patch.object(v,"api",side_effect=[src,missing_visual]),self.assertRaisesRegex(ValueError,"native-visual"):
            v.source_gates(sha,12)
        skipped_visual={"jobs":[dict(j,conclusion="skipped") if j["name"]=="installed-windows / native-visual" else j for j in jobs["jobs"]]}
        with patch.object(v,"api",side_effect=[src,skipped_visual]),self.assertRaisesRegex(ValueError,"native-visual"):
            v.source_gates(sha,12)
        checks["workflow_runs"]=[r for r in checks["workflow_runs"] if r["name"]!="GRANADA - account boundary contract"]
        with patch.object(v,"api",side_effect=[src,jobs,checks]),self.assertRaisesRegex(ValueError,"account boundary"):
            v.source_gates(sha,12)
        self.assertNotIn("Build Android test APK",v.GATES)
        self.assertNotIn("Android UI smoke",v.GATES)

    def test_238_requires_exact_successful_process_tree_step(self):
        self.check_exact_source_gates("3.0.238")
    def test_240_requires_exact_successful_process_tree_step(self):
        self.check_exact_source_gates("3.0.240")
    def test_244_requires_exact_native_only_interior_steps(self):
        self.check_exact_source_gates("3.0.244")
    def test_245_requires_exact_chapter_recovery_interior_steps(self):
        self.check_exact_source_gates("3.0.245")
    def test_246_requires_exact_artwork_regeneration_steps(self):
        self.check_exact_source_gates("3.0.246")
    def test_248_requires_exact_native_only_interior_steps(self):
        self.check_exact_source_gates("3.0.248")
    def test_247_requires_exact_language_only_interior_steps(self):
        self.check_exact_source_gates("3.0.247")
    def test_239_requires_exact_successful_process_tree_step(self):
        self.check_exact_source_gates("3.0.239")
    def check_exact_source_gates(self,version):
        sha="a"*40
        src=dict(head_sha=sha,head_branch="main",event="push",name="Windows first — exact candidate installer",status="completed",conclusion="success")
        checks={"workflow_runs":[dict(name=n,head_sha=sha,head_branch="main",event="push",status="completed",conclusion="success") for n in v.GATES]}
        checks["workflow_runs"] += [dict(name=n,head_sha=sha,head_branch="main",event="push",status="completed",conclusion="success") for n in v.WINDOWS_238_GATES]
        phases=[dict(name=n,status="completed",conclusion="success") for n in v.UPGRADE_STEPS]
        approved=[dict(name=n,status="completed",conclusion="success") for n in (v.NATIVE_248_ASSET_STEPS if version=="3.0.248" else v.LANGUAGE_247_ASSET_STEPS if version=="3.0.247" else v.CONVERGENCE_246_ASSET_STEPS if version=="3.0.246" else v.CONVERGENCE_245_ASSET_STEPS if version=="3.0.245" else v.NATIVE_ONLY_ASSET_STEPS if version=="3.0.244" else v.APPROVED_INTERIOR_STEPS)]
        def jobs(steps,upgrade_steps=phases,approved_steps=approved):
            return {"jobs":[dict(name=n,conclusion="success",status="completed",steps=steps if n=="installed-windows / native-visual" else upgrade_steps if n=="installed-windows / upgrade-existing-install" else approved_steps if n=="installed-windows / build" else []) for n in v.JOBS]}
        if version=="3.0.240":
            for bad in (None,[],approved[:1],approved[::-1],approved+[approved[0]],
                        [approved[0],dict(approved[1],conclusion="skipped")],
                        [approved[0],dict(approved[1],conclusion="failure")]):
                with self.subTest(approved_steps=bad),patch.object(v,"api",side_effect=[src,jobs([],approved_steps=bad)]),self.assertRaisesRegex(ValueError,"approved interior"):
                    v.source_gates(sha,12,version)
        if version=="3.0.244":
            for bad in (None,[],approved[:1],approved[::-1],approved+[approved[0]],
                        [approved[0],dict(approved[1],conclusion="skipped")],
                        [approved[0],dict(approved[1],conclusion="failure")]):
                with self.subTest(native_only_steps=bad),patch.object(v,"api",side_effect=[src,jobs([],approved_steps=bad)]),self.assertRaisesRegex(ValueError,"native-only"):
                    v.source_gates(sha,12,version)
        if version=="3.0.245":
            for bad in (None,[],approved[:1],approved[::-1],approved+[approved[0]],
                        [approved[0],dict(approved[1],conclusion="skipped")],
                        [approved[0],dict(approved[1],conclusion="failure")],
                        [approved[0],dict(approved[1],name=v.NATIVE_ONLY_ASSET_STEPS[1])]):
                with self.subTest(chapter_recovery_steps=bad),patch.object(v,"api",side_effect=[src,jobs([],approved_steps=bad)]),self.assertRaisesRegex(ValueError,"245 Chapter/recovery"):
                    v.source_gates(sha,12,version)
        if version=="3.0.246":
            for bad in (None,[],approved[:1],approved[::-1],approved+[approved[0]],
                        [approved[0],dict(approved[1],conclusion="skipped")],
                        [approved[0],dict(approved[1],conclusion="failure")]):
                with self.subTest(artwork_steps=bad),patch.object(v,"api",side_effect=[src,jobs([],approved_steps=bad)]),self.assertRaisesRegex(ValueError,"246 Chapter"):
                    v.source_gates(sha,12,version)
        if version=="3.0.248":
            for bad in ([],approved[:1],approved[::-1],approved+[approved[0]], [approved[0],dict(approved[1],conclusion="skipped")]):
                with self.subTest(native_steps=bad),patch.object(v,"api",side_effect=[src,jobs([],approved_steps=bad)]),self.assertRaisesRegex(ValueError,"248 native-only"):
                    v.source_gates(sha,12,version)
        if version=="3.0.247":
            for bad in (None,[],approved[:1],approved[::-1],approved+[approved[0]],
                        [approved[0],dict(approved[1],conclusion="skipped")],
                        [approved[0],dict(approved[1],conclusion="failure")]):
                with self.subTest(language_steps=bad),patch.object(v,"api",side_effect=[src,jobs([],approved_steps=bad)]),self.assertRaisesRegex(ValueError,"247 language"):
                    v.source_gates(sha,12,version)
        step=dict(name=v.PROCESS_TREE_STEP,status="completed",conclusion="success")
        with patch.object(v,"api",side_effect=[src,jobs([step]),checks]):
            v.source_gates(sha,12,version)
        for required in v.WINDOWS_238_GATES:
            for changes in (None,{"head_sha":"b"*40},{"head_branch":"other"},{"event":"pull_request"},
                            {"status":"in_progress"},{"conclusion":"skipped"},{"conclusion":"failure"}):
                rows=[dict(row,**changes) if row["name"]==required and changes is not None else row
                      for row in checks["workflow_runs"] if row["name"]!=required or changes is not None]
                with self.subTest(required=required,changes=changes):
                    with patch.object(v,"api",side_effect=[src,jobs([step]),{"workflow_runs":rows}]),self.assertRaisesRegex(ValueError,"missing exact shared/Windows gate"):
                        v.source_gates(sha,12,version)
        for steps in (None,[],[dict(step,conclusion="skipped")],[dict(step,conclusion="failure")],
                      [dict(step,status="in_progress")],[step,step],[dict(step,name="Unrelated test")]):
            with self.subTest(steps=steps):
                with patch.object(v,"api",side_effect=[src,jobs(steps)]),self.assertRaisesRegex(ValueError,"process tree regression"):
                    v.source_gates(sha,12,version)
        for bad in (None,[],phases[:-1],phases[::-1],phases+[phases[0]],
                    [dict(phases[0],conclusion="skipped"),*phases[1:]],
                    [dict(phases[0],status="in_progress"),*phases[1:]]):
            with self.subTest(upgrade_steps=bad):
                with patch.object(v,"api",side_effect=[src,jobs([step],bad)]),self.assertRaisesRegex(ValueError,"phased installed upgrade"):
                    v.source_gates(sha,12,version)
        for legacy in ("3.0.236","3.0.237"):
            with patch.object(v,"api",side_effect=[src,jobs([],[]),checks]):
                v.source_gates(sha,12,legacy)

    def test_publisher_does_not_move_latest_or_rebuild_android(self):
        s=Path(".github/workflows/publish-life-windows-only-destination.yml").read_text()
        transaction=Path("tools/publish_windows_transaction.py").read_text()
        self.assertIn('"draft":False,"make_latest":"false"',transaction)
        self.assertIn("tools/publish_windows_transaction.py",s)
        self.assertNotIn("assemble_windows_update_unified.py",s)
        self.assertNotIn("apksigner",s)
        self.assertIn('source_gates(os.environ["SOURCE_SHA"],int(os.environ["SOURCE_RUN"]),os.environ["VERSION"])',s)
        self.assertIn("android_feed",s)
        verifier=Path(".github/workflows/verify-life-unified-release.yml").read_text()
        self.assertIn("verify_windows_stable_release.py --directory",verifier)

class IndependentPublicationReceipt(unittest.TestCase):
    def fixture(self):
        import base64
        version="3.0.245";sha="a"*40;head="b"*40;merge="c"*40
        names=[f"MichelsLife-Windows-v{version}","windows-installed-native-visual","windows-installed-upgrade-proof"]
        artifacts={n:dict(id=i+10,digest="sha256:"+str(i+1)*64) for i,n in enumerate(names)}
        receipt=dict(version=version,source_sha=sha,source_run=12,artifacts=artifacts)
        intent=dict(windows_version=version,source_sha=sha,source_run=12,
            validated_binary_artifact=10,validated_visual_artifact=11,validated_upgrade_artifact=12,
            independent_artifact_verifier_run=21,validated_distribution_head=head,
            validated_distribution_merge=merge,independent_provenance_artifact=90,
            independent_provenance_digest="sha256:"+"f"*64)
        source=dict(total_count=3,artifacts=[dict(name=n,expired=False,**row) for n,row in artifacts.items()])
        proof=dict(id=21,head_sha=head,head_repository=dict(full_name=v.REPO),event="pull_request",
            name="Windows exact artifact verification (no publication)",status="completed",conclusion="success")
        committed=dict(encoding="base64",content=base64.b64encode(json.dumps(receipt).encode()).decode())
        merged=dict(sha=merge,parents=[dict(sha="d"*40),dict(sha=head)])
        out=dict(total_count=1,artifacts=[dict(name="windows-artifact-preflight-provenance",id=90,
            expired=False,digest=intent["independent_provenance_digest"])])
        return intent,receipt,[source,proof,committed,merged,out]
    def test_exact_independent_receipt_required(self):
        i,r,a=self.fixture()
        with patch.object(v,"api",side_effect=a):
            self.assertEqual(v.verify_publication_receipt(i,r),21)
        for key,value in (("source_sha","e"*40),("source_run",99),("validated_binary_artifact",99),
                          ("independent_artifact_verifier_run",99),("validated_distribution_head","e"*40),
                          ("validated_distribution_merge","e"*40),("independent_provenance_artifact",99),
                          ("independent_provenance_digest","sha256:"+"e"*64)):
            i,r,a=self.fixture();i[key]=value
            with self.subTest(key=key),patch.object(v,"api",side_effect=a),self.assertRaises(ValueError):
                v.verify_publication_receipt(i,r)
    def test_changed_duplicate_expired_or_unmerged_artifact_rejected(self):
        for mode in ("duplicate","expired","digest","truncated","red","other-repo","changed-receipt","unmerged","wrong-proof-digest"):
            i,r,a=self.fixture()
            if mode=="duplicate":
                a[0]["artifacts"].append(dict(a[0]["artifacts"][0],id=99));a[0]["total_count"]+=1
            if mode=="expired":a[0]["artifacts"][0]["expired"]=True
            if mode=="digest":a[0]["artifacts"][0]["digest"]="sha256:"+"f"*64
            if mode=="truncated":a[0]["total_count"]+=1
            if mode=="red":a[1]["conclusion"]="failure"
            if mode=="other-repo":a[1]["head_repository"]["full_name"]="other/repo"
            if mode=="changed-receipt":a[2]["content"]="e30="
            if mode=="unmerged":a[3]["parents"].pop()
            if mode=="wrong-proof-digest":a[4]["artifacts"][0]["digest"]="sha256:"+"e"*64
            with self.subTest(mode=mode),patch.object(v,"api",side_effect=a),self.assertRaises(ValueError):
                v.verify_publication_receipt(i,r)
    def test_actual_provenance_must_match_before_publication(self):
        original=dict(source_sha="a"*40,source_run=12,assets_sha256={"Setup.exe":"b"*64})
        self.assertEqual(v.compare_independent_provenance(original,dict(original)),original)
        for bad in (None,{},dict(original,source_run=13),dict(original,assets_sha256={"Setup.exe":"c"*64}),
                    dict(original,publisher_run=9)):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                v.compare_independent_provenance(original,bad)
        workflow=Path(".github/workflows/publish-life-windows-only-destination.yml").read_text()
        self.assertLess(workflow.index("verify_publication_receipt(intent,receipt)"),workflow.index("Download actual same-run Windows binary package"))
        self.assertLess(workflow.index("compare_independent_provenance(generated,independent)"),workflow.index("Bind Windows publisher identity"))

if __name__=="__main__":unittest.main()
