import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from acquire import TransferBudget
from polyhaven import plan, acquire_model, safe_path, SLUGS

SLUG=SLUGS[0]
BASE="https://dl.polyhaven.org/file/ph-assets/Models/"
MODEL=json.dumps({"asset":{"version":"2.0"},"buffers":[{"uri":"mesh.bin","byteLength":3}],"images":[{"uri":"textures/brick.jpg"}]}).encode()
DATA={"m.gltf":MODEL,"mesh.bin":b"abc","textures/brick.jpg":b"texture"}
def item(path,data):
    return {"url":BASE+path,"size":len(data),"md5":hashlib.md5(data).hexdigest()}
def fixture():
    return {"gltf":{"1k":{"gltf":dict(item("m.gltf",MODEL),include={p:item(p,d) for p,d in DATA.items() if p!="m.gltf"})}}}
class Response(io.BytesIO):
    def __init__(self,b):
        super().__init__(b);self.headers={"Content-Length":str(len(b))}
def fetch(url,*args):
    return Response(DATA[url.removeprefix(BASE)])
class PolyHavenTests(unittest.TestCase):
    def test_plan(self):
        p=plan(SLUG,fixture())
        self.assertEqual(len(p["files"]),3)
        self.assertEqual(p["expected_bytes"],sum(map(len,DATA.values())))
    def test_path_traversal(self):
        for p in ("../x","a/../b","/tmp/x","C:/x","a\\b","%2e%2e/x","CON.txt","a//b"):
            with self.subTest(p=p),self.assertRaises(ValueError):safe_path(p)
    def test_foreign_host(self):
        d=fixture();d["gltf"]["1k"]["gltf"]["url"]="https://example.org/file/ph-assets/m.gltf"
        with self.assertRaises(ValueError):plan(SLUG,d)
    def test_case_collision(self):
        d=fixture();d["gltf"]["1k"]["gltf"]["include"]["MESH.BIN"]=item("mesh.bin",b"abc")
        with self.assertRaises(ValueError):plan(SLUG,d)
    def test_missing_dependencies(self):
        d=fixture();del d["gltf"]["1k"]["gltf"]["include"]
        with self.assertRaises(ValueError):plan(SLUG,d)
    def test_complete_package(self):
        with tempfile.TemporaryDirectory() as root:
            b=TransferBudget(100000,100000)
            result=acquire_model(SLUG,root,b,fixture(),fetch)
            self.assertEqual(result["state"],"downloaded")
            self.assertEqual(result["zip_crc"],"passed")
            with zipfile.ZipFile(Path(root)/result["file"]) as z:
                self.assertEqual(set(z.namelist()),set(DATA)|{"source-manifest.json"})
                self.assertEqual(z.read("mesh.bin"),b"abc")
            self.assertEqual(b.spent,sum(map(len,DATA.values())))
    def test_bad_checksum_no_package(self):
        d=fixture();d["gltf"]["1k"]["gltf"]["include"]["mesh.bin"]["md5"]="0"*32
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):acquire_model(SLUG,root,TransferBudget(),d,fetch)
            self.assertEqual(list(Path(root).iterdir()),[])
    def test_budget_rejects_before_fetch(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):acquire_model(SLUG,root,TransferBudget(8,8),fixture(),fetch)
            self.assertEqual(list(Path(root).iterdir()),[])
    def test_undeclared_dependency(self):
        d=fixture();del d["gltf"]["1k"]["gltf"]["include"]["mesh.bin"]
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):acquire_model(SLUG,root,TransferBudget(),d,fetch)
            self.assertEqual(list(Path(root).iterdir()),[])
if __name__=="__main__":unittest.main()
