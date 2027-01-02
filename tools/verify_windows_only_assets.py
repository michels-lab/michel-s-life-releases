"""Validate the same-run Windows candidate and native render evidence before publication."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
import shutil
import struct
import zipfile
import zlib
from pathlib import Path

SOURCE = "michels-lab/michel-s-life"
SHA = re.compile(r"[0-9a-f]{64}")
VERSION = re.compile(r"3\.0\.[0-9]+")
# Release predecessor pins independently verified from the public release
# metadata. Add a new pin only after the previous version is actually stable.
UPGRADE_PINS = {"3.0.236": ("3.0.235", "v3.0.235-android-v0.2.24",
                            "2c60bfaeed2a857cf3e9352c992d11945e3cb7b473dcc3b52a508c6f5fafab51"),
                "3.0.237": ("3.0.236", "v3.0.236",
                            "12d9d8a6e6c6eff1519eeff678c3e3c7dc3c9e4d91dfe7989369d4b5f25b0ee0"),
                "3.0.238": ("3.0.237", "v3.0.237",
                            "3116606ffcaa1a66871074975756adc82b7f60480f2ca26ad93ac18ab340b9a0"),
                "3.0.239": ("3.0.238", "v3.0.238",
                            "7ff4b8e8acbde05d3dc1db0055604860f22ca4b351364d4073423eb1cef2a448"),
                "3.0.240": ("3.0.239", "v3.0.239",
                            "e798592a1d2948bbfca592fa293355e5e95f71172d1c5febfcf3cd4d4ea4d0b6"),
                "3.0.241": ("3.0.240", "v3.0.240",
                            "3dc4e2a7bb107c558eca0e4c007e3d22a57a6c2348745d5130c882e005c75e8e"),
                "3.0.242": ("3.0.241", "v3.0.241",
                            "c1ee028b50324899e1a7141ec5594d224bac353e9150cd3b85d039919efe0163"),
                "3.0.243": ("3.0.242","v3.0.242",
                            "af14576d3994c4c2095c3d6b6a6b012144c4b9607545465a476ae42a4d90e18e"),
                "3.0.244": ("3.0.243","v3.0.243",
                            "63deff19685c5d2d26a6cecc80bd2443a8d0e4867b04422fc409f2f1abf52f17"),
                "3.0.245": ("3.0.244","v3.0.244",
                            "6c4cd1e53e116609d9730d253adee2f166f0dee6b016cebf7ac57df496cc7b8c"),
                "3.0.246": ("3.0.245","v3.0.245",
                            "8c0cba973cf3e3ea16dd3ffb7adf874a4971c4f053c9e62ecd0394a1820ace38"),
                "3.0.247": ("3.0.246","v3.0.246",
                            "bb38f0ebc35a07d4b49ad02118f4f33fba813e30e1cc948c9be553b364dfc7ab"),
                "3.0.248": ("3.0.247","v3.0.247",
                            "a73178229587fa07358d88251e9e1822871db2c552663a353c2500e94b886636")}
PRIOR_EXE_PINS = {"3.0.237": "f62ca69764061ef497b394dfc6654c15ac123b44320c48485a53b071863d4fa8",
                  "3.0.238": "bda808651962d05477d01bdf0d54d735cbaac8cde6975f9a30ac1fe8d470ebb3",
                  "3.0.239": "6b3bd563f0f9818d0523dc35ee23ab6a2038a6ca4d97d67f6b926606bd1472f7",
                  "3.0.240": "3efa4f54b2e8eae4c9b1ca3755d0e0de6564e1a99bcb7c15de0945b5b4c1b7d5",
                  "3.0.241": "1f881300740b224f9dbb97b93214574bf4cf74d96a266ae46718e40dc23f7859",
                  "3.0.242": "5443682c9c4401dda984feeec6776cd29e2c6faebce76791a3e96d17124ea2e2",
                  "3.0.243": "9ab887c69240147c8a856e22c586101bd4a26e0611aa747a276d6913671113e1",
                  "3.0.244": "082c9fd67373fe259df42e1bceae5342de351723406eaf2fa3ba5cbd1ee10328",
                  "3.0.245": "4fd332fdb3a049fa895f38f435da540b5cbf7eab1da816e2b25fc8a2b794ae7d",
                  "3.0.246": "1328e22f0019c4e640e08d8d609cddf917526bb307cbdf0ccab1bae045a7d597",
                  "3.0.247": "3820b35b7dcd9351f99e762d1b8683d0a93d9dba33101b334de1a19e309b8d12",
                  "3.0.248": "2b1a9efc2422e762971f51d40623342610fa9b2520e0b281ebd34db3acc023d1"}

RUNTIME_REPAIR_FLAGS = (
    "same_length_corruption","missing_focus_script","exact_index_restored",
    "exact_focus_restored","damaged_generation_retained",
    "existing_profile_directory_retained","synthetic_backup_preserved",
)

def validate_runtime_repair(receipt):
    require(isinstance(receipt,dict) and set(receipt)==set(RUNTIME_REPAIR_FLAGS)|{"status","frames_sha256"}
            and receipt.get("status")=="PASS"
            and all(receipt.get(k) is True for k in RUNTIME_REPAIR_FLAGS)
            and isinstance(receipt.get("frames_sha256"),str) and SHA.fullmatch(receipt["frames_sha256"]),
            "installed runtime repair evidence missing or invalid")
    return receipt

CHAPTER_CHECKS = {"native-chapter-decoded-art-retained-wide", "native-chapter-decoded-art-retained-compact"}

# 245 must prove painted pixels in both installed viewport classes, and actual
# explicit previous-copy cancellation with a damaged neighbor. Decode alone
# or the old 244 native manifest must never authorize this new stable.
CONVERGENCE_245_CHECKS = {"native-chapter-painted-art-contribution-wide",
                          "native-chapter-painted-art-contribution-compact",
                          "native-board-catalog-damaged-neighbor-cancel"}

def validate_convergence_245_checks(checks):
    require(isinstance(checks,list) and checks==sorted(CONVERGENCE_245_CHECKS),
            "245 Chapter painted-pixel or damaged-board recovery evidence missing")
    return checks

AUTO_CLOSE_CHECKS = {"running-predecessor-closed-automatically-without-force",
                     "running-candidate-verified-checkpoint-close",
                     "delayed-image-release-waited-without-force"}

ALARM_LAYOUT_CHECKS = {"native-alarm-schedule-list-audio-stop-without-scroll-wide",
                       "native-alarm-schedule-list-audio-stop-without-scroll-compact",
                       "native-focus-completion-bilingual-dpi-text-and-control-fit",
                       "native-focus-completion-does-not-cover-active-mini",
                       "native-alarm-catalog-damaged-neighbor-previous-export"}

def auto_close_checks(version):
    return AUTO_CLOSE_CHECKS | ({"running-predecessor-verified-checkpoint-close"} if evidence_at_least(version,"3.0.243") else set())

def validate_auto_close_timings(samples,version="3.0.242"):
    """Require actual running app shutdown observations, separate from closed-path proof."""
    begin="MLV_PREPARE_BEGIN"
    clear="MLV_PREPARE_CLEAR_EXISTING"
    blocked="MLV_PREPARE_BLOCKED_LOCK"
    completed="MLV_PREPARE_CLOSE_COMPLETED"
    cooperative=evidence_at_least(version,"3.0.243")
    reinstall="predecessor-reinstall" if cooperative else "legacy-reinstall"
    prior_marker="MLV_PREPARE_CLOSE_REQUESTED_VERIFIED" if cooperative else "MLV_PREPARE_CLOSE_REQUESTED_LEGACY"
    expected=[
        ("predecessor",0,120000,[begin,"MLV_PREPARE_CLEAR_ABSENT"]),
        ("locked-target",7,30000,[begin,blocked]),
        ("candidate",0,120000,[begin,clear]),
        (reinstall,0,120000,[begin,clear]),
        ("running-predecessor",0,120000,[begin,prior_marker,completed,clear]),
        ("running-candidate",0,120000,[begin,"MLV_PREPARE_CLOSE_REQUESTED_VERIFIED",completed,"MLV_PREPARE_CLOSE_RELEASE_WAIT",clear]),
    ]
    require(isinstance(samples,list) and len(samples)==len(expected),"automatic-close timing inventory missing")
    for row,(label,code,limit,markers) in zip(samples,expected):
        # The OS may delay legacy file release too. Accept exactly that
        # one observed transition after process completion, never before
        # shutdown or in a foreign-lock/closed-target sample.
        allowed=[markers]
        if label=="running-predecessor":
            allowed.append(markers[:-1]+["MLV_PREPARE_CLOSE_RELEASE_WAIT",markers[-1]])
        require(isinstance(row,dict) and set(row)=={"label","elapsed_ms","exit_code","prepare_markers"}
                and row["label"]==label and type(row["elapsed_ms"]) is int and 0<row["elapsed_ms"]<=limit
                and type(row["exit_code"]) is int and row["exit_code"]==code
                and row["prepare_markers"] in allowed,"invalid automatic-close timing: "+label)
    return samples

def validate_setup_timings(samples):
    require(isinstance(samples,list) and len(samples)==3, "installer preparation timing evidence missing")
    expected=[("predecessor",0,120000),("locked-target",7,30000),("candidate",0,120000)]
    for row,(label,code,limit) in zip(samples,expected):
        require(isinstance(row,dict) and set(row)=={"label","elapsed_ms","exit_code","prepare_markers"}
                and row["label"]==label and type(row["elapsed_ms"]) is int and 0<row["elapsed_ms"]<=limit
                and type(row["exit_code"]) is int and row["exit_code"]==code
                and isinstance(row["prepare_markers"],list)
                and all(isinstance(mark,str) for mark in row["prepare_markers"]),
                "invalid installer preparation timing: "+label)
        markers=row["prepare_markers"]
        if label=="predecessor":
            require(not markers, "unexpected preparation markers in pinned predecessor")
        else:
            end="MLV_PREPARE_BLOCKED_LOCK" if label=="locked-target" else "MLV_PREPARE_CLEAR_EXISTING"
            require(bool(markers) and len(markers)%2==0 and all(
                markers[i:i+2]==["MLV_PREPARE_BEGIN",end] for i in range(0,len(markers),2)),
                "installer preparation guard did not prove "+label)
    return samples

def validate_language_redundancy(receipt):
    fields={"active_before_sha256","active_after_sha256","reseeded_sha256","held_before_sha256","held_after_sha256"}
    require(isinstance(receipt,dict) and set(receipt)==fields|{"missing_before_restart"}
            and receipt.get("missing_before_restart") is True
            and all(isinstance(receipt.get(k),str) and SHA.fullmatch(receipt[k]) for k in fields),
            "missing or invalid native language redundancy evidence")
    require(receipt["active_before_sha256"]==receipt["active_after_sha256"]==receipt["reseeded_sha256"]
            and receipt["held_before_sha256"]==receipt["held_after_sha256"],
            "native language redundancy changed active or preserved bytes")
    return receipt

def evidence_at_least(version, minimum):
    # A future version inherits earlier evidence, but only after explicit pinning.
    require(version in UPGRADE_PINS, "invalid or unpinned next Windows version")
    return tuple(map(int,version.split("."))) >= tuple(map(int,minimum.split(".")))

MINI_CHECKS = {"native-floating-focus-pause-resume-dismiss-restore-hide",
               "native-floating-focus-close-keeps-app-and-session"}
MINI_COMMAND_CHECK = "native-mini-distinct-transport-and-stale-command-rejected"
PALETTE_TEMPORAL_CHECK = "native-language-navigation-palette-stable"
COMPLETION_CHECKS = {"native-focus-completion-visible-while-hidden",
                     "native-focus-completion-single-event-and-break-distinction"}
OWNER_POLISH_CHECKS = {"visible-focus-music-transport-with-advanced-closed",
                       "native-floating-focus-text-fit-and-music-control"}
RECOVERY_CHECKS = {"native-recovery-two-verified-generations",
                   "native-recovery-verified-staging-before-interruption",
                   "native-interrupted-write-recovery-after-forced-process-stop",
                   "native-recovery-close-checkpoint-verifies-both-stores",
                   "native-recovery-board-dialog-cancel-restore-safety-point",
                   "native-recovery-preference-only-resume",
                   "native-recovery-first-write-two-generations",
                   "native-recovery-domain-records-restored",
                   "native-recovery-resume-warning-default-no-explicit-yes",
                   "native-recovery-exit-warning-default-no-explicit-yes",
                   "native-recovery-exact-content-selection-and-export",
                   "native-device-alarm-external-roundtrip-disabled-idempotent",
                   "native-device-alarm-schedule-dialog-compact-cancel-export-import",
                   "native-device-alarm-local-copy-explicit-cancel-and-consent",
                   "native-device-alarm-stale-consent-rejected",
                   "native-mini-close-checkpoint-suspension-preserves-session",
                   "native-webview-storage-clean-freezes-recovery",
                   "native-recovery-canonical-restore-and-reload",
                   "native-device-alarm-recovery-disabled-and-reloaded",
                   "native-device-alarm-archive-recovery-idempotent",
                   "native-recovery-stale-confirmation-rejected",
                   "native-recovery-confirmed-resume-rotates-and-reloads",
                   "native-save-hint-checkpoint-without-periodic-flush",
                   "native-full-profile-restart-preserves-generations",
                   "native-full-profile-restart-restores-and-reloads",
                   "native-device-audio-import-and-legacy-migration",
                   "native-device-audio-idb-clean-recovery",
                   "native-device-audio-full-profile-restart",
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
                   "native-inactive-account-vaults-survive-full-profile-restart"}
RESTART_CHECKS = ("native-inactive-account-vaults-survive-full-profile-restart",
                  "native-full-profile-restart-preserves-generations",
                  "native-full-profile-restart-restores-and-reloads",
                  "native-device-audio-full-profile-restart",
                  "native-device-language-full-profile-restart",
                  "native-interrupted-write-recovery-after-forced-process-stop")

def verify_recovery_restart(proof, first_pid=None):
    require(isinstance(proof,dict) and set(proof)=={"first_pid","second_pid","profile_removed_before_restart","profile_recreated","checks"},
            "native recovery restart provenance missing")
    first,second=proof["first_pid"],proof["second_pid"]
    require(type(first) is int and first>0 and type(second) is int and second>0 and first!=second and
            (first_pid is None or first==first_pid),"native recovery restart process identity invalid")
    require(proof["profile_removed_before_restart"] is True and proof["profile_recreated"] is True and
            proof["checks"]==list(RESTART_CHECKS),"native recovery restart proof incomplete")
    return proof

def verify_interruption(proof, first_pid):
    require(isinstance(proof,dict) and set(proof)=={"pid","forced_termination","exit_code","stage_verified_before_stop"},
            "native interruption provenance missing")
    require(type(proof["pid"]) is int and proof["pid"]==first_pid and proof["pid"]>0 and
            proof["forced_termination"] is True and proof["stage_verified_before_stop"] is True and
            type(proof["exit_code"]) is int and proof["exit_code"]!=0,
            "native interruption process proof invalid")
    return proof

NEXT_EVIDENCE_DIGESTS = ("native_mini_capture_sha256","native_focus_completion_capture_sha256","cold_startup_frame_sha256",
                        "prior_startup_frame_sha256","upgraded_startup_frame_sha256")

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def png_dimensions(path, min_size=(640,480), max_size=(3000,2000)):
    with path.open("rb") as f:
        require(f.read(8) == b"\x89PNG\r\n\x1a\n", "invalid PNG signature")
        width = height = 0
        seen_data = False
        while True:
            length_bytes = f.read(4)
            require(len(length_bytes) == 4, "truncated PNG")
            length = struct.unpack(">I", length_bytes)[0]
            require(length <= 64 * 1024 * 1024, "oversized PNG chunk")
            kind = f.read(4)
            data = f.read(length)
            crc = f.read(4)
            require(len(kind) == 4 and len(data) == length and len(crc) == 4, "truncated PNG chunk")
            require(zlib.crc32(kind + data) == struct.unpack(">I", crc)[0], "PNG CRC mismatch")
            if not width:
                require(kind == b"IHDR" and length == 13, "PNG lacks IHDR")
                width, height = struct.unpack(">II", data[:8])
                require(min_size[0] <= width <= max_size[0] and min_size[1] <= height <= max_size[1], "PNG dimensions invalid")
            if kind == b"IDAT":
                seen_data = True
            if kind == b"IEND":
                require(length == 0 and seen_data and not f.read(1), "incomplete PNG")
                break
    # Match the master rendered UI gate: CRC and dimensions alone do
    # not prove a PNG actually decodes or contains nontrivial pixels.
    require(path.stat().st_size >= 3000, "native image implausibly small")
    # Only the image stage needs Pillow. Source/provenance checks and the
    # independent public verifier must work before any third-party install.
    from PIL import Image, ImageStat, UnidentifiedImageError
    try:
        with Image.open(path) as raw:
            raw.verify()
        with Image.open(path) as raw:
            require(raw.format == "PNG" and raw.size == (width, height),
                    "native PNG decoded dimensions mismatch")
            raw.load()
            spread = ImageStat.Stat(raw.convert("RGB").resize((80, 80))).stddev
    except (OSError, UnidentifiedImageError, SyntaxError) as exc:
        raise ValueError("native PNG decode failed") from exc
    require(max(spread) >= 9.0, "native image visually near-uniform")
    return width, height

def verify_about_identity(manifest, resize_by_view):
    # Match NativeAboutEvidence.Accept in the exact source host and bind both
    # records to the measured CSS viewports (the host emits wide, then compact).
    metrics = manifest.get("about_metrics")
    require(isinstance(metrics, list) and len(metrics) == 2,
            "native About identity metrics missing")
    def number(obj, key):
        value = obj.get(key) if isinstance(obj, dict) else None
        return value if type(value) is int else 0
    for slot, m in zip(("wide", "compact"), metrics):
        require(isinstance(m, dict) and all(m.get(k) is True for k in
                ("pane", "avatar", "lab", "product", "author")),
                "native About identity incomplete: " + slot)
        # DOM presence alone accepted the 54284154 native screenshots of
        # Dashboard instead of About. Require the exact source hit-test flags.
        require(m.get("productInViewport") is True and m.get("portraitInViewport") is True,
                "native About identity outside viewport: " + slot)
        p, lab, product = (m.get(k) for k in ("portrait", "labSize", "productSize"))
        require(number(p, "width") == 1440 and number(p, "height") == 1920
                and number(p, "renderWidth") >= 170 and number(p, "renderHeight") >= 220,
                "native About canonical portrait missing: " + slot)
        require(all(number(part, "width") > 100 and number(part, "renderWidth") > 0
                    for part in (lab, product)), "native About logo missing: " + slot)
        require(number(m, "socialCount") == 5 and number(m, "socialIcons") == 5,
                "native About social labels/icons missing: " + slot)
        resize = resize_by_view[slot]
        require((number(m, "viewportWidth"), number(m, "viewportHeight")) ==
                (resize["viewportWidth"], resize["viewportHeight"]),
                "native About viewport mismatch: " + slot)


def verify_startup_sample(path, executable_sha, clean_required):
    require(path.is_file(), "startup frame evidence missing")
    m=json.loads(path.read_text(encoding="utf-8-sig"))
    require(m.get("schema")=="michelslab-windows-startup-samples-v1"
            and m.get("executable_sha256")==executable_sha, "startup frame executable mismatch")
    samples=m.get("samples")
    require(isinstance(samples,list) and 12<=len(samples)<=2000, "startup frame coverage insufficient")
    require(all(isinstance(f,dict) and type(f.get("ms")) is int and 0<=f["ms"]<=120000
                and type(f.get("valid")) is int and 72<=f["valid"]<=96
                and type(f.get("distinct")) is int and 1<=f["distinct"]<=f["valid"]
                and f.get("kind") in {"white","black","cover","content"}
                for f in samples), "invalid startup sample")
    gaps=[b["ms"]-a["ms"] for a,b in zip(samples,samples[1:])]
    require(all(g>0 for g in gaps), "startup sample order invalid")
    counts={k:sum(f["kind"]==k for f in samples) for k in ("white","black","content")}
    expected={"sample_count":len(samples),"max_gap_ms":max(gaps),
              **{k+"_count":v for k,v in counts.items()}}
    require(all(type(m.get(k)) is int and m[k]==v for k,v in expected.items()),
            "startup sample summary inconsistent")
    coverage=counts["content"]>=3 and max(gaps)<=1500 and all(f["kind"]=="content" for f in samples[-3:])
    clean=coverage and counts["white"]==0 and counts["black"]==0
    require(coverage and m.get("coverage_ok") is True and m.get("clean") is clean,
            "startup frame coverage or verdict invalid")
    require(not clean_required or clean, "visible startup white/black flash detected")
    return digest(path)


def verify_focus_completion(visual, manifest):
    m=manifest.get("focus_completion_capture")
    require(isinstance(m,dict) and m.get("path")=="windows-focus-completion.png"
            and m.get("capture_method")=="native-composited-screen",
            "native completion capture missing")
    path=visual / m["path"]
    require(path.is_file() and digest(path)==m.get("sha256"), "completion capture digest mismatch")
    dims=png_dimensions(path,(320,135),(1000,600))
    require(dims==(m.get("width"),m.get("height")), "completion capture dimensions mismatch")
    require(m["sha256"]!=manifest["mini_capture"]["sha256"] and
            all(m["sha256"]!=c.get("sha256") for c in manifest["captures"]),
            "completion capture duplicates another surface")
    from PIL import Image
    with Image.open(path) as raw:
        rgb=raw.convert("RGB")
        points=[rgb.getpixel((x,y)) for y in range(8,rgb.height-8,3) for x in range(8,rgb.width-8,3)]
    navy=sum(abs(r-16)<=5 and abs(g-23)<=5 and abs(b-40)<=5 for r,g,b in points)
    cyan=sum(90<=r<=145 and g>=210 and b>=230 for r,g,b in points)
    require(navy>=100 and cyan>=40,"completion brand colors absent from composed capture")
    return digest(path)


def verify_mini_and_startup(visual, manifest):
    startup=manifest.get("startup_metrics")
    require(isinstance(startup,dict) and all(startup.get(k) is True for k in
            ("coverPainted","coverFrontmostBeforeNavigation","defaultBackgroundMatched","releasedAfterReady","coverDisposed"))
            and type(startup.get("elapsedMs")) is int and 0<startup["elapsedMs"]<=240000,
            "native startup lifecycle proof missing")
    m=manifest.get("mini_capture")
    require(isinstance(m,dict) and m.get("path")=="windows-mini-pomodoro.png"
            and m.get("capture_method")=="native-composited-screen",
            "native floating mini capture missing")
    path=visual / m["path"]
    require(path.is_file() and digest(path)==m.get("sha256"), "mini capture digest mismatch")
    dims=png_dimensions(path,(280,120),(1000,600))
    require(dims==(m.get("width"),m.get("height")), "mini capture dimensions mismatch")
    from PIL import Image
    with Image.open(path) as raw:
        rgb=raw.convert("RGB")
        points=[rgb.getpixel((x,y)) for y in range(8,rgb.height-8,3) for x in range(8,rgb.width-8,3)]
    navy=sum(abs(r-16)<=5 and abs(g-23)<=5 and abs(b-40)<=5 for r,g,b in points)
    cyan=sum(90<=r<=145 and g>=210 and b>=230 for r,g,b in points)
    require(navy>=100 and cyan>=40,"mini brand colors absent from composed capture")
    return digest(path)


def verify_startup_brand(visual, manifest):
    startup=manifest.get("startup_metrics",{})
    require(startup.get("officialBrandPainted") is True,"official startup brand proof missing")
    capture=manifest.get("startup_brand_capture",{})
    require(capture.get("path")=="windows-startup-brand.png" and
            capture.get("capture_method")=="native-composited-screen","native startup brand capture missing")
    path=visual/"windows-startup-brand.png"
    require(path.is_file(),"native startup brand capture missing")
    actual=digest(path)
    require(capture.get("sha256")==actual,"startup brand capture digest mismatch")
    width,height=png_dimensions(path,(300,200),(3000,2000))
    require((capture.get("width"),capture.get("height"))==(width,height),"startup brand capture dimensions mismatch")
    from PIL import Image
    with Image.open(path) as im:
        rgb=im.convert("RGB")
        colors={rgb.getpixel((x,y)) for x in range(int(width*.25),int(width*.75),3)
                for y in range(int(height*.30),int(height*.80),3)}
    require(len(colors)>=24,"startup brand capture lacks central color detail")
    for other in [*manifest["captures"],manifest.get("mini_capture",{}),manifest.get("focus_completion_capture",{})]:
        require(other.get("sha256")!=actual,"startup brand capture duplicates another surface")
    return actual

def verify_horizontal_startup_brand(visual, manifest):
    """Require both real installer languages, each at two distinct native sizes."""
    from PIL import Image
    fields=("startup_brand_capture","startup_brand_compact_capture",
            "startup_brand_spanish_capture","startup_brand_spanish_compact_capture")
    filenames=("windows-startup-brand.png","windows-startup-brand-compact.png",
               "windows-startup-brand-es.png","windows-startup-brand-es-compact.png")
    languages=("en","en","es","es")
    for key,lang,credit in (("startup_metrics","en","Developed by"),
                            ("startup_spanish_metrics","es","Desarrollado por")):
        metrics=manifest.get(key,{})
        require(isinstance(metrics,dict) and metrics.get("installLanguage")==lang
                and metrics.get("developerCredit")==credit
                and all(metrics.get(k) is True for k in ("coverPainted","coverFrontmostBeforeNavigation",
                    "defaultBackgroundMatched","releasedAfterReady","coverDisposed","officialBrandPainted"))
                and type(metrics.get("elapsedMs")) is int and metrics["elapsedMs"]>0,
                "native installer language or lifecycle evidence missing")
    hashes,sizes,credit_pixels=[],[],[]
    for key,filename,lang in zip(fields,filenames,languages):
        capture=manifest.get(key,{})
        require(isinstance(capture,dict) and capture.get("path")==filename
                and capture.get("capture_method")=="native-composited-screen"
                and capture.get("layout")=="horizontal-v3-equal"
                and capture.get("language")==lang,"horizontal startup capture identity missing")
        dpi=capture.get("dpi")
        metric_key="startup_metrics" if lang=="en" else "startup_spanish_metrics"
        dpi_key="startupCompactBrandDpi" if "compact" in filename else "startupBrandDpi"
        require(type(dpi) is int and 72<=dpi<=384 and manifest[metric_key].get(dpi_key)==dpi,
                "horizontal startup DPI missing or inconsistent")
        path=visual/filename
        require(path.is_file() and digest(path)==capture.get("sha256"),"horizontal startup capture digest mismatch")
        width,height=png_dimensions(path,(300,200),(3000,2000))
        require((capture.get("width"),capture.get("height"))==(width,height),"horizontal startup dimensions mismatch")
        u=min(dpi/96,width/400,height/240)
        cx=width/2;top=(height-218*u)/2;cy=top+80*u
        side=int(160*u)
        rects=((int(cx-96*u-side/2),int(cy-side/2),side),
               (int(cx+96*u-side/2),int(cy-side/2),side))
        with Image.open(path) as raw:
            rgb=raw.convert("RGB")
            for x,y,n in rects:
                require(n>=100 and x>=0 and y>=0 and x+n<=width and y+n<=height,
                        "horizontal startup mark is clipped or too small")
                pixels=[rgb.getpixel((xx,yy)) for yy in range(y,y+n,2) for xx in range(x,x+n,2)]
                foreground=[p for p in pixels if max(abs(p[0]-5),abs(p[1]-8),abs(p[2]-22))>60]
                require(len(foreground)>=max(40,len(pixels)*.03) and len(set(foreground))>=12,
                        "horizontal startup mark absent or lacks real image detail")
            # The source gate compares actual pixels to independently rendered
            # official marks and localized text. Independently check here that
            # the expected credit region is nonblank and changes by language.
            box=(int(cx+4*u),int(top+202*u),int(cx+188*u),int(top+224*u))
            require(box[0]>=0 and box[1]>=0 and box[2]<=width and box[3]<=height,
                    "localized startup credit is clipped")
            crop=rgb.crop(box)
            require(sum(max(abs(r-5),abs(g-8),abs(b-22))>60 for r,g,b in crop.getdata())>=15,
                    "localized startup credit missing")
            credit_pixels.append((crop.size,crop.tobytes()))
        hashes.append(digest(path));sizes.append((width,height))
    require(len(set(hashes))==4,"duplicate bilingual startup capture")
    for wide,compact in ((0,1),(2,3)):
        require(sizes[wide][0]-sizes[compact][0]>=24 and sizes[wide][1]-sizes[compact][1]>=24,
                "compact startup capture not a distinct smaller native viewport")
    require(credit_pixels[0]!=credit_pixels[2] and credit_pixels[1]!=credit_pixels[3],
            "localized startup credit did not change with installer language")
    for other in [*manifest["captures"],manifest.get("mini_capture",{}),manifest.get("focus_completion_capture",{})]:
        require(other.get("sha256") not in hashes,"horizontal startup duplicates another surface")
    return {
        "native_startup_brand_compact_capture_sha256":hashes[1],
        "native_startup_brand_spanish_capture_sha256":hashes[2],
        "native_startup_brand_spanish_compact_capture_sha256":hashes[3],
        "native_startup_brand_layout":"horizontal-v3-equal",
        "native_startup_languages":["en","es"],
    }

def validate_palette_temporal_metrics(m):
    fields={"path","sha256","frames","brand_frames","heading_frames","bad_frames","elapsed_ms","max_gap_ms"}
    require(isinstance(m,dict) and set(m)==fields and m["path"]=="palette-temporal.json"
            and SHA.fullmatch(str(m["sha256"])), "palette temporal evidence missing or malformed")
    require(all(type(m[k]) is int for k in fields-{"path","sha256"})
            and m["frames"]>=50 and 30<=m["brand_frames"]<=m["frames"]
            and 30<=m["heading_frames"]<=m["frames"] and m["bad_frames"]==0
            and m["elapsed_ms"]>=10000 and 0<m["max_gap_ms"]<=1500,
            "palette temporal coverage or stability invalid")
    return m

def verify_palette_temporal(visual,manifest):
    m=validate_palette_temporal_metrics(manifest.get("palette_temporal"))
    p=visual/"palette-temporal.json"
    require(p.is_file() and p.stat().st_size<=16384 and digest(p)==m["sha256"],
            "palette temporal artifact digest mismatch")
    raw=json.loads(p.read_text(encoding="utf-8-sig"))
    require(isinstance(raw,dict) and raw.get("status")=="PASS" and "firstBad" in raw and raw["firstBad"] is None,
            "palette temporal runtime failed")
    for key,field in (("frames","frames"),("brandFrames","brand_frames"),("headingFrames","heading_frames"),
                      ("badFrames","bad_frames"),("elapsedMs","elapsed_ms"),("maxGapMs","max_gap_ms")):
        require(type(raw.get(key)) is int and raw[key]==m[field],"palette temporal metrics mismatch")
    return m

CHAPTER_246_WORLDS=("dark_kingdom","industrial_forge","samurai_storm","mesoamerican_empire",
    "brutalist_megastructures","desert_apocalypse","gothic_cathedral","celestial_citadel",
    "frostveil_bastion","sunken_sanctuary","verdant_monoliths")
CHAPTER_246_REPAIRED=("mesoamerican_empire","brutalist_megastructures","celestial_citadel",
    "frostveil_bastion","sunken_sanctuary","verdant_monoliths")
CHAPTER_246_PHASES=("dawn","morning","noon","afternoon","night","late","preview")
CHAPTER_246_ROOT="sky/chapter_scene_packs"
CHAPTER_246_METHOD="same-world-afternoon-night-grade-v1"

def chapter_246_paths(worlds, phases):
    return {f"{CHAPTER_246_ROOT}/{w}/{p}.jpg" for w in worlds for p in phases}

def verify_chapter_246(windows):
    """Independently decode actual packaged files and bind exact repair receipt."""
    import io
    from PIL import Image
    receipt_path=windows/"chapter-night-art-receipt.json"
    require(receipt_path.is_file(),"246 Chapter repair receipt missing")
    receipt=json.loads(receipt_path.read_text(encoding="utf-8-sig"))
    expected=chapter_246_paths(CHAPTER_246_WORLDS,CHAPTER_246_PHASES)
    repaired=chapter_246_paths(CHAPTER_246_REPAIRED,("night","late"))
    rows=receipt.get("regenerated")
    catalogue=receipt.get("catalogue")
    require(receipt.get("method")==CHAPTER_246_METHOD and receipt.get("historical_originals_recovered") is False
            and receipt.get("count")==12 and receipt.get("catalogue_validated")==77
            and isinstance(rows,list) and len(rows)==12 and all(isinstance(row,dict) for row in rows)
            and {row.get("path") for row in rows}==repaired and isinstance(catalogue,dict)
            and set(catalogue)==expected,"246 Chapter repair inventory or provenance invalid")
    hashes={}
    with zipfile.ZipFile(windows/"AppBundle.zip") as z:
        names=[i.filename.casefold() for i in z.infolist() if not i.is_dir()]
        require(len(names)==len(set(names)) and expected.issubset(z.namelist()),"246 Chapter bundle inventory invalid")
        for path in sorted(expected):
            data=z.read(path); actual=hashlib.sha256(data).hexdigest()
            with Image.open(io.BytesIO(data)) as im:
                require(im.format=="JPEG","246 Chapter not JPEG: "+path)
                im.load()
                w,h=im.size
                low,high=im.convert("RGB").resize((64,36),Image.Resampling.BILINEAR).convert("L").getextrema()
            require(w>=64 and h>=36 and high>18 and high-low>8,"246 Chapter near-black or damaged: "+path)
            meta=catalogue[path]
            require(isinstance(meta,dict) and meta.get("sha256")==actual
                    and (meta.get("width"),meta.get("height"),meta.get("max"),meta.get("range"))==(w,h,high,high-low),
                    "246 Chapter receipt differs from actual pixels: "+path)
            hashes[path]=actual
        for row in rows:
            path=row["path"];world=path.split("/")[-2]
            donor=f"{CHAPTER_246_ROOT}/{world}/afternoon.jpg"
            before=row.get("before",{});after=row.get("after",{})
            require(row.get("method")==CHAPTER_246_METHOD and row.get("source")==donor
                    and row.get("source_sha256")==hashes[donor] and row.get("new_sha256")==hashes[path]
                    and isinstance(row.get("old_sha256"),str) and SHA.fullmatch(row["old_sha256"])
                    and row["old_sha256"]!=hashes[path] and row["new_sha256"]!=hashes[donor]
                    and isinstance(before,dict) and isinstance(after,dict)
                    and type(before.get("max")) is int and before["max"]<=18
                    and after=={k:v for k,v in catalogue[path].items() if k!="sha256"}
                    and after["max"]>=50 and after["range"]>=25,
                    "246 Chapter regeneration source or metrics invalid: "+path)
    for world in CHAPTER_246_REPAIRED:
        require(hashes[f"{CHAPTER_246_ROOT}/{world}/night.jpg"]!=hashes[f"{CHAPTER_246_ROOT}/{world}/late.jpg"],
                "246 Chapter night/late duplicate: "+world)
    return {"chapter_art_receipt_sha256":digest(receipt_path),"chapter_art_catalogue_count":77,
            "chapter_art_repaired_count":12,"chapter_art_method":CHAPTER_246_METHOD,
            "chapter_art_repaired_hashes":{p:hashes[p] for p in sorted(repaired)}}

def verify_compositor_246(manifest):
    for key in ("startup_metrics","startup_spanish_metrics"):
        metrics=manifest.get(key,{})
        require(isinstance(metrics,dict) and metrics.get("compositorFrameVerified") is True,
                "246 verified native compositor handoff missing: "+key)
    return {"native_compositor_handoff_verified":True}

def validate_246_provenance(p):
    repaired=chapter_246_paths(CHAPTER_246_REPAIRED,("night","late"))
    hashes=p.get("chapter_art_repaired_hashes")
    require(p.get("native_compositor_handoff_verified") is True
            and p.get("chapter_art_catalogue_count")==77 and p.get("chapter_art_repaired_count")==12
            and p.get("chapter_art_method")==CHAPTER_246_METHOD
            and isinstance(p.get("chapter_art_receipt_sha256"),str) and SHA.fullmatch(p["chapter_art_receipt_sha256"])
            and isinstance(hashes,dict) and set(hashes)==repaired
            and all(isinstance(h,str) and SHA.fullmatch(h) for h in hashes.values()),
            "246 artwork/compositor provenance missing")
    for world in CHAPTER_246_REPAIRED:
        require(hashes[f"{CHAPTER_246_ROOT}/{world}/night.jpg"]!=hashes[f"{CHAPTER_246_ROOT}/{world}/late.jpg"],
                "246 duplicate night/late provenance")

PREVIOUS_246_BUNDLE_SHA="78a817b4281211766a00382023e87becb350882d43873b43f1219503840a346c"

def archive_inventory(z):
    names=[i.filename for i in z.infolist() if not i.is_dir()]
    require(len(names)==len({n.casefold() for n in names}),"247 duplicate archive members")
    return set(names)

def verify_language_successor(previous,bundle):
    """247 must inherit exact 246 assets, not claim a second artwork repair."""
    require(previous is not None and previous.is_file()
            and digest(previous)==PREVIOUS_246_BUNDLE_SHA,"247 pinned predecessor bundle mismatch")
    expected=chapter_246_paths(CHAPTER_246_WORLDS,CHAPTER_246_PHASES)
    with zipfile.ZipFile(previous) as old, zipfile.ZipFile(bundle) as new:
        a,b=archive_inventory(old),archive_inventory(new)
        require(a==b and (expected|{"index.html","i18n.js"}).issubset(a),"247 changed or incomplete asset inventory")
        old_index=old.read("index.html").decode("utf-8").replace("\r\n","\n")
        index=new.read("index.html").decode("utf-8").replace("\r\n","\n")
        require("3.0.246" in old_index and "3.0.247" in index
                and old_index.replace("3.0.246","3.0.247")==index,
                "247 index differs beyond version metadata")
        require(new.read("i18n.js") and new.read("i18n.js")!=old.read("i18n.js"),
                "247 language module unchanged or empty")
        hashes={}
        for name in sorted(a-{"index.html","i18n.js"}):
            data=new.read(name)
            require(data==old.read(name),"247 unrelated resource changed: "+name)
            if name in expected:
                require(len(data)>=4 and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"),
                        "247 inherited Chapter JPEG invalid: "+name)
                hashes[name]=hashlib.sha256(data).hexdigest()
    return {"chapter_art_inherited_from":"v3.0.246","chapter_art_baseline_sha256":PREVIOUS_246_BUNDLE_SHA,
            "chapter_art_catalogue_count":77,"chapter_art_preserved_count":77,
            "chapter_art_regenerated_count":0,"chapter_art_inherited_hashes":hashes}

def validate_247_provenance(p):
    expected=chapter_246_paths(CHAPTER_246_WORLDS,CHAPTER_246_PHASES)
    hashes=p.get("chapter_art_inherited_hashes")
    require(p.get("native_compositor_handoff_verified") is True
            and p.get("chapter_art_inherited_from")=="v3.0.246"
            and p.get("chapter_art_baseline_sha256")==PREVIOUS_246_BUNDLE_SHA
            and p.get("chapter_art_catalogue_count")==77 and p.get("chapter_art_preserved_count")==77
            and type(p.get("chapter_art_regenerated_count")) is int and p["chapter_art_regenerated_count"]==0
            and isinstance(hashes,dict) and set(hashes)==expected
            and all(isinstance(h,str) and SHA.fullmatch(h) for h in hashes.values())
            and "chapter_art_repaired_count" not in p and "chapter_art_receipt_sha256" not in p,
            "247 inherited artwork/compositor provenance missing or contradictory")
    return hashes

PREVIOUS_247_BUNDLE_SHA="b0d5dd4e5a04b63888d4e9d5f893e4d75a817878a7752e69cc8a34ee0ecf86c0"

def verify_native_248_successor(previous,bundle):
    """Independently verify the native-only candidate; every other byte is inherited."""
    require(previous is not None and previous.is_file()
            and digest(previous)==PREVIOUS_247_BUNDLE_SHA,"248 pinned predecessor bundle mismatch")
    expected=chapter_246_paths(CHAPTER_246_WORLDS,CHAPTER_246_PHASES)
    with zipfile.ZipFile(previous) as old, zipfile.ZipFile(bundle) as new:
        a,b=archive_inventory(old),archive_inventory(new)
        require(a==b and (expected|{"index.html","i18n.js"}).issubset(a),"248 changed or incomplete asset inventory")
        old_index=old.read("index.html").decode("utf-8").replace("\r\n","\n")
        index=new.read("index.html").decode("utf-8").replace("\r\n","\n")
        require("3.0.247" in old_index and "3.0.248" in index and old_index.replace("3.0.247","3.0.248")==index,
                "248 index differs beyond version metadata")
        hashes={}
        for name in sorted(a-{"index.html"}):
            data=new.read(name)
            require(data==old.read(name),"248 unrelated resource changed: "+name)
            if name in expected:
                require(len(data)>=4 and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"),
                        "248 inherited Chapter JPEG invalid: "+name)
                hashes[name]=hashlib.sha256(data).hexdigest()
    return {"chapter_art_inherited_from":"v3.0.247","chapter_art_baseline_sha256":PREVIOUS_247_BUNDLE_SHA,
            "chapter_art_catalogue_count":77,"chapter_art_preserved_count":77,
            "chapter_art_regenerated_count":0,"chapter_art_inherited_hashes":hashes}

def validate_248_provenance(p):
    require(p.get("chapter_art_inherited_from")=="v3.0.247"
            and p.get("chapter_art_baseline_sha256")==PREVIOUS_247_BUNDLE_SHA,
            "248 inherited baseline mismatch")
    # Reuse the complete existing structural checks; original provenance is immutable.
    return validate_247_provenance({**p,"chapter_art_inherited_from":"v3.0.246",
                                    "chapter_art_baseline_sha256":PREVIOUS_246_BUNDLE_SHA})

def verify(windows, visual, upgrade, dist, version, source_sha, source_run, android_tag, previous_bundle=None):
    require(VERSION.fullmatch(version) and version in UPGRADE_PINS, "invalid or unpinned next Windows version")
    prior_version, prior_tag, prior_hash = UPGRADE_PINS[version]
    require(re.fullmatch(r"[0-9a-f]{40}", source_sha), "invalid source SHA")
    require(type(source_run) is int and source_run > 0, "invalid source run")
    require(re.fullmatch(r"v3\.0\.[0-9]+-android-v0\.2\.[0-9]+", android_tag), "invalid preserved Android tag")
    require((windows / "windows-source-sha.txt").read_text(encoding="utf-8-sig").strip() == source_sha, "Windows source mismatch")
    names = []
    for filename in (f"MichelsLife-Setup-v{version}.exe", f"MichelsLife-Portable-v{version}.exe", f"MichelsLife-v{version}.exe"):
        binary = windows / filename
        require(binary.is_file() and binary.stat().st_size > 1024, "missing Windows binary")
        with binary.open("rb") as f:
            require(f.read(2) == b"MZ", "not a Windows executable")
        fields = (windows / (filename + ".sha256")).read_text(encoding="utf-8-sig").split()
        require(len(fields) == 2 and SHA.fullmatch(fields[0]) and fields[1].lstrip("*") == filename, "checksum filename mismatch")
        require(digest(binary) == fields[0], "binary checksum mismatch")
        names.extend([filename, filename + ".sha256"])
    require(digest(windows / names[2]) == digest(windows / names[4]), "portable alias differs")
    for name in ("MichelsLife-Installed-launch.txt", "MichelsLife-Portable-launch.txt"):
        evidence = (windows / name).read_text(encoding="utf-8-sig")
        require("LAUNCH PASS:" in evidence and "MINIMIZE/RELAUNCH PASS:" in evidence, "runtime proof missing")
    names.extend(["AppBundle.zip", "michels_life_icon.ico"])
    with zipfile.ZipFile(windows / "AppBundle.zip") as archive:
        require("index.html" in archive.namelist() and archive.testzip() is None, "invalid AppBundle")
    require((windows / "michels_life_icon.ico").stat().st_size > 6, "invalid icon")
    manifest_path = visual / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    require(manifest.get("schema") == "michelslab-windows-native-webview2-v2" and manifest.get("status") == "PASS", "native visual proof not accepted")
    require(manifest.get("source_commit") == source_sha and manifest.get("setup_sha256") == digest(windows / names[0]), "native visual candidate mismatch")
    require(manifest.get("installed_executable_sha256") == digest(windows / names[2]), "installed executable differs from canonical Portable payload")
    require(manifest.get("onboarding_confirmed") is True and manifest.get("unexpected_dialog") is False,
            "fresh native onboarding confirmation proof missing or contradictory")
    checks = manifest.get("checks")
    required_checks = {"fresh-onboarding-confirmed-and-persisted", "synthetic-alarm-created",
                       "synthetic-alarm-persisted-after-reload"}
    if evidence_at_least(version,"3.0.237"):
        required_checks |= MINI_CHECKS | COMPLETION_CHECKS
    if evidence_at_least(version,"3.0.238"):
        required_checks |= OWNER_POLISH_CHECKS | RECOVERY_CHECKS | {MINI_COMMAND_CHECK,PALETTE_TEMPORAL_CHECK}
    if evidence_at_least(version,"3.0.241"):
        required_checks |= CHAPTER_CHECKS
    if evidence_at_least(version,"3.0.243"):
        required_checks |= ALARM_LAYOUT_CHECKS
    if evidence_at_least(version,"3.0.245"):
        required_checks |= CONVERGENCE_245_CHECKS
    # Newer pinned versions must retain the complete exact checkpoint set.
    allowed_sets=[required_checks]
    require(isinstance(checks,list) and all(isinstance(check,str) for check in checks)
            and len(checks)==len(set(checks)) and set(checks) in allowed_sets,
            "synthetic runtime persistence proof missing")
    captures = manifest.get("captures")
    require(isinstance(captures, list) and len(captures) == 4, "native captures missing")
    expected = {(surface, viewport) for surface in ("home", "about") for viewport in ("wide", "compact")}
    found, hashes, dimensions, processes = set(), set(), set(), set()
    viewport_dimensions = {}
    for capture in captures:
        surface, viewport = capture["surface"], capture["viewport"]
        key = (surface, viewport)
        require(key in expected and key not in found, "duplicate or unknown native surface")
        found.add(key)
        filename = f"windows-{viewport}-{surface}.png"
        require(capture.get("path") == filename and capture.get("capture_method") == "native-webview2-capturepreview", "unexpected capture source")
        path = visual / filename
        actual = digest(path)
        require(actual == capture.get("sha256") and actual not in hashes, "native image digest mismatch or duplicate")
        hashes.add(actual)
        dims = png_dimensions(path)
        require(dims == (capture.get("width"), capture.get("height")), "native image dimensions mismatch")
        dimensions.add(dims)
        require(viewport not in viewport_dimensions or viewport_dimensions[viewport] == dims, "inconsistent viewport size")
        viewport_dimensions[viewport] = dims
        pid, hwnd = capture.get("pid"), capture.get("hwnd")
        require(type(pid) is int and pid > 0 and type(hwnd) is int and hwnd != 0, "native identity missing")
        processes.add((pid, hwnd))
    require(found == expected and len(dimensions) == 2 and len(processes) == 1 and viewport_dimensions["wide"][0] > viewport_dimensions["compact"][0] and viewport_dimensions["wide"][1] > viewport_dimensions["compact"][1], "native coverage incomplete")
    # The actual monitor preflight and two measured native CSS viewports
    # must agree with the same-run capture set. Do not accept a stale
    # visual manifest just because its four PNG hashes are distinct.
    require(viewport_dimensions["wide"][0]-viewport_dimensions["compact"][0]>=24
            and viewport_dimensions["wide"][1]-viewport_dimensions["compact"][1]>=24,
            "native viewport separation too small")
    display_path=visual / "display-preflight.json"
    require(display_path.is_file(),"missing real display preflight")
    display=json.loads(display_path.read_text(encoding="utf-8-sig"))
    final=display.get("final")
    require(display.get("schema")=="michelslab-native-display-preflight-v1"
            and display.get("status")=="PASS" and isinstance(final,dict),
            "native display preflight not accepted")
    require(all(type(final.get(k)) is int and final[k]>=n for k,n in
                (("width",1600),("height",1000),("workWidth",1500),("workHeight",950))),
            "native display work area insufficient")
    resize=manifest.get("resize_metrics")
    require(isinstance(resize,list) and len(resize)==2 and
            all(isinstance(m,dict) for m in resize),"native resize metrics missing")
    by_view={m.get("viewport"):m for m in resize}
    require(set(by_view)=={"wide","compact"},"native resize slots invalid")
    for key,m in by_view.items():
        require(m.get("windowState")=="Normal" and all(type(m.get(k)) is int and m[k]>0 for k in
                    ("requestedWidth","requestedHeight","actualWindowWidth","actualWindowHeight",
                     "webWidth","webHeight","viewportWidth","viewportHeight","workWidth","workHeight","dpi")),
                "invalid actual native resize metrics")
        require(m["requestedWidth"]<=m["workWidth"] and m["requestedHeight"]<=m["workHeight"]
                and m["viewportWidth"]>=640 and m["viewportHeight"]>=480,
                "native resize outside supported bounds")
        require(viewport_dimensions[key]==(m["webWidth"],m["webHeight"]),
                "native capture and WebView dimensions disagree")
    require(by_view["wide"]["viewportWidth"]-by_view["compact"]["viewportWidth"]>=24
            and by_view["wide"]["viewportHeight"]-by_view["compact"]["viewportHeight"]>=24,
            "native CSS viewport separation too small")
    verify_about_identity(manifest, by_view)
    extra={}
    if version=="3.0.246":
        extra.update(verify_chapter_246(windows))
        extra.update(verify_compositor_246(manifest))
    elif version=="3.0.247":
        extra.update(verify_language_successor(previous_bundle,windows/"AppBundle.zip"))
        extra.update(verify_compositor_246(manifest))
        validate_247_provenance(extra)
    elif version=="3.0.248":
        extra.update(verify_native_248_successor(previous_bundle,windows/"AppBundle.zip"))
        extra.update(verify_compositor_246(manifest))
        validate_248_provenance(extra)
    if evidence_at_least(version,"3.0.238"):
        extra["native_startup_brand_capture_sha256"]=verify_startup_brand(visual,manifest)
        if evidence_at_least(version,"3.0.239"):
            extra.update(verify_horizontal_startup_brand(visual,manifest))
        extra["native_recovery_checks"]=sorted(RECOVERY_CHECKS)
        extra["native_mini_command_checks"]=[MINI_COMMAND_CHECK]
        extra["native_palette_temporal"]=verify_palette_temporal(visual,manifest)
        extra["native_recovery_restart"]=verify_recovery_restart(manifest.get("recovery_restart"),next(iter(processes))[0])
        extra["native_interruption"]=verify_interruption(manifest.get("interruption"),extra["native_recovery_restart"]["first_pid"])
    if evidence_at_least(version,"3.0.237"):
        extra["native_mini_capture_sha256"]=verify_mini_and_startup(visual,manifest)
        extra["native_focus_completion_capture_sha256"]=verify_focus_completion(visual,manifest)
        extra["cold_startup_frame_sha256"]=verify_startup_sample(visual/"cold-startup-frames.json",manifest["installed_executable_sha256"],True)
    upgrade_path = upgrade / "upgrade-manifest.json"
    migration = json.loads(upgrade_path.read_text(encoding="utf-8-sig"))
    require(migration.get("schema") == "michelslab-windows-upgrade-v1" and migration.get("status") == "PASS", "installed upgrade proof not accepted")
    require(migration.get("source_commit") == source_sha and migration.get("from_version") == prior_version and migration.get("prior_release_tag") == prior_tag and migration.get("to_version") == version, "installed upgrade source/version mismatch")
    require(migration.get("candidate_setup_sha256") == digest(windows / names[0]), "installed upgrade Setup mismatch")
    require(migration.get("prior_setup_sha256") == prior_hash, "prior public Setup digest mismatch")
    if evidence_at_least(version,"3.0.238"):
        stage_path=upgrade/"upgrade-stage.json"
        require(stage_path.is_file(),"final upgrade stage receipt missing")
        stage=json.loads(stage_path.read_text(encoding="utf-8-sig"))
        require(isinstance(stage,dict) and stage.get("schema")=="michelslab-windows-upgrade-stage-v1"
                and stage.get("source_commit")==source_sha and stage.get("stage")=="complete"
                and migration.get("stage")=="complete" and type(stage.get("pid")) is int and stage["pid"]>0,
                "final upgrade stage identity incomplete")
        try:
            stamp=datetime.fromisoformat(stage.get("updated_utc"))
            require(stamp.tzinfo is not None and stamp.utcoffset()==timezone.utc.utcoffset(None),
                    "invalid upgrade stage timestamp")
        except (TypeError,ValueError) as exc:
            raise ValueError("invalid upgrade stage timestamp") from exc
        require(migration.get("candidate_portable_sha256")==manifest["installed_executable_sha256"],
                "installed upgrade Portable payload mismatch")
        extra["installed_upgrade_stage_sha256"]=digest(stage_path)
    require(SHA.fullmatch(str(migration.get("synthetic_backup_sha256", ""))), "upgrade digest proof missing")
    require(type(migration.get("profile_files_verified")) is int and migration["profile_files_verified"] >= 2, "prior profile byte proof missing")
    required = {"prior-stable-installed-and-launched", "in-place-upgrade-preserves-prior-profile-bytes",
                "synthetic-backup-preserved", "upgraded-executable-launched", "synthetic-backup-survives-relaunch",
                "uninstall-preserves-synthetic-backup"}
    if evidence_at_least(version,"3.0.237"):
        required.add("upgraded-startup-samples-clean")
        extra["prior_startup_frame_sha256"]=verify_startup_sample(upgrade/"prior-startup-frames.json",PRIOR_EXE_PINS[version],False)
        extra["upgraded_startup_frame_sha256"]=verify_startup_sample(upgrade/"upgraded-startup-frames.json",manifest["installed_executable_sha256"],True)
        require(migration.get("prior_startup_frame_sha256")==extra["prior_startup_frame_sha256"]
                and migration.get("candidate_startup_frame_sha256")==extra["upgraded_startup_frame_sha256"],
                "startup sample upgrade manifest digest mismatch")
    if evidence_at_least(version,"3.0.240"):
        repair=validate_runtime_repair(migration.get("runtime_repair"))
        repair_frames=verify_startup_sample(upgrade/"runtime-repair-startup-frames.json",
                                           manifest["installed_executable_sha256"],True)
        require(repair["frames_sha256"]==repair_frames,"runtime repair frame digest mismatch")
        evidence=(upgrade/"runtime-repair-launch.txt").read_text(encoding="utf-8-sig")
        require("LAUNCH PASS:" in evidence and "MINIMIZE/RELAUNCH PASS:" in evidence,
                "runtime repair launch proof missing")
        extra["installed_runtime_repair"]=repair
    if evidence_at_least(version,"3.0.241"):
        required.add("locked-target-rejected-before-copy")
        if evidence_at_least(version,"3.0.242"):
            required |= auto_close_checks(version)
            extra["installed_setup_timings"]=validate_auto_close_timings(migration.get("setup_timings"),version)
            extra["installed_auto_close_checks"]=sorted(auto_close_checks(version))
        else:
            extra["installed_setup_timings"]=validate_setup_timings(migration.get("setup_timings"))
        extra["native_chapter_checks"]=sorted(CHAPTER_CHECKS)
    if evidence_at_least(version,"3.0.243"):
        extra["native_alarm_layout_checks"]=sorted(ALARM_LAYOUT_CHECKS)
    if evidence_at_least(version,"3.0.244"):
        extra["native_language_redundancy"]=validate_language_redundancy(manifest.get("language_redundancy"))
    if evidence_at_least(version,"3.0.245"):
        extra["native_chapter_recovery_checks"]=validate_convergence_245_checks(
            sorted(set(checks) & CONVERGENCE_245_CHECKS))
    upgrade_checks = migration.get("checks")
    require(isinstance(upgrade_checks,list) and len(upgrade_checks)==len(required) and
            all(isinstance(check,str) for check in upgrade_checks) and set(upgrade_checks)==required,
            "installed upgrade checks incomplete")
    for filename in ("prior-launch.txt", "upgraded-launch.txt"):
        evidence=(upgrade / filename).read_text(encoding="utf-8-sig")
        require("LAUNCH PASS:" in evidence and "MINIMIZE/RELAUNCH PASS:" in evidence, "installed upgrade launch proof missing")
    require(not dist.exists(), "distribution staging directory already exists")
    dist.mkdir(parents=True)
    for name in names:
        shutil.copyfile(windows / name, dist / name)
    provenance = {"schema": 1, "product": "Michel's Life", "platform": "windows",
                  "source_repo": SOURCE, "source_sha": source_sha, "source_run": source_run,
                  "windows_version": version, "preserve_android_latest": android_tag,
                  "installed_executable_sha256": manifest["installed_executable_sha256"],
                  "native_visual_manifest_sha256": digest(manifest_path),
                  "native_display_preflight_sha256": digest(display_path),
                  "installed_upgrade_manifest_sha256": digest(upgrade_path),
                  "upgrade_from_public_tag": prior_tag, "upgrade_from_public_setup_sha256": prior_hash,
                  "assets_sha256": {name: digest(dist / name) for name in names}, **extra}
    (dist / "release-provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--windows", type=Path, required=True)
    parser.add_argument("--visual", type=Path, required=True)
    parser.add_argument("--upgrade", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--run", type=int, required=True)
    parser.add_argument("--android-tag", required=True)
    parser.add_argument("--previous-bundle", type=Path)
    args = parser.parse_args()
    verify(args.windows, args.visual, args.upgrade, args.dist, args.version, args.sha, args.run, args.android_tag, args.previous_bundle)
    print("PASS: exact Windows package and actual native visual manifest verified")
