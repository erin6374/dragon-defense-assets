"""Compare exact published experimental GLBs with their prior tiers and cinematic reference.
Orthographic geometry silhouettes, not textured renders or runtime approval."""
import io,json,sys,zipfile,math
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from prepare_collision_metadata import parse_glb,node_matrix,multiply,I,bounds,sha,require

def geom(raw):
    g,b=parse_glb(raw)
    require(not g.get('extensionsRequired') and not g.get('skins') and not g.get('animations'),'unsupported dynamic/compressed scene')
    def accessor(i,kind):
        a=g['accessors'][i];v=g['bufferViews'][a['bufferView']]
        d={5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[a['componentType']]
        n=3 if kind=='VEC3' else 1
        require(a['type']==kind and 'sparse' not in a and v.get('buffer',0)==0,'unsupported accessor')
        dt=np.dtype(d); stride=v.get('byteStride',n*dt.itemsize); start=v.get('byteOffset',0)+a.get('byteOffset',0)
        require(a['count']>0 and start+(a['count']-1)*stride+n*dt.itemsize<=v.get('byteOffset',0)+v['byteLength']<=len(b),'accessor bounds')
        return np.ndarray((a['count'],n),dtype=dt,buffer=b,offset=start,strides=(stride,dt.itemsize)).copy()
    pieces=[]
    def visit(i,parent,stack):
        require(i not in stack,'cycle')
        node=g['nodes'][i];m=multiply(parent,node_matrix(node))
        if 'mesh' in node:
            matrix=np.asarray(m).reshape((4,4),order='F')
            for p in g['meshes'][node['mesh']]['primitives']:
                require(p.get('mode',4)==4 and not p.get('targets'),'unsupported primitive')
                pts=accessor(p['attributes']['POSITION'],'VEC3').astype(float)
                pts=pts@matrix[:3,:3].T+matrix[:3,3]
                ix=accessor(p['indices'],'SCALAR').ravel() if 'indices' in p else np.arange(len(pts))
                require(len(ix)%3==0 and np.max(ix)<len(pts) and np.isfinite(pts).all(),'invalid triangle')
                pieces.append(pts[ix].reshape((-1,3,3)))
        for c in node.get('children',[]):visit(c,m,stack|{i})
    for i in g['scenes'][g.get('scene',0)]['nodes']:visit(i,I,set())
    return np.concatenate(pieces)

VIEWS={'front':([1,0,0],[0,1,0]),'side':([0,0,1],[0,1,0]),'top':([1,0,0],[0,0,1]),'oblique':([.70710678,0,-.70710678],[.40824829,.81649658,.40824829])}
S=384
def projection(geometry,u,v):
    return np.stack((geometry@np.asarray(u),geometry@np.asarray(v)),axis=-1)
def mask(p,lo,hi):
    scale=(S-16)/max(hi-lo); center=(lo+hi)/2
    a=np.rint((p-center)*scale+S/2).astype(int);a[:,:,1]=S-1-a[:,:,1]
    im=Image.new('L',(S,S));d=ImageDraw.Draw(im)
    for tri in a.tolist():d.polygon([tuple(t) for t in tri],fill=255)
    return im
def compare(a,b):
    x=np.asarray(a)>0;y=np.asarray(b)>0
    union=np.logical_or(x,y).sum();inter=np.logical_and(x,y).sum()
    require(union>0,'empty projected silhouette')
    return float(inter/union)
def main(src,exp,out):
    src,exp,out=map(Path,(src,exp,out));out.mkdir(exist_ok=True)
    catalog=json.loads(Path('catalog/batch-003-prepared-release.json').read_text())
    expected={a['name']:a for a in catalog['assets']}
    source={}
    for tier in ('mobile','balanced','cinematic'):
        name=f'urban-models-{tier}-v1.zip';p=src/name;b=p.read_bytes()
        require(sha(b)==expected[name]['sha256'] and len(b)==expected[name]['bytes'],'source release mismatch')
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            require(z.testzip() is None,'source CRC')
            for v in json.loads(z.read('manifest.json'))['variants']:
                if v['id'] in ('fire_hydrant','modular_urban_apartments_facade'):
                    raw=z.read(v['path']);require(sha(raw)==v['metrics']['sha256'],'source GLB checksum')
                    source[(tier,v['id'])]=raw
    known={'mobile-fire_hydrant.glb':'0f0f1dbe3c306a282255585f91c4378010e2dd5bbbdfc6f78d92cf641886b3f2','mobile-modular_urban_apartments_facade.glb':'70032eff6a2a3e2529d7a8fe9b00c6cc3b3e322872dd6b21312682219ad3f9b5','balanced-fire_hydrant.glb':'3f45024d5137a33b511b8c7b12715100c1ca84bfc1f4f2bd5009514715ca8bd6','balanced-modular_urban_apartments_facade.glb':'a6ca6ea5deeecdf211daea22a2cf76c3fbcc9d03bd8cdb1675aa788b7c1faa27'}
    results=[]
    for r in json.loads((exp/'manifest.json').read_text())['variants']:
        name=r['file'];tier,slug=name.removesuffix('.glb').split('-',1)
        raw=(exp/name).read_bytes(); prior=source[tier,slug];ref=source['cinematic',slug]
        require(sha(raw)==known[name]==r['after']['sha256'] and len(raw)==r['after']['bytes'] and sha(prior)==r['source_sha256'],'experimental provenance mismatch')
        geos=[geom(x) for x in (ref,prior,raw)]
        bb=[bounds(x) for x in (ref,prior,raw)]
        delta=lambda a,b:max(abs(a[k][i]-b[k][i]) for k in ('min','max') for i in range(3))
        # Bound threshold chosen for review, not approved engineering tolerance.
        limit=max(.005,.005*max(bb[0]['size']))
        sheet=Image.new('RGB',(3*S,4*(S+24)+48),'#f3f3f3');d=ImageDraw.Draw(sheet)
        d.text((8,8),f'{tier} {slug} | silhouette comparison only',fill='black')
        for j,n in enumerate(('Cinematic reference','Prior tier','Experimental')):d.text((j*S+8,27),n,fill='black')
        views={}
        for i,(view,(u,v)) in enumerate(VIEWS.items()):
            ps=[projection(g,u,v) for g in geos]
            lo=np.min([p.min(axis=(0,1)) for p in ps],axis=0);hi=np.max([p.max(axis=(0,1)) for p in ps],axis=0)
            ms=[mask(p,lo,hi) for p in ps]; vals={'prior_vs_reference':compare(ms[1],ms[0]),'experimental_vs_reference':compare(ms[2],ms[0]),'experimental_vs_prior':compare(ms[2],ms[1])};views[view]=vals
            y=48+i*(S+24)
            for j,m in enumerate(ms):
                sheet.paste(Image.merge('RGB',(m,m,m)),(j*S,y))
            d.text((8,y+S+3),f'{view} | experimental vs reference IoU {vals["experimental_vs_reference"]:.4f} | vs prior {vals["experimental_vs_prior"]:.4f}',fill='black')
        preview=name.replace('.glb','.png');sheet.save(out/preview)
        score=min(v['experimental_vs_reference'] for v in views.values())
        result={'file':name,'sha256':sha(raw),'bytes':len(raw),'source_sha256':sha(prior),'reference_sha256':sha(ref),'triangles':r['after']['triangles'],'target':r['target'],'target_met':r['target_met'],'bounds':{'reference':bb[0],'prior':bb[1],'experimental':bb[2]},'max_bound_delta_reference_m':delta(bb[0],bb[2]),'max_bound_delta_prior_m':delta(bb[1],bb[2]),'review_threshold_m':limit,'views':views,'minimum_reference_silhouette_iou':score,'screening_pass':score>=.95 and delta(bb[0],bb[2])<=limit,'preview':preview,'preview_sha256':sha((out/preview).read_bytes()),'state':'geometry_screened_pending_textured_visual_and_runtime_QA'}
        results.append(result)
    require(len(results)==4 and len({r['file'] for r in results})==4,'missing variants')
    report={'schema_version':1,'license':'CC0-1.0','source':'https://github.com/erin6374/dragon-defense-assets/releases/tag/urban-lod-experiments-v1','source_run':47666558303,'attribution':'Models from Poly Haven. Powered by Poly Haven. https://polyhaven.com/license','criteria':'Provisional 95% minimum silhouette IoU and maximum bound delta <= max(5 mm, 0.5% longest cinematic dimension). Four views at 384 px. Not textured visual, UV, normal, material, collision, performance or real-world placement QA. Facade collection aggregate silhouettes may conceal component-specific errors.','results':results}
    (out/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    (out/'ATTRIBUTION.txt').write_text(report['attribution']+'\n')
    with zipfile.ZipFile(out/'urban-lod-validation-v1.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.iterdir()):
            if p.suffix in ('.png','.json','.txt'):z.write(p,p.name)
    with zipfile.ZipFile(out/'urban-lod-validation-v1.zip') as z:require(z.testzip() is None,'output CRC')
    print(json.dumps([{k:v for k,v in r.items() if k not in ('bounds','views')} for r in results],indent=2))
if __name__=='__main__':main(*sys.argv[1:])
