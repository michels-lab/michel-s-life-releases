import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import assemble_windows_update_unified as a

class CarryForward(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.dist=root/"dist"; self.dist.mkdir()
        self.android=root/"android"; self.android.mkdir()
        self.pins={}
        self.apk="MichelsLife-Android-Direct-v0.2.24.apk"
        for name in a.ANDROID_PINS:
            if name.endswith("-manifest.json"): continue
            (self.android/name).write_bytes(name.encode())
            self.pins[name]=a.digest(self.android/name)
        manifest=dict(sourceSha=a.ANDROID_SOURCE,versionName=a.ANDROID_VERSION,versionCode=a.ANDROID_CODE,
                      signerCertSha256=a.CERT,platform="android",distribution="production-signed",
                      package="com.michelslab.michelslife",sha256=self.pins[self.apk])
        path=self.android/"android-v0.2.24-manifest.json"
        path.write_text(json.dumps(manifest));self.pins[path.name]=a.digest(path)
        path=self.android/"release-provenance.json"
        path.write_text(json.dumps(dict(source_sha=a.ANDROID_SOURCE,source_run=a.ANDROID_RUN,
            publisher_run=a.ANDROID_PUBLISHER,android_version=a.ANDROID_VERSION,
            android_version_code=a.ANDROID_CODE,android_certificate_sha256=a.CERT,assets_sha256=self.pins)))
        self.old=a.digest(path)
        self.previous=dict(tag_name=a.OLD_TAG,draft=False,prerelease=False,assets=[
            dict(name=n,digest="sha256:"+h,size=(self.android/n).stat().st_size)
            for n,h in {**self.pins,"release-provenance.json":self.old}.items()])
        hashes={}
        for i in range(8):
            p=self.dist/f"fixture-{i}";p.write_text(str(i));hashes[p.name]=a.digest(p)
        (self.dist/"release-provenance.json").write_text(json.dumps(dict(windows_version="3.0.236",
            preserve_android_latest=a.OLD_TAG,assets_sha256=hashes,source_sha="b"*40)))
    def run_assemble(self):
        with patch.object(a,"ANDROID_PINS",self.pins),patch.object(a,"OLD_PROVENANCE",self.old):
            a.assemble(self.dist,self.android,self.previous,123)
    def test_carry_forward_exact_bytes_and_distinct_source(self):
        self.run_assemble()
        p=json.loads((self.dist/"release-provenance.json").read_text())
        self.assertEqual(len(list(self.dist.iterdir())),13)
        self.assertEqual(p["source_sha"],"b"*40)
        self.assertEqual(p["android_source_sha"],a.ANDROID_SOURCE)
        self.assertEqual(len(p["assets_sha256"]),12)
        for n,h in self.pins.items():self.assertEqual(a.digest(self.dist/n),h)
    def test_tampered_android_rejected(self):
        (self.android/self.apk).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"carried asset bytes"):self.run_assemble()
        self.assertEqual(len(list(self.dist.iterdir())),9)
    def test_prior_release_draft_rejected(self):
        self.previous["draft"]=True
        with self.assertRaisesRegex(ValueError,"wrong prior"):self.run_assemble()
    def test_wrong_public_hash_rejected(self):
        self.previous["assets"][0]["digest"]="sha256:"+"0"*64
        with self.assertRaisesRegex(ValueError,"prior public asset digest"):self.run_assemble()
    def test_windows_staging_tampered_rejected(self):
        (self.dist/"fixture-0").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"Windows staging"):self.run_assemble()

if __name__=="__main__":unittest.main()
