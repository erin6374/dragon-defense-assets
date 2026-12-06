"""Build offline-reviewed GLB quality variants from verified source release ZIPs.
Requires glTF Transform CLI 4.1.1; never fetches provider assets.
Budget targets are soft: misses are reported, not hidden.
"""
import hashlib, json, math, struct, subprocess, sys, tempfile, zipfile
from pathlib import Path, PurePosixPath
from audit_urban_models import image_dims

TIERS={'mobile':(256,0.02),'balanced':(512,0.005),'cinematic':(1024,0.0)}
TARGETS={'concrete_road_barrier_02':(500,2500),'concrete_road_barrier':(500,2500),'fire_hydrant':(1000,5000),'painted_wooden_bench':(630,630),'modular_urban_apartments_facade':(15000,50000)}
def check(ok,msg):
    if not ok:raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def run(*args):subprocess.run(['gltf-transform',*map(str,args)],check=True)
def audit_glb(path):
    b=path.read_bytes()
    check(len(b)>=20,'short GLB')
    magic,version,length=struct.unpack_from('<4sII',b)
    check(magic==b'glTF' and version==2 and length==len(b),'GLB header')
    chunks={}; offset=12
    while offset<len(b):
        n,t=struct.unpack_from('<I4s',b,offset); offset+=8
        check(offset+n<=len(b) and n%4==0 and t not in chunks,'invalid chunk')
        chunks[t]=b[offset:offset+n];offset+=n
    g=json.loads(chunks[b'JSON']); binary=chunks.get(b'BIN\x00',b'')
    check(g['asset']['version']=='2.0','invalid asset')
    check(len(g.get('buffers',[]))==1 and 'uri' not in g['buffers'][0] and g['buffers'][0]['byteLength']<=len(binary),'not self-contained')
    views=g.get('bufferViews',[])
    for v in views:check(v.get('buffer',0)==0 and v.get('byteOffset',0)+v['byteLength']<=len(binary),'buffer view out of bounds')
    ac=g['accessors']; tri=0; verts=0; primitives=0
    for m in g['meshes']:
        for p in m['primitives']:
            check(p.get('mode',4)==4,'non-triangle primitive')
            n=ac[p['attributes']['POSITION']]['count']; c=ac[p['indices']]['count'] if 'indices'in p else n
            check(n>0 and c>0 and c%3==0,'empty or invalid primitive')
            tri+=c//3;verts+=n;primitives+=1
    images=[]
    for i in g.get('images',[]):
        check('uri' not in i and 'bufferView'in i,'external image')
        v=views[i['bufferView']]; start=v.get('byteOffset',0); data=binary[start:start+v['byteLength']]
        images.append({'dimensions':image_dims(data),'bytes':len(data),'sha256':digest(data),'mime':i.get('mimeType')})
    return {'bytes':len(b),'sha256':digest(b),'triangles':tri,'vertices':verts,'primitives':primitives,'materials':len(g.get('materials',[])),'images':images,'extensions_required':g.get('extensionsRequired',[])}
def main(source,out):
    source=Path(source);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    catalog=json.loads(Path('catalog/batch-003-geometry-audit.json').read_text())
    results=[]
    for m in catalog['models']:
        slug=m['id'].removesuffix('-1k-gltf'); raw=(source/m['archive']).read_bytes()
        check(digest(raw)==m['archive_sha256'] and len(raw)==m['archive_bytes'],'source hash mismatch')
        original=m['mesh_definition_triangles']
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            with zipfile.ZipFile(source/m['archive']) as z:
                check(z.testzip() is None,'source CRC')
                for n in z.namelist():
                    p=PurePosixPath(n)
                    check(not p.is_absolute() and '..' not in p.parts and '\\' not in n and ':' not in n,'unsafe path')
                z.extractall(tmp)
            manifest=json.loads((tmp/'source-manifest.json').read_text())
            for c in manifest['files']:
                b=(tmp/c['path']).read_bytes()
                check(len(b)==c['size'] and digest(b)==c['sha256'],'component mismatch')
            main=tmp/manifest['main']
            for tier,(maxdim,error) in TIERS.items():
                target=original if tier=='cinematic' else TARGETS[slug][0 if tier=='mobile' else 1]
                ratio=min(1,target/original)
                intermediate=tmp/(tier+'-geo.glb')
                if ratio<1:
                    run('simplify',main,intermediate,'--ratio',str(ratio),'--error',str(error))
                else:run('copy',main,intermediate)
                dest=out/tier/(slug+'.glb');dest.parent.mkdir(exist_ok=True)
                run('resize',intermediate,dest,'--width',maxdim,'--height',maxdim)
                a=audit_glb(dest)
                check(a['triangles']<=original,'triangle count increased')
                check(a['materials']>0 and a['images'],'missing material or textures')
                check(all(max(i['dimensions'])<=maxdim for i in a['images']),'texture exceeds limit')
                results.append({'id':slug,'tier':tier,'path':str(dest.relative_to(out)),'source_url':m['source'],'license':'CC0-1.0','source_archive_sha256':m['archive_sha256'],'source_triangles':original,'target_triangles':target,'target_met':a['triangles']<=target,'simplification_ratio_requested':ratio,'error_limit':error,'metrics':a,'status':'prepared_pending_visual_collision_runtime_QA'})
    check(len(results)==15,'missing variants')
    report={'schema_version':1,'source_release':catalog['release_url'],'source_run':47627539838,'tool':'@gltf-transform/cli@4.1.1','attribution':'Models from Poly Haven (CC0-1.0). Powered by Poly Haven.','license_url':'https://polyhaven.com/license','variants':results,'limitations':'Mesh definition counts, not instance counts. GLB chunk/buffer/image header audit is not Khronos conformance, decoded texture or rendered visual validation. No collisions generated. Source originals preserved.'}
    (out/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
    (out/'ATTRIBUTION.txt').write_text(report['attribution']+'\n'+report['license_url']+'\n')
    for tier in TIERS:
        subset=[r for r in results if r['tier']==tier]
        dest=out/('urban-models-'+tier+'-v1.zip')
        with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for r in subset:z.write(out/r['path'],r['path'])
            z.writestr('manifest.json',json.dumps({**report,'variants':subset},indent=2))
            z.write(out/'ATTRIBUTION.txt','ATTRIBUTION.txt')
        with zipfile.ZipFile(dest) as z:
            check(z.testzip() is None,'package CRC')
            for r in subset:check(digest(z.read(r['path']))==r['metrics']['sha256'],'package hash')
        check(dest.stat().st_size<=100*1024**2,'package exceeds bound')
    print(json.dumps([{'id':r['id'],'tier':r['tier'],'triangles':r['metrics']['triangles'],'target':r['target_triangles'],'target_met':r['target_met'],'bytes':r['metrics']['bytes']} for r in results],indent=2))
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
