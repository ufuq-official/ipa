import json, os, pathlib, tempfile, unittest, zipfile, plistlib
from types import SimpleNamespace
from telegram_intake import validate_credentials, load_credentials, is_approved, inspect

class IntakeTests(unittest.TestCase):
    def test_saved_settings_bom(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"credentials.json"
            for enc in ("utf-8","utf-8-sig","utf-16"):
                p.write_text(json.dumps({"api_id":"123","api_hash":"a"*32}),encoding=enc)
                self.assertEqual(load_credentials(p,lambda: self.fail("Should not ask"))["api_id"],123)
    def test_recover_invalid_settings(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"credentials.json"
            p.write_text("broken")
            cfg=load_credentials(p,lambda:{"api_id":123,"api_hash":"b"*32})
            self.assertEqual(cfg["api_hash"],"b"*32)
    def test_reject_bad_hash(self):
        for x in ("a","a"*31,"x"*32):
            with self.assertRaises(ValueError): validate_credentials({"api_id":1,"api_hash":x})
    def test_approval(self):
        def msg(text,protected=False): return SimpleNamespace(raw_text=text,noforwards=protected)
        self.assertTrue(is_approved([msg("#publish")]))
        self.assertFalse(is_approved([msg("#published")]))
        self.assertFalse(is_approved([msg("#publish"),msg("",True)]))
        self.assertFalse(is_approved([msg("no authorization")]))
    def test_ipa_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"test.ipa"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("Payload/Test.app/Info.plist",plistlib.dumps({"CFBundleIdentifier":"test.app","CFBundleShortVersionString":"1.10"}))
            self.assertEqual(inspect(p),("test.app","1.10"))

if __name__=="__main__": unittest.main()
