"""Poly Haven 1K glTF candidate adapter; explicit invocation only.
Powered by Poly Haven — https://polyhaven.com/our-api
No provider requests at import time. Use the caller's shared TransferBudget.
"""
import hashlib
import json
import re
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit, unquote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from acquire import MAX_FILE, inspect_zip

CREDIT = "Powered by Poly Haven"
LICENSE = "https://polyhaven.com/license"
API = "https://api.polyhaven.com"
TERMS = "https://github.com/Poly-Haven/Public-API/blob/master/ToS.md"
USER_AGENT = "DragonDefenseAssetIntake/0.8 (github.com/erin6374/dragon-defense-assets)"
SLUGS = ("concrete_road_barrier_02", "concrete_road_barrier", "fire_hydrant",
         "painted_wooden_bench", "modular_urban_apartments_facade")
DOWNLOAD_HOST = "dl.polyhaven.org"
MAX_METADATA = 2*1024**2
MAX_COMPONENTS = 40

def safe_path(value):
    if not isinstance(value, str) or not value or len(value)>240:
        raise ValueError("invalid dependency path")
    if any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-/" for c in value):
        raise ValueError("unsafe dependency path")
    if any(p in ("", ".", "..") or p.endswith(".") or p.split(".")[0].upper() in
           {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}
           for p in value.split("/")):
        raise ValueError("unsafe dependency component")
    return value

def validate_url(url, host, prefix):
    p=urlsplit(url)
    if p.scheme!="https" or p.netloc!=host or not p.path.startswith(prefix) or p.fragment:
        raise ValueError("unexpected provider URL")
    return url

class RestrictedRedirect(HTTPRedirectHandler):
    def __init__(self,host,prefix):
        self.host=host; self.prefix=prefix
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        validate_url(newurl,self.host,self.prefix)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def request(url,host,prefix):
    validate_url(url,host,prefix)
    time.sleep(2)
    return build_opener(RestrictedRedirect(host,prefix)).open(
        Request(url,headers={"User-Agent":USER_AGENT}),timeout=30)

def files_endpoint(slug):
    if slug not in SLUGS:
        raise ValueError("asset not in reviewed candidate queue")
    return API+"/v2/files/"+slug

def fetch_metadata(slug):
    url=files_endpoint(slug)
    with request(url,"api.polyhaven.com","/v2/files/") as f:
        body=f.read(MAX_METADATA+1)
    if len(body)>MAX_METADATA:
        raise ValueError("metadata limit exceeded")
    data=json.loads(body)
    if data.get("message")!="OK":
        raise ValueError("unexpected API response")
    return data["data"]

def plan(slug, data):
    """Select only explicit 1K glTF and its declared include map. No guessed URLs."""
    files_endpoint(slug)
    model=data["gltf"]["1k"]["gltf"]
    main=safe_path(unquote(urlsplit(model["url"]).path.rsplit("/",1)[-1]))
    if not main.endswith(".gltf"):
        raise ValueError("expected glTF JSON")
    includes=model.get("include")
    if not isinstance(includes,dict) or not includes:
        raise ValueError("missing declared glTF dependencies")
    items=[]; names=set()
    for path, entry in [(main,model),*includes.items()]:
        safe_path(path)
        if path.casefold() in names or path.casefold()=="source-manifest.json":
            raise ValueError("duplicate or reserved package path")
        names.add(path.casefold())
        url=validate_url(entry["url"],DOWNLOAD_HOST,"/file/ph-assets/")
        size=entry["size"]; md5=entry["md5"]
        if type(size) is not int or not 0<size<=MAX_FILE:
            raise ValueError("invalid component size")
        if not isinstance(md5,str) or not re.fullmatch(r"[a-fA-F0-9]{32}",md5):
            raise ValueError("invalid publisher checksum")
        items.append({"path":path,"url":url,"size":size,"md5":md5.lower()})
    if len(items)>MAX_COMPONENTS or sum(x["size"] for x in items)>MAX_FILE-1024**2:
        raise ValueError("model package exceeds acquisition bounds")
    return {"provider":"polyhaven","id":slug+"-1k-gltf","source":"https://polyhaven.com/a/"+slug,
            "metadata_url":files_endpoint(slug),"claimed_license":"CC0-1.0","license_url":LICENSE,
            "api_terms":TERMS,"credit":CREDIT,"main":main,"files":items,
            "expected_bytes":sum(x["size"] for x in items),"review":"pending"}

def verify_dependencies(path, manifest):
    data=json.loads(path.read_text(encoding="utf-8"))
    if data.get("asset",{}).get("version")!="2.0":
        raise ValueError("not glTF 2.0")
    known={x["path"] for x in manifest["files"]}
    for item in data.get("buffers",[])+data.get("images",[]):
        uri=item.get("uri")
        if uri is None or uri.startswith("data:"):continue
        if safe_path(unquote(uri)) not in known:
            raise ValueError("undeclared glTF dependency: "+uri)

def acquire_model(slug,root,budget,metadata=None,fetch=request):
    """Caller must enforce daily batch gate and artifact cap. No automatic execution."""
    manifest=plan(slug,metadata if metadata is not None else fetch_metadata(slug))
    if manifest["expected_bytes"]>budget.max_total-budget.spent:
        raise ValueError("model exceeds remaining batch budget")
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    dest=root/(manifest["id"]+".zip")
    if dest.exists():raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        work=Path(temp)
        for entry in manifest["files"]:
            path=work/PurePosixPath(entry["path"])
            path.parent.mkdir(parents=True,exist_ok=True)
            with fetch(entry["url"],DOWNLOAD_HOST,"/file/ph-assets/") as response, path.open("wb") as out:
                budget.copy(response,out)
            blob=path.read_bytes()
            if len(blob)!=entry["size"] or hashlib.md5(blob).hexdigest()!=entry["md5"]:
                raise ValueError("publisher size or checksum mismatch: "+entry["path"])
            entry["sha256"]=hashlib.sha256(blob).hexdigest()
        verify_dependencies(work/manifest["main"],manifest)
        archive=work/"candidate.zip"
        with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for entry in manifest["files"]:
                z.write(work/PurePosixPath(entry["path"]),entry["path"])
            z.writestr("source-manifest.json",json.dumps(manifest,indent=2))
        if archive.stat().st_size>MAX_FILE:
            raise ValueError("resulting archive exceeds limit")
        record=inspect_zip(archive)
        record.update({k:v for k,v in manifest.items() if k!="files"})
        record.update(state="downloaded",file=dest.name,bytes=archive.stat().st_size,
                      sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                      component_files=manifest["files"])
        archive.rename(dest)
    return record
