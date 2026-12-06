"""Generate conservative scene-coordinate proxy candidates from published GLBs.
No physics ownership, world placement, or game integration is changed.
"""
import hashlib, json, math, struct, sys, zipfile
from pathlib import Path

def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
I=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
def multiply(a,b):
    return [sum(a[k*4+r]*b[c*4+k] for k in range(4)) for c in range(4) for r in range(4)]
def transform(m,p):
    return [sum(m[k*4+r]*p[k] for k in range(3))+m[12+r] for r in range(3)]
def node_matrix(n):
    if 'matrix' in n:
        require(len(n['matrix'])==16,'bad matrix')
        return n['matrix']
    x,y,z,w=n.get('rotation',[0,0,0,1])
    require(abs(x*x+y*y+z*z+w*w-1)<0.002,'non-unit quaternion')
    sx,sy,sz=n.get('scale',[1,1,1]); tx,ty,tz=n.get('translation',[0,0,0])
    return [(1-2*(y*y+z*z))*sx,2*(x*y+z*w)*sx,2*(x*z-y*w)*sx,0,
            2*(x*y-z*w)*sy,(1-2*(x*x+z*z))*sy,2*(y*z+x*w)*sy,0,
            2*(x*z+y*w)*sz,2*(y*z-x*w)*sz,(1-2*(x*x+y*y))*sz,0,tx,ty,tz,1]
def parse_glb(b):
    magic,ver,n=struct.unpack_from('<4sII',b)
    require(magic==b'glTF' and ver==2 and n==len(b),'invalid GLB')
    chunks={}; p=12
    while p<len(b):
        size,typ=struct.unpack_from('<I4s',b,p);p+=8
        require(p+size<=len(b) and typ not in chunks,'invalid chunk')
        chunks[typ]=b[p:p+size];p+=size
    return json.loads(chunks[b'JSON']),chunks[b'BIN\x00']
def bounds(b):
    g,bin=parse_glb(b)
    require(not g.get('skins') and not g.get('animations') and not g.get('extensionsRequired'),'only static uncompressed GLB supported')
    lo=[math.inf]*3; hi=[-math.inf]*3; count=0; instances=0
    def visit(idx,parent,ancestors):
        nonlocal count,instances
        require(idx not in ancestors,'node cycle')
        n=g['nodes'][idx]; m=multiply(parent,node_matrix(n))
        if 'mesh' in n:
            instances+=1
            for p in g['meshes'][n['mesh']]['primitives']:
                require(not p.get('targets'),'morphs unsupported')
                a=g['accessors'][p['attributes']['POSITION']];v=g['bufferViews'][a['bufferView']]
                require(a['componentType']==5126 and a['type']=='VEC3' and 'sparse' not in a and v.get('buffer',0)==0,'unsupported position accessor')
                stride=v.get('byteStride',12); start=v.get('byteOffset',0)+a.get('byteOffset',0)
                require(stride>=12 and a['count']>0 and start+(a['count']-1)*stride+12<=v.get('byteOffset',0)+v['byteLength']<=len(bin),'position range invalid')
                for i in range(a['count']):
                    pos=transform(m,struct.unpack_from('<3f',bin,start+i*stride))
                    require(all(math.isfinite(x) for x in pos),'nonfinite vertex')
                    for j,x in enumerate(pos):lo[j]=min(lo[j],x);hi[j]=max(hi[j],x)
                    count+=1
        for child in n.get('children',[]):visit(child,m,ancestors|{idx})
    for n in g['scenes'][g.get('scene',0)]['nodes']:visit(n,I,set())
    require(count>0 and all(y>x for x,y in zip(lo,hi)),'empty or degenerate bounds')
    return {'min':lo,'max':hi,'center':[(a+b)/2 for a,b in zip(lo,hi)],'size':[b-a for a,b in zip(lo,hi)],'decoded_position_count':count,'mesh_instances':instances}
def main(source,out):
    source=Path(source); out=Path(out); out.mkdir(exist_ok=True)
    release=json.loads(Path('catalog/batch-003-prepared-release.json').read_text())
    expected={a['name']:a for a in release['assets']}
    all_models={}
    for tier in ('mobile','balanced','cinematic'):
        name='urban-models-'+tier+'-v1.zip'; raw=(source/name).read_bytes()
        require(sha(raw)==expected[name]['sha256'] and len(raw)==expected[name]['bytes'],'release ZIP mismatch')
        with zipfile.ZipFile(source/name) as z:
            require(z.testzip() is None,'CRC failed')
            manifest=json.loads(z.read('manifest.json'))
            for v in manifest['variants']:
                b=z.read(v['path']);require(sha(b)==v['metrics']['sha256'],'GLB hash mismatch')
                d=bounds(b);d['glb_sha256']=sha(b);d['path']=v['path']
                all_models.setdefault(v['id'],{})[tier]=d
    require(len(all_models)==5 and all(len(v)==3 for v in all_models.values()),'missing tiers')
    models=[]
    for slug,tiers in sorted(all_models.items()):
        ref=tiers['cinematic'];lo=[min(t['min'][i] for t in tiers.values()) for i in range(3)];hi=[max(t['max'][i] for t in tiers.values()) for i in range(3)]
        delta={k:max(abs(t[key][i]-ref[key][i]) for key in ('min','max') for i in range(3)) for k,t in tiers.items()}
        facade=slug=='modular_urban_apartments_facade'
        proxy={'type':'box','center':[(a+b)/2 for a,b in zip(lo,hi)],'size':[b-a for a,b in zip(lo,hi)],'enabled_by_default':False,'purpose':'broadphase/debug envelope only' if facade else 'conservative static obstacle candidate; may overblock gaps'}
        models.append({'id':slug,'tiers':tiers,'maximum_bound_delta_from_cinematic_m':delta,'proxy':proxy,'source_unit':'metre per glTF specification; real-world scale needs reference check','axis':'right-handed, +Y up','placement':'model scene coordinates; transform exactly once with approved game placement','status':'candidate_pending_visual_clearance_and_collision_QA'})
    report={'schema_version':1,'source_release':release['release_url'],'source_run':release['run_id'],'models':models,'notes':'Bounds calculated from actual float position data and node transforms; not accessor min/max or world placement. All proxies disabled by default. Facade bounding box must never serve as a walkable-building collision mesh; use individually approved colliders. No damage ownership, route or game state changes.'}
    (out/'proxy-manifest.json').write_text(json.dumps(report,indent=2)+'\n')
    (out/'ATTRIBUTION.txt').write_text('Derived geometry bounds from Poly Haven CC0 models. Powered by Poly Haven. https://polyhaven.com/license\n')
    with zipfile.ZipFile(out/'urban-model-proxies-v1.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for n in ('proxy-manifest.json','ATTRIBUTION.txt'): z.write(out/n,n)
    with zipfile.ZipFile(out/'urban-model-proxies-v1.zip') as z:require(z.testzip() is None,'output CRC')
    print(json.dumps(report,indent=2))
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
