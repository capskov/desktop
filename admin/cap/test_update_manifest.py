import unittest
import xml.etree.ElementTree as ET
from make_update_manifest import manifest

class ManifestTest(unittest.TestCase):
    def test_fork_only(self):
        root = ET.fromstring(manifest("35.0.6", 12))
        self.assertEqual(root.tag, "owncloudclient")
        self.assertEqual(root.findtext("version"), "35.0.6.12")
        self.assertEqual(root.findtext("versionstring"), "Nextcloud CAP Edition 35.0.6-cap.12")
        self.assertEqual(root.findtext("web"), "https://github.com/capskov/desktop/releases")
        self.assertEqual(root.findtext("downloadurl"), "")
    def test_bad_version(self):
        for upstream, build in [("35.0.6-rc1", 1), ("35.0.6", 0), ("35.0.6", 100000), ("https://example.com", 1)]:
            with self.subTest(upstream=upstream, build=build):
                with self.assertRaises(ValueError):
                    manifest(upstream, build)
if __name__ == "__main__":
    unittest.main()
