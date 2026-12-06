"""Separate named facade modules from immutable standard GLB tiers.
Outputs independent glTF files with per-module geometry buffers and shared textures.
No experimental LOD auto-selection or game placement.
"""
import copy,io,json,sys,zipfile,struct,math,re
from pathlib import Path
from collections import Counter
from prepare_collision_metadata import parse_glb,bounds,sha,require

SLUG='modular_urban_apartments_facade'
def write_json(p,d):p.write_text(json.dumps(d,separators=(',',':'))+'\n')
def glb(g,b):
    j=json.dumps(g,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
    b+=b'\0'*((-len(b))%4)
    return struct.pack('<4sII',b'glTF',2,28+len(j)+len(b))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(b),b'BIN\0')+b
def module_bounds(g,b):
    # Architectural planes can have zero thickness. Never infer a solid collider.
    lo=[math.inf]*3;hi=[-math.inf]*3;count=0
    for p in g['meshes'][0]['primitives']:
        a=g['accessors'][p['attributes']['POSITION']];v=g['bufferViews'][a['bufferView']]
        require(a['componentType']==5126 and a['type']=='VEC3' and 'sparse' not in a,'unsupported position')
        stride=v.get('byteStride',12);start=v.get('byteOffset',0)+a.get('byteOffset',0)
        require(stride>=12 and a['count']>0 and start+(a['count']-1)*stride+12<=v.get('byteOffset',0)+v['byteLength']<=len(b),'position range')
        for i in range(a['count']):
            xyz=struct.unpack_from('<3f',b,start+i*stride)
            require(all(math.isfinite(x) for x in xyz),'nonfinite coordinate')
            for j,x in enumerate(xyz):lo[j]=min(lo[j],x);hi[j]=max(hi[j],x)
            count+=1
    size=[h-l for l,h in zip(lo,hi)]
    require(count>0 and sum(x>1e-8 for x in size)>=2,'empty or line-like module')
    return {'min':lo,'max':hi,'size':size,'center':[(l+h)/2 for l,h in zip(lo,hi)],'decoded_position_count':count,'planar':any(x<=1e-8 for x in size)}

def main(src,out,tier_selection='mobile,balanced'):
    selected=tier_selection.split(',')
    require(selected and len(set(selected))==len(selected) and all(t in ('mobile','balanced','cinematic') for t in selected),'invalid tier selection')
    src,out=map(Path,(src,out));out.mkdir(exist_ok=True)
    catalog=json.loads(Path('catalog/batch-003-prepared-release.json').read_text())
    audit=json.loads(Path('catalog/batch-003-geometry-audit.json').read_text())
    original=next(m for m in audit['models'] if m['id'].startswith(SLUG))
    expected={n['name'] for n in original['nodes']}
    require(len(expected)==147,'unexpected authoritative node inventory')
    report=[]
    for tier in selected:
        filename=f'urban-models-{tier}-v1.zip';raw=(src/filename).read_bytes()
        rec=next(a for a in catalog['assets'] if a['name']==filename)
        require(sha(raw)==rec['sha256'] and len(raw)==rec['bytes'],'source release mismatch')
        root=out/tier;root.mkdir();(root/'components').mkdir();(root/'textures').mkdir()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            require(z.testzip() is None,'source CRC')
            v=next(x for x in json.loads(z.read('manifest.json'))['variants'] if x['id']==SLUG)
            source=z.read(v['path']);require(sha(source)==v['metrics']['sha256'],'GLB mismatch')
        g,b=parse_glb(source)
        require(not g.get('extensionsRequired') and not g.get('animations') and not g.get('skins'),'unsupported scene')
        roots=g['scenes'][g.get('scene',0)]['nodes']
        require(len(roots)==147 and {g['nodes'][i]['name'] for i in roots}==expected,'tier node names changed')
        require(all('mesh' in g['nodes'][i] and not g['nodes'][i].get('children') and 'matrix' not in g['nodes'][i] and not g['nodes'][i].get('rotation') and not g['nodes'][i].get('scale') for i in roots),'non-flat or transformed collection')
        tier_rows=[];texture_paths={}
        for i in roots:
            node=g['nodes'][i];name=node['name'];require(re.fullmatch(r'[a-zA-Z0-9_-]+',name),'unsafe node name')
            mesh=copy.deepcopy(g['meshes'][node['mesh']])
            d={'asset':{'version':'2.0','generator':'Dragon Defense facade separation v1','extras':{'source_node':name,'license':'CC0-1.0'}},'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'name':name,'mesh':0}],'meshes':[mesh],'accessors':[],'bufferViews':[],'materials':[],'textures':[],'images':[],'samplers':[]}
            if g.get('extensionsUsed'):d['extensionsUsed']=g['extensionsUsed']
            buf=bytearray();maps={k:{} for k in ('accessors','bufferViews','materials','textures','images','samplers')}
            def view(old):
                if old in maps['bufferViews']:return maps['bufferViews'][old]
                x=copy.deepcopy(g['bufferViews'][old]);start=x.get('byteOffset',0);length=x['byteLength']
                require(x.get('buffer',0)==0 and start+length<=len(b) and not x.get('extensions'),'unsupported buffer view')
                buf.extend(b'\0'*((-len(buf))%4));x['byteOffset']=len(buf);x['buffer']=0;buf.extend(b[start:start+length])
                j=len(d['bufferViews']);maps['bufferViews'][old]=j;d['bufferViews'].append(x);return j
            def accessor(old):
                if old in maps['accessors']:return maps['accessors'][old]
                x=copy.deepcopy(g['accessors'][old]);require('sparse' not in x and 'bufferView'in x,'unsupported accessor')
                x['bufferView']=view(x['bufferView']);j=len(d['accessors']);maps['accessors'][old]=j;d['accessors'].append(x);return j
            def image(old):
                if old in maps['images']:return maps['images'][old]
                x=copy.deepcopy(g['images'][old]);require('bufferView'in x and 'uri'not in x,'external source image')
                v=g['bufferViews'][x.pop('bufferView')];start=v.get('byteOffset',0);data=b[start:start+v['byteLength']]
                require(len(data)==v['byteLength'],'image bounds')
                ext={'image/jpeg':'jpg','image/png':'png'}[x['mimeType']];h=sha(data);p=root/'textures'/(h+'.'+ext)
                if not p.exists():p.write_bytes(data)
                require(sha(p.read_bytes())==h,'texture checksum')
                x['uri']='../textures/'+p.name;texture_paths[p.name]={'sha256':h,'bytes':len(data)}
                j=len(d['images']);maps['images'][old]=j;d['images'].append(x);return j
            def sampler(old):
                if old not in maps['samplers']:
                    maps['samplers'][old]=len(d['samplers']);d['samplers'].append(copy.deepcopy(g['samplers'][old]))
                return maps['samplers'][old]
            def texture(old):
                if old in maps['textures']:return maps['textures'][old]
                x=copy.deepcopy(g['textures'][old]);require('source'in x and not x.get('extensions'),'unsupported texture extension')
                x['source']=image(x['source'])
                if 'sampler'in x:x['sampler']=sampler(x['sampler'])
                j=len(d['textures']);maps['textures'][old]=j;d['textures'].append(x);return j
            def material(old):
                if old in maps['materials']:return maps['materials'][old]
                x=copy.deepcopy(g['materials'][old])
                def walk(o):
                    if isinstance(o,dict):
                        for k,v in o.items():
                            if k.lower().endswith('texture') and isinstance(v,dict) and 'index'in v:
                                v['index']=texture(v['index'])
                            else:walk(v)
                    elif isinstance(o,list):
                        for v in o:walk(v)
                walk(x);j=len(d['materials']);maps['materials'][old]=j;d['materials'].append(x);return j
            triangles=0
            for p in mesh['primitives']:
                require(p.get('mode',4)==4 and not p.get('targets') and not p.get('extensions'),'unsupported primitive')
                p['attributes']={k:accessor(a) for k,a in p['attributes'].items()}
                if 'indices'in p:p['indices']=accessor(p['indices'])
                if 'material'in p:p['material']=material(p['material'])
                count=d['accessors'][p.get('indices',p['attributes']['POSITION'])]['count'];require(count%3==0,'triangle count')
                triangles+=count//3
            # Keep geometry binary separate, retain source-local mesh coordinates.
            d['buffers']=[{'byteLength':len(buf),'uri':name+'.bin'}]
            for k in ('materials','textures','images','samplers'):
                if not d[k]:del d[k]
            # Internal GLB representation for decoded local bounds; images aren't used by bounds().
            bb=module_bounds(d,bytes(buf))
            p=root/'components'/(name+'.gltf');q=p.with_suffix('.bin');write_json(p,d);q.write_bytes(buf)
            for im in d.get('images',[]):require((p.parent/im['uri']).is_file(),'missing shared texture')
            tier_rows.append({'id':name,'category':name.split('_')[0],'gltf':str(p.relative_to(out)),'gltf_sha256':sha(p.read_bytes()),'geometry':str(q.relative_to(out)),'geometry_sha256':sha(q.read_bytes()),'triangles':triangles,'primitive_count':len(mesh['primitives']),'local_bounds_m':bb,'source_display_translation_m':node.get('translation',[0,0,0]),'placement':'local origin preserved; source display translation is provenance only, do not apply to game placement','collider_enabled':False})
        require(sum(r['triangles'] for r in tier_rows)==v['metrics']['triangles'],'triangle conservation failure')
        require(len(tier_rows)==147,'incomplete separation')
        report.append({'tier':tier,'source_glb_sha256':sha(source),'components':tier_rows,'triangle_count':sum(r['triangles'] for r in tier_rows),'unique_textures':texture_paths,'category_counts':dict(Counter(r['category'] for r in tier_rows))})
    manifest={'schema_version':1,'version':'facade-components-v1','license':'CC0-1.0','license_url':'https://polyhaven.com/license','attribution':'Models from Poly Haven. Powered by Poly Haven.','source':'https://polyhaven.com/a/modular_urban_apartments_facade','source_release':catalog['release_url'],'source_identity_count':1,'component_count':147,'variant_count':147*len(report),'tiers':report,'notes':'Separate modules retain source mesh coordinates and material references. Source gallery translations are not placement instructions. Shared textures per tier; keep directory structure. Offline geometry/texture hash and triangle conservation checks only; no visual or runtime approval. No architectural ownership or game placement changed.'}
    write_json(out/'manifest.json',manifest)
    (out/'ATTRIBUTION.txt').write_text(manifest['attribution']+'\n'+manifest['license_url']+'\n'+manifest['source']+'\n')
    for tier in report:
        t=tier['tier'];p=out/f'facade-components-{t}-v1.zip'
        with zipfile.ZipFile(p,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for f in sorted((out/t).rglob('*')):
                if f.is_file():z.write(f,str(f.relative_to(out)))
            z.writestr('manifest.json',json.dumps({**manifest,'tiers':[tier],'variant_count':147},separators=(',',':')))
            z.write(out/'ATTRIBUTION.txt','ATTRIBUTION.txt')
        with zipfile.ZipFile(p) as z:
            require(z.testzip() is None,'output CRC')
            for r in tier['components']:
                require(sha(z.read(r['gltf']))==r['gltf_sha256'] and sha(z.read(r['geometry']))==r['geometry_sha256'],'output file hash')
            for n,v in tier['unique_textures'].items():require(sha(z.read(t+'/textures/'+n))==v['sha256'],'output texture hash')
        require(p.stat().st_size<=100*1024**2,'package size ceiling')
        print(json.dumps({'tier':t,'components':len(tier['components']),'triangles':tier['triangle_count'],'unique_textures':len(tier['unique_textures']),'categories':tier['category_counts'],'package_bytes':p.stat().st_size,'package_sha256':sha(p.read_bytes())}))
if __name__=='__main__':main(*sys.argv[1:])
