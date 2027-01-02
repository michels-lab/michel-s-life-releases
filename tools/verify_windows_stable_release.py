"""Independent Windows stable channel, preserving the owner's paused Android feed.
Never publish or edit releases; verify public bytes and exact source provenance.
The only supported next version has a pinned predecessor.
"""
import argparse
import base64
import json
import re
from pathlib import Path
from verify_windows_only_assets import digest,require,UPGRADE_PINS,evidence_at_least,NEXT_EVIDENCE_DIGESTS,RECOVERY_CHECKS,MINI_COMMAND_CHECK,verify_recovery_restart,verify_interruption,validate_palette_temporal_metrics,validate_runtime_repair,validate_setup_timings,CHAPTER_CHECKS,validate_auto_close_timings,AUTO_CLOSE_CHECKS,auto_close_checks,ALARM_LAYOUT_CHECKS,validate_language_redundancy,validate_convergence_245_checks
from verify_latest_life_release import api,cmd,sidecar,REPO,SOURCE,HEX40,HEX64
from assemble_windows_update_unified import OLD_TAG,ANDROID_PINS,OLD_PROVENANCE

WINDOWS_TAG="v3.0.236"
WINDOWS_VERSION="3.0.236"
GATES=[
    "Source validation",
    "UI smoke",
    "GRANADA Settings live color persistence",
    "GRANADA classical Focus excerpts",
    "GRANADA - Story Focus touch provenance",
    "GRANADA Data Health and recovery safety",
    "GRANADA - account boundary contract",
    "GRANADA P0 transactional backup restore",
    "GRANADA Quick Mission and original Pomodoro audio",
    "GRANADA cross-platform immersive Focus",
    "GRANADA personal alarms — Windows and Android contracts",
    "GRANADA Chapter Pomodoro and Alarms regression",
    "Windows local build integrity"
]
WINDOWS_238_GATES=("Windows verified update transaction runtime","Windows mini Pomodoro control matrix")
JOBS=("installed-windows / build","installed-windows / upgrade-existing-install","installed-windows / native-visual")
TAG_RE=re.compile(r"^v([0-9]+\.[0-9]+\.[0-9]+)(?:-android-v[0-9]+\.[0-9]+\.[0-9]+)?$")


def android_feed(release):
    require(release.get("tag_name")==OLD_TAG and release.get("draft") is False
            and release.get("prerelease") is False and bool(release.get("published_at")),
            "Android latest was moved or is not final")
    assets=release.get("assets")
    require(isinstance(assets,list), "Android feed has no asset inventory")
    for name,sha in {**ANDROID_PINS,"release-provenance.json":OLD_PROVENANCE}.items():
        found=[a for a in assets if a.get("name")==name]
        require(len(found)==1 and found[0].get("digest")=="sha256:"+sha
                and found[0].get("browser_download_url")==f"https://github.com/{REPO}/releases/download/{OLD_TAG}/{name}",
                "preserved Android asset changed: "+name)


def model(release,version=WINDOWS_VERSION):
    require(version in UPGRADE_PINS,"unapproved Windows version")
    tag="v"+version
    require(release.get("tag_name")==tag and release.get("draft") is False
            and release.get("prerelease") is False and bool(release.get("published_at")),
            "not the pinned Windows-only stable")
    names=[f"MichelsLife-{kind}v{version}.exe" for kind in ("Setup-","Portable-","")]
    expected={*names,*(n+".sha256" for n in names),"AppBundle.zip","michels_life_icon.ico","release-provenance.json"}
    assets=release.get("assets")
    require(isinstance(assets,list) and len(assets)==9,"Windows-only inventory must contain exactly nine assets")
    require({a.get("name") for a in assets}==expected,"Windows-only inventory differs from expected names")
    files={}
    for a in assets:
        name=a["name"];sha=a.get("digest") or ""
        require(type(a.get("size")) is int and a["size"]>0 and sha.startswith("sha256:") and HEX64.fullmatch(sha[7:])
                and a.get("browser_download_url")==f"https://github.com/{REPO}/releases/download/{tag}/{name}",
                "invalid public Windows asset: "+name)
        files[name]=sha[7:]
    return files


def select_windows(releases,installed):
    candidates=[]
    for rel in releases:
        if not isinstance(rel,dict) or rel.get("draft") is not False or rel.get("prerelease") is not False:continue
        tag=rel.get("tag_name","");match=TAG_RE.fullmatch(tag) if isinstance(tag,str) else None
        if not match:continue
        version=match.group(1)
        names=[f"MichelsLife-Setup-v{version}.exe"] if installed else [f"MichelsLife-Portable-v{version}.exe",f"MichelsLife-v{version}.exe"]
        assets=rel.get("assets") or []
        for n in names:
            if all(len([a for a in assets if a.get("name")==name and a.get("browser_download_url")==f"https://github.com/{REPO}/releases/download/{tag}/{name}"])==1
                   and sum(a.get("name")==name for a in assets)==1 for name in (n,n+".sha256")):
                candidates.append((tuple(map(int,version.split("."))),tag,n));break
    require(candidates,"no discoverable Windows stable")
    newest=max(x[0] for x in candidates)
    found=[x for x in candidates if x[0]==newest]
    require(len(found)==1,"ambiguous newest Windows stable")
    return found[0][1:]


def catalog():
    releases=[]
    for page in range(1,11):
        batch=api(f"repos/{REPO}/releases?per_page=100&page={page}")
        require(isinstance(batch,list),"invalid Windows release catalog")
        releases.extend(batch)
        if len(batch)<100:return releases
    raise ValueError("release history exceeds bounded scan")


def validate_provenance(p,files,publisher_run,version=WINDOWS_VERSION):
    require(version in UPGRADE_PINS,"unapproved Windows version")
    _,prior,prior_hash=UPGRADE_PINS[version]
    require(p.get("schema")==1 and p.get("platform")=="windows" and p.get("source_repo")==SOURCE
            and p.get("windows_version")==version and p.get("preserve_android_latest")==OLD_TAG
            and p.get("upgrade_from_public_tag")==prior and p.get("upgrade_from_public_setup_sha256")==prior_hash,
            "Windows source/predecessor provenance mismatch")
    sha=p.get("source_sha");run=p.get("source_run");pub=p.get("publisher_run")
    require(isinstance(sha,str) and HEX40.fullmatch(sha) and type(run) is int and run>0 and type(pub) is int and pub>0,
            "missing Windows source/publisher identity")
    require(publisher_run is None or pub==publisher_run,"wrong completed Windows publisher run")
    require(p.get("assets_sha256")=={n:h for n,h in files.items() if n!="release-provenance.json"},"Windows asset provenance mismatch")
    require(p.get("installed_executable_sha256")==files[f"MichelsLife-Portable-v{version}.exe"],"installed payload mismatch")
    for key in ("native_visual_manifest_sha256","installed_upgrade_manifest_sha256","native_display_preflight_sha256"):
        require(HEX64.fullmatch(str(p.get(key,""))),"missing native evidence digest")
    if evidence_at_least(version,"3.0.237"):
        for key in NEXT_EVIDENCE_DIGESTS:
            require(HEX64.fullmatch(str(p.get(key,""))),"missing startup/mini evidence digest: "+key)
    if evidence_at_least(version,"3.0.238"):
        require(HEX64.fullmatch(str(p.get("native_startup_brand_capture_sha256",""))),"startup brand evidence digest missing")
        if evidence_at_least(version,"3.0.239"):
            startup_hashes=[p.get("native_startup_brand_"+slot+"capture_sha256","")
                            for slot in ("","compact_","spanish_","spanish_compact_")]
            require(p.get("native_startup_brand_layout")=="horizontal-v3-equal"
                    and p.get("native_startup_languages")==["en","es"]
                    and all(isinstance(h,str) and HEX64.fullmatch(h) for h in startup_hashes)
                    and len(set(startup_hashes))==4,"bilingual horizontal startup evidence missing or duplicate")
        require(p.get("native_recovery_checks")==sorted(RECOVERY_CHECKS),"native recovery checkpoints missing or invalid")
        restart=verify_recovery_restart(p.get("native_recovery_restart"))
        verify_interruption(p.get("native_interruption"),restart["first_pid"])
        require(HEX64.fullmatch(str(p.get("installed_upgrade_stage_sha256",""))),"final upgrade stage digest missing")
        require(p.get("native_mini_command_checks")==[MINI_COMMAND_CHECK],"invalid mini command evidence")
        validate_palette_temporal_metrics(p.get("native_palette_temporal"))
    if evidence_at_least(version,"3.0.240"):
        validate_runtime_repair(p.get("installed_runtime_repair"))
    if evidence_at_least(version,"3.0.241"):
        if evidence_at_least(version,"3.0.242"):
            validate_auto_close_timings(p.get("installed_setup_timings"),version)
            require(p.get("installed_auto_close_checks")==sorted(auto_close_checks(version)),"automatic-close proof missing")
        else:
            validate_setup_timings(p.get("installed_setup_timings"))
        require(p.get("native_chapter_checks")==sorted(CHAPTER_CHECKS),"native chapter retention evidence missing")
    if evidence_at_least(version,"3.0.243"):
        require(p.get("native_alarm_layout_checks")==sorted(ALARM_LAYOUT_CHECKS),"native alarm/notice layout and recovery evidence missing")
    if evidence_at_least(version,"3.0.244"):
        validate_language_redundancy(p.get("native_language_redundancy"))
    if evidence_at_least(version,"3.0.245"):
        validate_convergence_245_checks(p.get("native_chapter_recovery_checks"))
    if version=="3.0.246":
        from verify_windows_only_assets import validate_246_provenance
        validate_246_provenance(p)
    elif version=="3.0.247":
        from verify_windows_only_assets import validate_247_provenance
        validate_247_provenance(p)
    elif version=="3.0.248":
        from verify_windows_only_assets import validate_248_provenance
        validate_248_provenance(p)
    return sha,run,pub


CHAPTER_ASSET_STEPS=["Pin existing artwork before the Chapter-only frontend repair",
                     "Verify Chapter repair preserves every packaged artwork and asset"]
FOCUS_ASSET_STEPS=["Pin published artwork before Focus transport repair",
                   "Verify Focus repair preserves all other packaged resources"]
ALARM_ASSET_STEPS=["Pin published artwork before scroll-free alarm layout",
                   "Verify alarm layout preserves Focus and all other resources"]
NATIVE_ONLY_ASSET_STEPS=["Pin exact published 3.0.243 native-only baseline",
                         "Verify native-only repair preserves the entire packaged interior"]
CONVERGENCE_245_ASSET_STEPS=["Pin exact published 3.0.244 recovery-only baseline",
                             "Verify recovery and Chapter repair preserve every unrelated packaged resource"]
APPROVED_INTERIOR_STEPS=["Preserve approved 3.0.238 bundle for startup-only regression",
                         "Reject any unapproved change to the approved interior bundle"]
PROCESS_TREE_STEP="Verify synthetic forced process tree termination in Windows PowerShell"
UPGRADE_STEPS=[
    "Verify both packages and install pinned stable Setup",
    "Retain independently completed predecessor installation checkpoint",
    "Launch prior stable and snapshot synthetic profile",
    "Retain independently completed predecessor checkpoint",
    "Install candidate over prior stable and verify exact profile",
    "Retain independently completed in-place installation checkpoint",
    "Launch upgraded candidate and sample real startup",
    "Uninstall upgraded candidate and verify backup survives",
    "Upload non-private installed upgrade evidence"
]


# The independent verifier must certify the same three immutable artifacts
# that the publisher is about to consume. A green run alone, or a receipt
# for a PR candidate, does not authorize a different exact-main package.
def exact_artifact_inventory(response,expected):
    rows=response.get("artifacts")
    require(isinstance(rows,list) and type(response.get("total_count")) is int
            and response["total_count"]==len(rows) and len(rows)<=100,
            "incomplete artifact inventory")
    for name,record in expected.items():
        require(isinstance(record,dict) and set(record)=={"id","digest"}
                and type(record["id"]) is int and record["id"]>0
                and isinstance(record["digest"],str)
                and re.fullmatch(r"sha256:[0-9a-f]{64}",record["digest"]),
                "invalid independent artifact identity: "+name)
        matching=[r for r in rows if isinstance(r,dict) and r.get("name")==name and r.get("expired") is False]
        require(len(matching)==1 and matching[0].get("id")==record["id"]
                and matching[0].get("digest")==record["digest"],
                "missing, duplicate or changed independent artifact: "+name)


def verify_publication_receipt(intent,receipt):
    version=intent.get("windows_version")
    sha=intent.get("source_sha")
    run=intent.get("source_run")
    require(version in UPGRADE_PINS and evidence_at_least(version,"3.0.245")
            and isinstance(sha,str) and HEX40.fullmatch(sha) and type(run) is int and run>0,
            "invalid independent publication source identity")
    require(receipt.get("version")==version and receipt.get("source_sha")==sha
            and receipt.get("source_run")==run,"independent receipt does not bind exact main source")
    names={f"MichelsLife-Windows-v{version}":"validated_binary_artifact",
           "windows-installed-native-visual":"validated_visual_artifact",
           "windows-installed-upgrade-proof":"validated_upgrade_artifact"}
    artifacts=receipt.get("artifacts")
    require(isinstance(artifacts,dict) and set(artifacts)==set(names),"independent receipt inventory mismatch")
    for name,key in names.items():
        require(isinstance(artifacts[name],dict) and type(intent.get(key)) is int
                and artifacts[name].get("id")==intent[key],"publication intent artifact mismatch: "+name)
    exact_artifact_inventory(api(f"repos/{SOURCE}/actions/runs/{run}/artifacts?per_page=100"),artifacts)
    preflight=intent.get("independent_artifact_verifier_run")
    head=intent.get("validated_distribution_head")
    merge=intent.get("validated_distribution_merge")
    require(type(preflight) is int and preflight>0 and isinstance(head,str) and HEX40.fullmatch(head)
            and isinstance(merge,str) and HEX40.fullmatch(merge),"independent preflight identity invalid")
    proof=api(f"repos/{REPO}/actions/runs/{preflight}")
    require(proof.get("id")==preflight and proof.get("head_sha")==head
            and (proof.get("head_repository") or {}).get("full_name")==REPO
            and proof.get("event")=="pull_request"
            and proof.get("name")=="Windows exact artifact verification (no publication)"
            and proof.get("status")=="completed" and proof.get("conclusion")=="success",
            "independent preflight is not successful exact destination head")
    committed=api(f"repos/{REPO}/contents/.michelslab/qa-intents/windows-artifacts.json?ref={head}")
    try:
        require(committed.get("encoding")=="base64","independent committed receipt encoding")
        raw=base64.b64decode("".join(committed["content"].split()),validate=True)
        require(json.loads(raw)==receipt,"independent committed receipt changed")
    except (KeyError,TypeError,UnicodeError,ValueError) as exc:
        raise ValueError("independent committed receipt mismatch") from exc
    merged=api(f"repos/{REPO}/git/commits/{merge}")
    require(merged.get("sha")==merge and head in {p.get("sha") for p in merged.get("parents",[])},
            "independent destination receipt not integrated by exact merge")
    exact_artifact_inventory(api(f"repos/{REPO}/actions/runs/{preflight}/artifacts?per_page=100"),
        {"windows-artifact-preflight-provenance":{"id":intent.get("independent_provenance_artifact"),
         "digest":intent.get("independent_provenance_digest")}})
    return preflight


def compare_independent_provenance(generated,independent):
    require(isinstance(generated,dict) and isinstance(independent,dict)
            and "publisher_run" not in generated and generated==independent,
            "publisher provenance differs from independent verified artifact")
    return generated


CONVERGENCE_246_ASSET_STEPS=["Pin exact published 3.0.245 artwork baseline",
                             "Verify Chapter artwork inventory and exact refined brand"]

LANGUAGE_247_ASSET_STEPS=["Pin exact published 3.0.246 artwork baseline",
                          "Verify language repair preserves all other packaged resources"]

NATIVE_248_ASSET_STEPS=["Pin exact published 3.0.247 artwork baseline",
                        "Verify Windows 3.0.248 preserves every approved frontend resource"]

def source_gates(sha,run,version=WINDOWS_VERSION):
    require(version in UPGRADE_PINS,"unapproved Windows gate version")
    src=api(f"repos/{SOURCE}/actions/runs/{run}")
    require(src.get("head_sha")==sha and src.get("head_branch")=="main" and src.get("event")=="push"
            and src.get("name")=="Windows first — exact candidate installer" and src.get("status")=="completed" and src.get("conclusion")=="success",
            "wrong exact main Windows installer run")
    jobs=api(f"repos/{SOURCE}/actions/runs/{run}/jobs?per_page=100")["jobs"]
    for name in JOBS:
        matching=[j for j in jobs if j.get("name")==name]
        require(len(matching)==1 and matching[0].get("conclusion")=="success"
                and matching[0].get("status")=="completed","missing or unsuccessful native job: "+name)
        if version=="3.0.240" and name=="installed-windows / build":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing approved interior step inventory")
            actual=[s for s in steps if isinstance(s,dict) and s.get("name") in APPROVED_INTERIOR_STEPS]
            require([s.get("name") for s in actual]==APPROVED_INTERIOR_STEPS and
                    all(s.get("status")=="completed" and s.get("conclusion")=="success" for s in actual),
                    "missing or unsuccessful approved interior comparison")
        if version=="3.0.241" and name=="installed-windows / build":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing chapter asset step inventory")
            actual=[s for s in steps if isinstance(s,dict) and s.get("name") in CHAPTER_ASSET_STEPS]
            require([s.get("name") for s in actual]==CHAPTER_ASSET_STEPS and
                    all(s.get("status")=="completed" and s.get("conclusion")=="success" for s in actual),
                    "missing or unsuccessful chapter asset comparison")
        if version=="3.0.242" and name=="installed-windows / build":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing Focus asset step inventory")
            actual=[s for s in steps if isinstance(s,dict) and s.get("name") in FOCUS_ASSET_STEPS]
            require([s.get("name") for s in actual]==FOCUS_ASSET_STEPS and
                    all(s.get("status")=="completed" and s.get("conclusion")=="success" for s in actual),
                    "missing or unsuccessful exact Focus asset comparison")
        if version=="3.0.243" and name=="installed-windows / build":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing alarm asset step inventory")
            actual=[s for s in steps if isinstance(s,dict) and s.get("name") in ALARM_ASSET_STEPS]
            require([s.get("name") for s in actual]==ALARM_ASSET_STEPS and
                    all(s.get("status")=="completed" and s.get("conclusion")=="success" for s in actual),
                    "missing or unsuccessful exact alarm asset comparison")
        if version=="3.0.244" and name=="installed-windows / build":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing native-only asset step inventory")
            actual=[s for s in steps if isinstance(s,dict) and s.get("name") in NATIVE_ONLY_ASSET_STEPS]
            require([s.get("name") for s in actual]==NATIVE_ONLY_ASSET_STEPS and
                    all(s.get("status")=="completed" and s.get("conclusion")=="success" for s in actual),
                    "missing or unsuccessful exact native-only interior comparison")
        if version=="3.0.245" and name=="installed-windows / build":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing 245 Chapter/recovery asset step inventory")
            actual=[s for s in steps if isinstance(s,dict) and s.get("name") in CONVERGENCE_245_ASSET_STEPS]
            require([s.get("name") for s in actual]==CONVERGENCE_245_ASSET_STEPS and
                    all(s.get("status")=="completed" and s.get("conclusion")=="success" for s in actual),
                    "missing or unsuccessful exact 245 Chapter/recovery interior comparison")
        if version=="3.0.246" and name=="installed-windows / build":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing 246 Chapter artwork step inventory")
            actual=[step for step in steps if isinstance(step,dict) and step.get("name") in CONVERGENCE_246_ASSET_STEPS]
            require([step.get("name") for step in actual]==CONVERGENCE_246_ASSET_STEPS and
                    all(step.get("status")=="completed" and step.get("conclusion")=="success" for step in actual),
                    "missing or unsuccessful exact 246 Chapter artwork regeneration")
        if version=="3.0.247" and name=="installed-windows / build":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing 247 language-only asset step inventory")
            actual=[step for step in steps if isinstance(step,dict) and step.get("name") in LANGUAGE_247_ASSET_STEPS]
            require([step.get("name") for step in actual]==LANGUAGE_247_ASSET_STEPS and
                    all(step.get("status")=="completed" and step.get("conclusion")=="success" for step in actual),
                    "missing or unsuccessful exact 247 language-only interior comparison")
        if version=="3.0.248" and name=="installed-windows / build":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing 248 native-only asset step inventory")
            actual=[step for step in steps if isinstance(step,dict) and step.get("name") in NATIVE_248_ASSET_STEPS]
            require([step.get("name") for step in actual]==NATIVE_248_ASSET_STEPS and
                    all(step.get("status")=="completed" and step.get("conclusion")=="success" for step in actual),
                    "missing or unsuccessful exact 248 native-only interior comparison")
        if evidence_at_least(version,"3.0.238") and name=="installed-windows / native-visual":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing Windows PowerShell process tree regression step inventory")
            step=[s for s in steps if isinstance(s,dict) and s.get("name")==PROCESS_TREE_STEP]
            require(len(step)==1 and step[0].get("status")=="completed" and step[0].get("conclusion")=="success",
                    "missing or unsuccessful Windows PowerShell process tree regression step")
        if evidence_at_least(version,"3.0.238") and name=="installed-windows / upgrade-existing-install":
            steps=matching[0].get("steps")
            require(isinstance(steps,list),"missing phased installed upgrade step inventory")
            actual=[s for s in steps if isinstance(s,dict) and s.get("name") in UPGRADE_STEPS]
            require([s.get("name") for s in actual]==UPGRADE_STEPS and
                    all(s.get("status")=="completed" and s.get("conclusion")=="success" for s in actual),
                    "missing, unordered or unsuccessful phased installed upgrade steps")
    checks=api(f"repos/{SOURCE}/actions/runs?head_sha={sha}&per_page=100")["workflow_runs"]
    required=GATES+list(WINDOWS_238_GATES) if evidence_at_least(version,"3.0.238") else GATES
    for name in required:
        require(any(j.get("name")==name and j.get("head_sha")==sha and j.get("head_branch")=="main"
                    and j.get("event")=="push" and j.get("status")=="completed"
                    and j.get("conclusion")=="success" for j in checks),"missing exact shared/Windows gate: "+name)


def verify_public_chapter_246(bundle, provenance):
    """Bind independently recorded member hashes to the actual downloaded ZIP."""
    import zipfile
    from verify_windows_only_assets import (validate_246_provenance, chapter_246_paths,
        CHAPTER_246_WORLDS, CHAPTER_246_PHASES)
    validate_246_provenance(provenance)
    expected=chapter_246_paths(CHAPTER_246_WORLDS,CHAPTER_246_PHASES)
    repaired=provenance["chapter_art_repaired_hashes"]
    with zipfile.ZipFile(bundle) as z:
        members=[info.filename for info in z.infolist() if not info.is_dir()]
        require(len(members)==len({n.casefold() for n in members}),
                "public 246 Chapter archive contains duplicate member names")
        require(expected.issubset(members),"public 246 Chapter catalogue incomplete")
        for name in sorted(expected):
            data=z.read(name)
            require(len(data)>=4 and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"),
                    "public 246 Chapter JPEG invalid: "+name)
            if name in repaired:
                import hashlib
                require(hashlib.sha256(data).hexdigest()==repaired[name],
                        "public 246 Chapter member differs from independent receipt: "+name)


def verify_public_chapter_247(bundle,provenance,version="3.0.247"):
    """All 77 inherited members must match the independent byte receipt."""
    import hashlib
    import zipfile
    from verify_windows_only_assets import validate_247_provenance, validate_248_provenance, archive_inventory
    require(version in ("3.0.247","3.0.248"),"invalid inherited artwork version")
    hashes=validate_248_provenance(provenance) if version=="3.0.248" else validate_247_provenance(provenance)
    with zipfile.ZipFile(bundle) as z:
        require(set(hashes).issubset(archive_inventory(z)),"public 247 Chapter catalogue incomplete")
        for name,want in sorted(hashes.items()):
            data=z.read(name)
            require(len(data)>=4 and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"),
                    "public 247 inherited JPEG invalid: "+name)
            require(hashlib.sha256(data).hexdigest()==want,
                    "public 247 Chapter differs from independent inherited receipt: "+name)

def verify(directory,publisher_run=None):
    android_feed(api(f"repos/{REPO}/releases/latest"))
    releases=catalog()
    tag,_=select_windows(releases,True)
    version=tag.removeprefix("v")
    require(version in UPGRADE_PINS and tag=="v"+version,"Windows updater selected an unapproved tag")
    require(select_windows(releases,False)[0]==tag,"installed and portable channels disagree")
    rel=api(f"repos/{REPO}/releases/tags/{tag}")
    files=model(rel,version)
    directory.mkdir(parents=True,exist_ok=True)
    args=["gh","release","download",tag,"--repo",REPO,"--dir",str(directory)]
    for name in files:args.extend(["--pattern",name])
    cmd(*args,quiet=True)
    for name,h in files.items():
        require((directory/name).is_file() and digest(directory/name)==h,"public Windows asset hash drift: "+name)
    names=[f"MichelsLife-{kind}v{version}.exe" for kind in ("Setup-","Portable-","")]
    for name in names:sidecar(directory,name,files)
    require(files[names[1]]==files[names[2]],"legacy alias differs from portable")
    p=json.loads((directory/"release-provenance.json").read_text())
    sha,run,pub=validate_provenance(p,files,publisher_run,version)
    if version=="3.0.246":
        verify_public_chapter_246(directory/"AppBundle.zip",p)
    elif version in ("3.0.247","3.0.248"):
        verify_public_chapter_247(directory/"AppBundle.zip",p,version)
    source_gates(sha,run,version)
    publish=api(f"repos/{REPO}/actions/runs/{pub}")
    require(publish.get("name")=="Publish verified Windows-only Michel's Life (destination-owned)"
            and publish.get("event")=="push" and publish.get("head_branch")=="main"
            and publish.get("conclusion")=="success","Windows publisher not successful")
    android_feed(api(f"repos/{REPO}/releases/latest"))
    print(f"VERIFIED_WINDOWS_STABLE: {tag}; nine downloaded hashes, exact source/native/upgrade gates, Android latest unchanged {OLD_TAG}. Physical acceptance not implied.")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--directory",type=Path,default=Path("artifacts/verified-windows"))
    p.add_argument("--expected-publisher-run",type=int)
    a=p.parse_args();verify(a.directory,a.expected_publisher_run)
