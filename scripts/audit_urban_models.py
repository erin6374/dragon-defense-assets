"""Audit fixed Poly Haven batch 003 without downloading provider data."""
import hashlib, io, json, sys, zipfile, struct, math
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

def check(x,msg):
    if not x: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def safe(n):
    p=PurePosixPath(n)
    check(not p.is_absolute() and '..' not in p.parts and '\\' not in n and ':' not in n,'unsafe path')
def image_dims(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return list(struct.unpack('>II',data[16:24]))
    if data.startswith(b'\xff\xd8'):
        i=2
        while i+4<len(data):
            check(data[i]==255,'invalid JPEG marker')
            while i<len(data) and data[i]==255:i+=1
            marker=data[i];i+=1
            if marker in (0xd8,0xd9,0x01) or 0xd0<=marker<=0xd7:continue
            size=int.from_bytes(data[i:i+2],'big')
            if marker in (0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf):
                return [int.from_bytes(data[i+5:i+7],'big'),int.from_bytes(data[i+3:i+5],'big')]
            check(size>=2,'invalid JPEG length');i+=size
    raise ValueError('Unrecognized image header')
def main(source,out):
    out=Path(out);out.mkdir(exist_ok=True)
    raw=Path(source).read_bytes()
    check(sha(raw)=='577bbea476e9c85504de6655c28f756c093b7b9511d9bb28851d93e258896c69','outer digest mismatch')
    z=zipfile.ZipFile(io.BytesIO(raw));check(z.testzip() is None,'outer CRC')
    for n in z.namelist():safe(n)
    inv=json.loads(z.read('inventory.json'))
    expected=json.loads(Path('catalog/batch-003-identities.json').read_text())
    check(inv['records']==expected['records'],'inventory mismatch with durable log')
    results=[]; archives=set(); components={}
    for r in inv['records']:
        b=z.read(r['file']);h=sha(b)
        check(h==r['sha256'] and len(b)==r['bytes'] and h not in archives,'archive mismatch or duplicate');archives.add(h)
        a=zipfile.ZipFile(io.BytesIO(b));check(a.testzip() is None,'nested CRC')
        known={c['path']:c for c in r['component_files']}
        check(set(a.namelist())==set(known)|{'source-manifest.json'},'unexpected members')
        for n,c in known.items():
            safe(n); data=a.read(n);digest=sha(data)
            check(len(data)==c['size'] and digest==c['sha256'] and hashlib.md5(data).hexdigest()==c['md5'],'component mismatch')
            components.setdefault(digest,[]).append(r['id']+'/'+n)
        g=json.loads(a.read(r['main']));check(g['asset']['version']=='2.0','not glTF 2')
        for item in g.get('buffers',[])+g.get('images',[]):
            uri=item.get('uri')
            if uri:check(unquote(uri) in known,'unresolved dependency')
        ac=g['accessors']; meshes=[]
        for mesh in g.get('meshes',[]):
            for p in mesh['primitives']:
                pos=ac[p['attributes']['POSITION']]; vertices=pos['count']
                count=ac[p['indices']]['count'] if 'indices' in p else vertices
                mode=p.get('mode',4)
                tri=count//3 if mode==4 else max(0,count-2) if mode in (5,6) else 0
                meshes.append({'vertices':vertices,'triangles':tri,'mode':mode,'local_position_min':pos.get('min'),'local_position_max':pos.get('max'),'material':p.get('material')})
        images=[]
        for im in g.get('images',[]):
            uri=unquote(im['uri']);data=a.read(uri)
            dim=image_dims(data)
            images.append({'uri':uri,'size':dim,'bytes':len(data),'sha256':sha(data)})
        results.append({'id':r['id'],'source':r['source'],'license':'CC0-1.0','archive':r['file'],'archive_bytes':len(b),'archive_sha256':h,'mesh_count':len(g.get('meshes',[])),'node_count':len(g.get('nodes',[])),'primitive_count':len(meshes),'mesh_definition_vertices':sum(m['vertices'] for m in meshes),'mesh_definition_triangles':sum(m['triangles'] for m in meshes),'materials':len(g.get('materials',[])),'images':images,'primitives':meshes,'nodes':[{k:v for k,v in n.items() if k in ('name','mesh','children','translation','rotation','scale','matrix')} for n in g.get('nodes',[])],'extensions_required':g.get('extensionsRequired',[]),'state':'source_audited_pending_visual_and_runtime_QA'})
        (out/r['file']).write_bytes(b)
    check(len(results)==5,'expected five unique model packages')
    audit={'schema_version':1,'source_run':47627539838,'source_artifact':15977844513,'source_sha256':sha(raw),'license_url':'https://polyhaven.com/license','api_terms':'https://github.com/Poly-Haven/Public-API/blob/master/ToS.md','models':results,'duplicate_component_groups':[v for v in components.values() if len(v)>1],'unique_component_hashes':len(components),'notes':'Triangle and vertex counts refer to mesh definitions, not instanced scene totals. Image dimensions are header-verified, not full pixel decoding. Local bounds are not world collision bounds. No LOD, collision, visual or runtime approval.'}
    (out/'inventory.json').write_text(json.dumps(inv,indent=2)+'\n')
    (out/'geometry-audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    (out/'ATTRIBUTION.txt').write_text('Models from Poly Haven (CC0-1.0). Powered by Poly Haven. https://polyhaven.com/license\n')
    print(json.dumps(audit,indent=2))
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
