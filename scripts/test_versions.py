import unittest
from sync_catalog import compare_versions, variant_tags, sort_history

def v(a,b="1"):
    return {"version":a,"buildVersion":b}

class VersionTests(unittest.TestCase):
    def test_numeric(self):
        self.assertEqual(compare_versions(v("1.10"),v("1.9")),1)
        self.assertEqual(compare_versions(v("1.2"),v("1.3")),-1)
        self.assertEqual(compare_versions(v("1.2.0"),v("1.2")),0)
    def test_build(self):
        self.assertEqual(compare_versions(v("1.2","12"),v("1.2","9")),1)
    def test_unknown(self):
        self.assertIsNone(compare_versions(v("1.2beta"),v("1.2")))
    def test_variants(self):
        self.assertNotEqual(variant_tags("HiTV PRO"),variant_tags("HiTV"))
    def test_sort(self):
        self.assertEqual([a["version"] for a in sort_history([v("1.9"),v("1.10")])],["1.10","1.9"])

if __name__=="__main__": unittest.main()
