"""Resume only a byte-verified, transaction-bound Windows draft.

No public release is ever edited. A retry of the identical Actions run can
complete missing uploads; foreign, duplicate, partial/corrupt or ambiguous
assets fail closed. Never delete or overwrite an existing release asset.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import tempfile
from urllib.parse import quote

from verify_windows_stable_release import android_feed, api, catalog, model, select_windows
from verify_windows_only_assets import UPGRADE_PINS, require
from verify_latest_life_release import REPO, SOURCE, HEX40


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


def inventory(release, tag, title, body, files):
    require(isinstance(release,dict) and type(release.get("id")) is int and release["id"]>0
            and release.get("tag_name")==tag and release.get("name")==title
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
    for asset in assets:
        require(isinstance(asset,dict), "invalid release asset")
        name=asset.get("name")
        require(isinstance(name,str) and name in files and name not in seen,
                "unexpected or duplicate release asset")
        seen.add(name)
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
    def download(self, tag, target):
        subprocess.run(["gh","release","download",tag,"--repo",REPO,"--dir",str(target),
                        "--pattern","*"],check=True)
    def publish(self, release_id):
        payload={"draft":False,"make_latest":"false"}
        subprocess.run(["gh","api","--method","PATCH",f"repos/{REPO}/releases/{release_id}","--input","-"],
                       input=json.dumps(payload),text=True,check=True,stdout=subprocess.DEVNULL)


def execute(github, directory, notes, version, source_sha, source_run, publisher_run):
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
    row=exact_release(github.releases(),tag)
    if row is None:
        github.require_absent(tag)
        row=github.create(tag,title,body)
        require(row.get("draft") is True,"creation did not return a draft")
    release_id=row.get("id")
    def current():
        latest=exact_release(github.releases(),tag)
        require(latest is not None and latest.get("id")==release_id,"release identity changed")
        row=github.by_id(release_id)
        require(row.get("id")==release_id,"release identity changed")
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
        github.download(tag,target)
        require(expected_files(target,version)==files,"downloaded release bytes differ")
    # Re-check exact release identity and all hashes immediately before any
    # mutation. An already-public identical transaction is read-only.
    row,missing=current()
    require(not missing,"release inventory changed before finalization")
    android_feed(github.latest())
    if row["draft"]:
        github.publish(release_id)
    row,missing=current()
    require(row["draft"] is False and not missing,"release not final")
    public=model(row,version)
    require(public=={name:digest[7:] for name,(_,digest) in files.items()},
            "public release digest mismatch")
    android_feed(github.latest())
    require(all(select_windows(github.releases(),installed)[0]==tag for installed in (True,False)),
            "published Windows tag is not selected by both update channels")
    return row


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--dist",type=Path,required=True)
    p.add_argument("--notes",type=Path,required=True)
    args=p.parse_args()
    version=os.environ["VERSION"]
    source_sha=os.environ["SOURCE_SHA"]
    execute(GitHub(),args.dist,args.notes.read_text(encoding="utf-8"),version,source_sha,
            int(os.environ["SOURCE_RUN"]),int(os.environ["GITHUB_RUN_ID"]))
    print(f"WINDOWS_ONLY_RELEASE_VERIFIED: v{version} {source_sha}; Android latest preserved")


if __name__=="__main__":
    main()
