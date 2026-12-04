import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("acquire", Path(__file__).with_name("acquire.py"))
acquire = importlib.util.module_from_spec(spec)
spec.loader.exec_module(acquire)

class KenneyDiscoveryTests(unittest.TestCase):
    page = "https://kenney.nl/assets/car-kit"
    pinned = "https://kenney.nl/media/pages/assets/car-kit/1a312ec241-1775131960/kenney_car-kit.zip"

    def test_publisher_style_link(self):
        body = "<a id='donate-text' href='" + self.pinned + "'>Continue without donating</a>"
        self.assertEqual(acquire.kenney_links(self.page, body), [self.pinned])

    def test_relative_links_and_duplicates(self):
        path = "/media/pages/assets/car-kit/test/kenney_car-kit.zip"
        self.assertEqual(acquire.kenney_links(self.page, '<a href='+path+'></a><a data-download="'+path+'"></a>'), ["https://kenney.nl"+path])

    def test_excludes_other_packs_and_nonpublisher(self):
        body = """<a href='https://example.org/media/pages/assets/car-kit/x.zip'></a>
        <a href='https://kenney.nl.evil.org/media/pages/assets/car-kit/x.zip'></a>
        <a href='https://kenney.nl/media/pages/assets/city-kit-roads/x.zip'></a>
        <a href='http://kenney.nl/media/pages/assets/car-kit/x.zip'></a>"""
        self.assertEqual(acquire.kenney_links(self.page, body), [])

    def test_documented_fallback(self):
        self.assertEqual(acquire.kenney_candidates(self.page, ""), [self.pinned])
        self.assertEqual(acquire.kenney_candidates("https://kenney.nl/assets/city-kit-roads", ""), [])

    def test_live_discovery_preferred(self):
        new = "https://kenney.nl/media/pages/assets/car-kit/new/kenney_car-kit.zip"
        self.assertEqual(acquire.kenney_candidates(self.page, '<a href="'+new+'">Download</a>'), [new, self.pinned])

    def test_ambient_parser(self):
        good = "https://ambientcg.com/get?file=Brick001_1K-JPG.zip"
        bad = "https://example.org/get?file=Brick001_1K-JPG.zip"
        self.assertEqual(acquire.ambient_links(good+"\n"+bad), {"Brick001_1K-JPG.zip":good})

if __name__ == "__main__":
    unittest.main()
