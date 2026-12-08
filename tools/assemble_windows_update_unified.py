"""Reassemble Windows-only changes into one complete unified release.

Android is an immutable carry-forward of the verified 3.0.235/0.2.24
release; it is never rebuilt, resigned or falsely attributed to Windows SHA.
"""
import argparse
import json
import shutil
from pathlib import Path
from verify_windows_only_assets import digest, require

OLD_TAG = "v3.0.235-android-v0.2.24"
NEW_TAG = "v3.0.236-android-v0.2.24"
ANDROID_VERSION = "0.2.24"
ANDROID_CODE = 26
CERT = "36a9f5144243d14ebade9d38559cfd7d4d9207c1edba01e6f0fbdd5f076a50fa"
ANDROID_SOURCE = "f215871229b262abe79b86efa87131692f25e0eb"
ANDROID_RUN = 45972159767
ANDROID_PUBLISHER = 45972226615
ANDROID_PINS = {
    "android-signing-certificate-v0.2.24.txt": "5cb910cc14ff27b7f171c5c40bc717242b215800c7d2c50e4402038d968373ab",
    "android-v0.2.24-manifest.json": "ecb13edd8068fa7d3a8cf12d713b297c4e44de1c58c49ff978b7b49e74d321aa",
    "MichelsLife-Android-Direct-v0.2.24.apk": "cfa0e6b5176ea4add675c35a456acb83e94800a2f9a3d327ed6f7432069a4d9d",
    "MichelsLife-Android-Direct-v0.2.24.apk.sha256": "090a446a5c7316e0e7f4b85f49c1f41171032dd98bb16f74e975458d637a6f40"
}
OLD_PROVENANCE = "906d5841662ac31e10a8a6cb5a065224ae5a0224d8bbc0a11762cfe1e128afd1"


def assemble(dist, android, previous, publisher_run):
    require(type(publisher_run) is int and publisher_run > 0, "publisher run missing")
    require(previous.get("tag_name") == OLD_TAG and previous.get("draft") is False
            and previous.get("prerelease") is False, "wrong prior public release")
    names = previous.get("assets")
    require(isinstance(names,list), "prior asset metadata missing")
    for name, expected in {**ANDROID_PINS, "release-provenance.json": OLD_PROVENANCE}.items():
        matches = [a for a in names if a.get("name") == name]
        require(len(matches) == 1 and matches[0].get("digest") == "sha256:" + expected,
                "prior public asset digest mismatch: " + name)
        file = android / name
        require(file.is_file() and file.stat().st_size == matches[0].get("size")
                and digest(file) == expected, "carried asset bytes mismatch: " + name)
    provenance_path = dist / "release-provenance.json"
    new = json.loads(provenance_path.read_text())
    old = json.loads((android / "release-provenance.json").read_text())
    require(old.get("source_sha") == ANDROID_SOURCE and old.get("source_run") == ANDROID_RUN
            and old.get("publisher_run") == ANDROID_PUBLISHER
            and old.get("android_version") == ANDROID_VERSION
            and old.get("android_version_code") == ANDROID_CODE
            and old.get("android_certificate_sha256") == CERT,
            "prior Android provenance mismatch")
    require(all(old.get("assets_sha256",{}).get(n) == h for n,h in ANDROID_PINS.items()),
            "prior Android asset provenance mismatch")
    manifest = json.loads((android / "android-v0.2.24-manifest.json").read_text())
    require(manifest.get("sourceSha") == ANDROID_SOURCE and manifest.get("versionName") == ANDROID_VERSION
            and manifest.get("versionCode") == ANDROID_CODE and manifest.get("signerCertSha256") == CERT
            and manifest.get("platform") == "android" and manifest.get("distribution") == "production-signed"
            and manifest.get("package") == "com.michelslab.michelslife"
            and manifest.get("sha256") == ANDROID_PINS["MichelsLife-Android-Direct-v0.2.24.apk"],
            "prior Android manifest mismatch")
    require(new.get("windows_version") == "3.0.236" and new.get("preserve_android_latest") == OLD_TAG,
            "unexpected Windows target or predecessor")
    hashes = new.get("assets_sha256", {})
    require(len(hashes) == 8 and set(p.name for p in dist.iterdir()) == set(hashes) | {"release-provenance.json"}
            and all(digest(dist/n) == h for n,h in hashes.items()), "Windows staging inventory/hash mismatch")
    for name in ANDROID_PINS:
        shutil.copyfile(android / name, dist / name)
        require(digest(dist/name) == ANDROID_PINS[name], "carry-forward copy mismatch")
    new.update(schema=2, platform="unified", android_version=ANDROID_VERSION,
               android_version_code=ANDROID_CODE, android_certificate_sha256=CERT,
               android_source_sha=ANDROID_SOURCE, android_source_run=ANDROID_RUN,
               android_publisher_run=ANDROID_PUBLISHER, android_carried_from=OLD_TAG,
               android_prior_provenance_sha256=OLD_PROVENANCE, publisher_run=publisher_run,
               assets_sha256={**hashes, **ANDROID_PINS})
    provenance_path.write_text(json.dumps(new,indent=2)+"\n",encoding="utf-8")
    require(len(list(dist.iterdir())) == 13, "unified release must have exactly 13 files")


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--dist",type=Path,required=True)
    p.add_argument("--android",type=Path,required=True)
    p.add_argument("--previous",type=Path,required=True)
    p.add_argument("--publisher-run",type=int,required=True)
    a=p.parse_args()
    assemble(a.dist,a.android,json.loads(a.previous.read_text()),a.publisher_run)
