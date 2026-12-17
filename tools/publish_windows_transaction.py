"""Resume only a byte-verified, transaction-bound Windows draft.

No public release is ever edited. A retry of the identical Actions run can
complete missing uploads; foreign, duplicate, partial/corrupt or ambiguous
assets fail closed. Never delete or overwrite an existing release asset.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import os
import re
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.parse import quote

from verify_windows_stable_release import android_feed, api, catalog, model, select_windows
from verify_windows_only_assets import UPGRADE_PINS, require
from verify_latest_life_release import REPO, SOURCE, HEX40, HEX64


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def expected_files(directory, version):
    names = [f"MichelsLife-{kind}v{version}.exe" for kind in ("Setup-", "Portable-", "")]
    expected = {*names, *(n+".sha256" for n in names), "AppBundle.zip",
                "michels_life_icon.ico", "release-provenance.json"}
    paths = {p.name: p for p in directory.iterdir()}
    require(set(paths)==expected and all(p.is_file() and not p.is_symlink() and p.stat().st_size>0
                                         for p in paths.values()), "unexpected local release inventory")
    return {name: (path.stat().st_size, "sha256:"+sha(path)) for name,path in sorted(paths.items())}


def bound_body(notes, version, source_sha, source_run, publisher_run, files):
    require(version in UPGRADE_PINS and HEX40.fullmatch(source_sha)
            and type(source_run) is int and source_run>0
            and type(publisher_run) is int and publisher_run>0, "invalid transaction identity")
    require(notes.strip() and "<!-- michelslife-windows-transaction:" not in notes,
            "invalid release notes")
    payload={"version":version,"source_repo":SOURCE,"source_sha":source_sha,
             "source_run":source_run,"publisher_run":publisher_run,"files":files}
    marker=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return notes.rstrip()+"\n\n<!-- michelslife-windows-transaction:"+marker+" -->"


def exact_release(rows, tag):
    matches=[row for row in rows if isinstance(row,dict) and row.get("tag_name")==tag]
    require(len(matches)<=1, "ambiguous duplicate Windows release tag")
    return matches[0] if matches else None


def placeholder(row):
    # Observed GitHub draft lifecycle: metadata PATCH may return a temporary
    # untagged-<20 hex> identity before the actual tag is created at publication.
    return (isinstance(row,dict) and row.get("draft") is True
            and isinstance(row.get("tag_name"),str)
            and re.fullmatch(r"untagged-[0-9a-f]{20}",row["tag_name"]) is not None)


def transaction_release(rows, tag, title):
    # A temporary tag is not an authorization. A matching title locates a
    # possible draft; inventory still requires the exact cryptographic body
    # marker and immutable ID before any write. Foreign same-title drafts veto
    # creation, as do duplicate exact-tag and placeholder identities.
    matches=[row for row in rows if isinstance(row,dict) and
             (row.get("tag_name")==tag or (placeholder(row) and row.get("name")==title))]
    require(len(matches)<=1,"ambiguous duplicate Windows release tag or draft")
    return matches[0] if matches else None


def inventory(release, tag, title, body, files):
    require(isinstance(release,dict) and type(release.get("id")) is int and release["id"]>0
            and (release.get("tag_name")==tag or placeholder(release)) and release.get("name")==title
            and release.get("body")==body and release.get("target_commitish")=="main"
            and release.get("prerelease") is False
            and type(release.get("draft")) is bool,
            "release does not belong to this exact transaction")
    require((release["draft"] and release.get("published_at") is None)
            or (not release["draft"] and bool(release.get("published_at"))),
            "inconsistent draft/public release state")
    assets=release.get("assets")
    require(isinstance(assets,list) and len(assets)<=len(files), "invalid release asset inventory")
    seen=set()
    ids=set()
    for asset in assets:
        require(isinstance(asset,dict), "invalid release asset")
        name=asset.get("name")
        require(isinstance(name,str) and name in files and name not in seen,
                "unexpected or duplicate release asset")
        seen.add(name)
        asset_id=asset.get("id")
        require(type(asset_id) is int and asset_id>0 and asset_id not in ids,"invalid release asset identity")
        ids.add(asset_id)
        size,digest=files[name]
        require(type(asset.get("size")) is int and asset["size"]==size
                and asset.get("digest")==digest and asset.get("state")=="uploaded",
                "existing release asset is incomplete or has different bytes")
    missing=sorted(set(files)-seen)
    require(release["draft"] or not missing, "public release inventory incomplete")
    return missing


class GitHub:
    def latest(self):
        return api(f"repos/{REPO}/releases/latest")
    def releases(self):
        return catalog()
    def by_id(self, release_id):
        return api(f"repos/{REPO}/releases/{release_id}")
    def require_absent(self, tag):
        # The list is necessary for authenticated drafts; a 404 on the tag
        # endpoint alone is not proof that a draft does not exist.
        for suffix in (f"releases/tags/{tag}",f"git/ref/tags/{tag}"):
            p=subprocess.run(["gh","api",f"repos/{REPO}/{suffix}"],
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            require(p.returncode!=0 and "HTTP 404" in p.stderr,
                    "tag absence not proven; refuse create")
    def create(self, tag, title, body):
        # Create metadata only. The marker is committed before the first upload.
        payload={"tag_name":tag,"target_commitish":"main","name":title,"body":body,
                 "draft":True,"prerelease":False,"make_latest":"false"}
        p=subprocess.run(["gh","api","--method","POST",f"repos/{REPO}/releases","--input","-"],
                         input=json.dumps(payload),text=True,stdout=subprocess.PIPE,check=True)
        return json.loads(p.stdout)
    def upload(self, release_id, tag, path):
        # Explicit release ID prevents upload to any same-name replacement.
        require(type(release_id) is int and release_id>0 and path.is_file() and not path.is_symlink(),
                "invalid upload identity")
        size=path.stat().st_size
        require(0<size<2*1024**3,"invalid upload size")
        endpoint=f"/repos/{REPO}/releases/{release_id}/assets?name={quote(path.name,safe='')}"
        # Use the documented release-asset upload host directly. Stream the
        # file, never put the token on argv or follow an untrusted redirect.
        token=os.environ.get("GH_TOKEN")
        require(bool(token),"missing destination token")
        conn=http.client.HTTPSConnection("uploads.github.com",timeout=180)
        try:
            with path.open("rb") as stream:
                conn.request("POST",endpoint,body=stream,headers={
                    "Authorization":"Bearer "+token,"Content-Type":"application/octet-stream",
                    "Content-Length":str(size),"Accept":"application/vnd.github+json",
                    "User-Agent":"MichelsLife-verified-windows-publisher",
                    "X-GitHub-Api-Version":"2022-11-28"})
                response=conn.getresponse()
                require(response.status==201,"release asset upload did not return HTTP 201")
                raw=response.read(65537)
                require(len(raw)<=65536,"oversized upload response")
                asset=json.loads(raw)
            require(asset.get("name")==path.name and asset.get("size")==size
                    and asset.get("state")=="uploaded" and asset.get("digest")=="sha256:"+sha(path),
                    "uploaded asset receipt differs from verified file")
        finally:
            conn.close()
    def tag_owner(self, tag):
        p=subprocess.run(["gh","api",f"repos/{REPO}/releases/tags/{tag}"],
                         text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if p.returncode==0:
            row=json.loads(p.stdout)
            require(type(row.get("id")) is int,"invalid release tag identity")
            return row["id"]
        require("HTTP 404" in p.stderr,"release tag lookup failed")
        return None
    def rebind(self, release_id, tag, body):
        # Caller has verified the exact prior empty private draft and source.
        subprocess.run(["gh","api","--method","PATCH",f"repos/{REPO}/releases/{release_id}","--input","-"],
                       input=json.dumps({"body":body,"tag_name":tag,"target_commitish":"main"}),text=True,check=True,stdout=subprocess.DEVNULL)
    def download(self, row, target):
        # A newly created draft can be absent from the tag listing even though
        # its ID and assets are authoritative. Download by immutable asset ID.
        for asset in row["assets"]:
            final=target/asset["name"]
            # Reads are idempotent. A transport interruption must not make
            # partially downloaded bytes look verified, nor require repeating
            # the entire already-uploaded transaction. Retry only the failed
            # read, with a fresh private stage and bounded attempts/time.
            for attempt in range(3):
                with tempfile.TemporaryDirectory(prefix=".readback-",dir=target) as tmp:
                    staged=Path(tmp)/asset["name"]
                    try:
                        with staged.open("xb") as stream:
                            subprocess.run(["gh","api",f"repos/{REPO}/releases/assets/{asset['id']}",
                                            "-H","Accept: application/octet-stream"],check=True,stdout=stream,timeout=240)
                    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
                        if attempt==2:raise
                    else:
                        # Successful transport is not byte verification. A
                        # digest/length mismatch is not a retryable failure.
                        require(staged.stat().st_size==asset["size"] and "sha256:"+sha(staged)==asset["digest"],
                                "downloaded release bytes differ from immutable asset")
                        os.link(staged,final)  # create-only, never replace
                        break
                time.sleep(2**(attempt+1))
    def publish(self, release_id, tag):
        payload={"draft":False,"make_latest":"false","tag_name":tag,"target_commitish":"main"}
        subprocess.run(["gh","api","--method","PATCH",f"repos/{REPO}/releases/{release_id}","--input","-"],
                       input=json.dumps(payload),text=True,check=True,stdout=subprocess.DEVNULL)


def prior_transaction_files(files, provenance, previous_run):
    prior=dict(provenance)
    prior["publisher_run"]=previous_run
    raw=(json.dumps(prior,indent=2)+"\n").encode("utf-8")
    return {**files,"release-provenance.json":(len(raw),"sha256:"+hashlib.sha256(raw).hexdigest())}


def validate_recovery_intent(recovery, version, source_sha, source_run, publisher_run):
    require(isinstance(recovery,dict) and set(recovery)=={"draft_id","previous_publisher_run","previous_intent_sha","previous_marker"},
            "invalid explicit empty-draft recovery intent")
    old_run=recovery["previous_publisher_run"]
    require(type(recovery["draft_id"]) is int and recovery["draft_id"]>0
            and type(old_run) is int and old_run>0 and old_run!=publisher_run
            and isinstance(recovery["previous_intent_sha"],str) and HEX40.fullmatch(recovery["previous_intent_sha"])
            and isinstance(recovery["previous_marker"],str) and HEX64.fullmatch(recovery["previous_marker"]),
            "invalid prior transaction identity")
    run=api(f"repos/{REPO}/actions/runs/{old_run}")
    require(run.get("head_sha")==recovery["previous_intent_sha"] and run.get("head_branch")=="main"
            and run.get("event")=="push" and run.get("name")=="Publish verified Windows-only Michel's Life (destination-owned)"
            and run.get("status")=="completed" and run.get("conclusion") in ("failure","cancelled"),
            "prior publisher did not end unsuccessfully on the pinned intent")
    path=f".michelslab/release-intents/windows-only-v{version}.txt"
    blob=api(f"repos/{REPO}/contents/{path}?ref={recovery['previous_intent_sha']}")
    require(blob.get("encoding")=="base64","prior intent unavailable")
    old=json.loads(base64.b64decode(blob["content"]))
    require(old.get("schema")=="michelslab.windows-only-stable-destination-intent.v1"
            and old.get("stable_only") is True and old.get("windows_version")==version
            and old.get("source_sha")==source_sha and old.get("source_run")==source_run
            and old.get("preserve_android_latest")=="v3.0.235-android-v0.2.24",
            "prior intent differs from the exact approved source")
    return recovery


def execute(github, directory, notes, version, source_sha, source_run, publisher_run, recovery=None):
    files=expected_files(directory,version)
    provenance=json.loads((directory/"release-provenance.json").read_text(encoding="utf-8"))
    require(provenance.get("source_repo")==SOURCE and provenance.get("source_sha")==source_sha
            and provenance.get("source_run")==source_run and provenance.get("publisher_run")==publisher_run
            and provenance.get("windows_version")==version,
            "local provenance differs from publication transaction")
    tag="v"+version
    title=f"Michel's Life — Windows v{version}"
    body=bound_body(notes,version,source_sha,source_run,publisher_run,files)
    android_feed(github.latest())
    row=transaction_release(github.releases(),tag,title)
    if recovery is not None:
        release_id=recovery["draft_id"]
        require(row is None or row.get("id")==release_id,"release identity changed")
        row=github.by_id(release_id)
        require(row.get("id")==release_id,"release identity changed")
        require(github.tag_owner(tag) in (None,release_id),"release identity changed")
        if row.get("body")!=body:
            old_run=recovery["previous_publisher_run"]
            prior_files=prior_transaction_files(files,provenance,old_run)
            prior_body=bound_body(notes,version,source_sha,source_run,old_run,prior_files)
            require(prior_body.endswith(":"+recovery["previous_marker"]+" -->"),
                    "prior transaction marker differs from verified bytes")
            inventory(row,tag,title,prior_body,prior_files)
            require(row["draft"] is True and row["assets"]==[],"only an exact empty private draft can be rebound")
            android_feed(github.latest())
            github.rebind(release_id,tag,body)
    else:
        if row is None:
            github.require_absent(tag)
            row=github.create(tag,title,body)
            require(row.get("draft") is True,"creation did not return a draft")
        release_id=row.get("id")
    def current():
        # The exact release-ID endpoint, not an eventually consistent listing,
        # is the authority for a draft. Both tag and listing still veto any
        # conflicting identity; absence from a listing never grants permission
        # to mutate a different release.
        row=github.by_id(release_id)
        require(row.get("id")==release_id,"release identity changed")
        latest=transaction_release(github.releases(),tag,title)
        require(latest is None or latest.get("id")==release_id,"release identity changed")
        require(github.tag_owner(tag) in (None,release_id),"release identity changed")
        missing=inventory(row,tag,title,body,files)
        return row,missing
    row,missing=current()
    for name in missing:
        row,remaining=current()
        require(row["draft"],"release became public before upload")
        if name in remaining:
            android_feed(github.latest())
            github.upload(release_id,tag,directory/name)
    row,missing=current()
    require(not missing,"draft still missing verified assets")
    with tempfile.TemporaryDirectory(prefix="mlv-release-readback-") as temp:
        target=Path(temp)
        github.download(row,target)
        require(expected_files(target,version)==files,"downloaded release bytes differ")
    # Re-check exact release identity and all hashes immediately before any
    # mutation. An already-public identical transaction is read-only.
    row,missing=current()
    require(not missing,"release inventory changed before finalization")
    android_feed(github.latest())
    if row["draft"]:
        github.publish(release_id,tag)
    row,missing=current()
    require(row["draft"] is False and row.get("tag_name")==tag and not missing,"release not final")
    public=model(row,version)
    require(public=={name:digest[7:] for name,(_,digest) in files.items()},
            "public release digest mismatch")
    android_feed(github.latest())
    # Public discovery must converge; a temporary catalog lag is not a new
    # release or permission to edit an already-public tag.
    for attempt in range(6):
        rows=github.releases()
        if exact_release(rows,tag) is not None:
            require(all(select_windows(rows,installed)[0]==tag for installed in (True,False)),
                    "published Windows tag is not selected by both update channels")
            break
        if attempt==5:raise ValueError("published Windows tag absent from release catalog")
        time.sleep(2)
    return row


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--dist",type=Path,required=True)
    p.add_argument("--notes",type=Path,required=True)
    args=p.parse_args()
    version=os.environ["VERSION"]
    source_sha=os.environ["SOURCE_SHA"]
    source_run=int(os.environ["SOURCE_RUN"])
    publisher_run=int(os.environ["GITHUB_RUN_ID"])
    require(version in UPGRADE_PINS,"unapproved release version")
    intent=json.loads(Path(f".michelslab/release-intents/windows-only-v{version}.txt").read_text(encoding="utf-8"))
    recovery=intent.get("recover_empty_draft")
    if recovery is not None:
        recovery=validate_recovery_intent(recovery,version,source_sha,source_run,publisher_run)
    execute(GitHub(),args.dist,args.notes.read_text(encoding="utf-8"),version,source_sha,
            source_run,publisher_run,recovery)
    print(f"WINDOWS_ONLY_RELEASE_VERIFIED: v{version} {source_sha}; Android latest preserved")


if __name__=="__main__":
    main()
