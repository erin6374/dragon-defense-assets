import importlib.util
import unittest
import io
import tempfile
import zipfile
from unittest.mock import patch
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

class MockResponse(io.BytesIO):
    def __init__(self,data,declared=None):
        super().__init__(data)
        self.headers={} if declared is None else {'Content-Length':str(declared)}
        self.requests=[]
    def read(self,n=-1):
        self.requests.append(n)
        return super().read(n)

class BudgetTests(unittest.TestCase):
    def test_exact_declared_limit(self):
        b=acquire.TransferBudget(8,8); out=io.BytesIO()
        self.assertEqual(b.copy(MockResponse(b'12345678',8),out),8)
        self.assertEqual(b.spent,8)
        self.assertEqual(out.getvalue(),b'12345678')
    def test_oversized_header_no_read(self):
        b=acquire.TransferBudget(8,10); src=MockResponse(b'123456789',9)
        with self.assertRaises(ValueError):b.copy(src,io.BytesIO())
        self.assertEqual(src.requests,[])
        self.assertEqual(b.spent,0)
    def test_unknown_length_never_exceeds_limit(self):
        b=acquire.TransferBudget(8,10); src=MockResponse(b'123456789')
        with self.assertRaises(ValueError):b.copy(src,io.BytesIO())
        self.assertEqual(b.spent,8)
        self.assertEqual(src.tell(),8)
    def test_short_transfer_charged_and_rejected(self):
        b=acquire.TransferBudget(8,10)
        with self.assertRaises(ValueError):b.copy(MockResponse(b'123',5),io.BytesIO())
        self.assertEqual(b.spent,3)
        with self.assertRaises(ValueError):b.copy(MockResponse(b'12345678',8),io.BytesIO())
        self.assertEqual(b.spent,3)
    def test_budget_accumulates_across_attempts(self):
        b=acquire.TransferBudget(8,10)
        b.copy(MockResponse(b'123456',6),io.BytesIO())
        b.copy(MockResponse(b'abcd',4),io.BytesIO())
        self.assertEqual(b.spent,10)
    def test_unknown_short_response(self):
        b=acquire.TransferBudget(8,10)
        self.assertEqual(b.copy(MockResponse(b'123'),io.BytesIO()),3)
        self.assertEqual(b.spent,3)
    def test_zip_crc_and_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.zip'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('car.glb',b'model')
                z.writestr('LICENSE.txt',b'CC0')
            v=acquire.inspect_zip(p)
            self.assertEqual(v['zip_crc'],'passed')
            self.assertEqual(v['asset_file_entries'],1)
            self.assertEqual(v['license_entries'],['LICENSE.txt'])
            with patch.object(acquire,'MAX_UNPACKED',1):
                with self.assertRaises(ValueError):acquire.inspect_zip(p)
    def test_nonzip_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.zip';p.write_bytes(b'not a zip')
            with self.assertRaises(zipfile.BadZipFile):acquire.inspect_zip(p)

if __name__ == "__main__":
    unittest.main()
