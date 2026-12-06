"""Prepare the fixed 33-material ambientCG pilot into portable quality tiers.
Python 3.11+; Pillow==12.3.0; numpy==2.3.5 (the original preparation environment).
Run: python scripts/prepare_materials.py SOURCE.zip OUTPUT_DIR
"""
import hashlib, io, json, sys, zipfile
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

SHA = 'd450a75b7d263d20035b1a532eac5fe977c851e3e38bd5dc2dd8e70db6a984b4'
LICENSE = 'https://docs.ambientcg.com/license/'
USES = {'Asphalt':'road asphalt','Road':'roads','Bricks':'rowhouse masonry','Concrete':'sidewalks, curbs, facades','CorrugatedSteel':'industrial cladding','Gravel':'aggregate','Ground':'soil and ground cover','Metal':'metal fixtures','PaintedPlaster':'painted facades','PavingStones':'sidewalk and courtyard paving','Plaster':'facades and interiors','RoofingTiles':'roofing','Tiles':'ceramic surfaces','Wood':'doors and trim'}
TIERS = [('mobile',256,75),('balanced',512,85),('cinematic',1024,92)]
def sha(b): return hashlib.sha256(b).hexdigest()
def require(condition, message):
    if not condition: raise ValueError(message)
def prepare(src,dest):
    out=Path(dest); out.mkdir(exist_ok=True,parents=True); (out/'textures').mkdir(exist_ok=True)
    raw=Path(src).read_bytes(); require(sha(raw)==SHA,'Outer digest mismatch')
    z=zipfile.ZipFile(io.BytesIO(raw)); require(z.testzip() is None,'Outer CRC')
    inv=json.loads(z.read('inventory.json'))
    records={r['id']:r for r in inv['records'] if r.get('state')=='downloaded' and r.get('provider')=='ambientcg'}
    assets=[]; archives={}; seen={}; dups=[]; outputs={}; thumbs=[]
    for n in sorted(x for x in z.namelist() if x.endswith('.zip')):
        b=z.read(n); h=sha(b); ident=Path(n).name.split('_')[0]
        require(len(b)<=100*1024**2,'Archive too large')
        if h in archives: dups.append([n,archives[h]]); continue
        archives[h]=n; a=zipfile.ZipFile(io.BytesIO(b)); require(a.testzip() is None,'Nested CRC')
        rec=records[ident+'_1K-JPG']; require(rec['sha256']==h and rec['bytes']==len(b),'Inventory mismatch: '+ident)
        maps={}; entries=[]
        for i in a.infolist():
            require(not Path(i.filename).is_absolute() and '..' not in Path(i.filename).parts,'Unsafe ZIP path')
            data=a.read(i); s=sha(data); e={'name':i.filename,'bytes':len(data),'sha256':s}; entries.append(e)
            if i.filename.lower().endswith('.jpg'):
                im=Image.open(io.BytesIO(data)); im.load()
                maps[Path(i.filename).stem.rsplit('_',1)[-1]]=im; e['size']=list(im.size)
                if s in seen: dups.append([i.filename,seen[s]])
                seen[s]=i.filename
        asset={'id':ident,'description':next(v for k,v in USES.items() if ident.startswith(k)),'source_url':rec['source'],'download_url':rec['download'],'license':'CC0-1.0','archive':n,'archive_bytes':len(b),'archive_sha256':h,'source_entries':entries,'tiers':{},'state':'prepared_pending_renderer_QA'}
        thumb=maps['Color'].convert('RGB'); thumb.thumbnail((150,100)); thumbs.append((ident,thumb))
        require('Roughness' in maps and 'NormalGL' in maps,'Required PBR map absent: '+ident)
        for tier,limit,q in TIERS:
            f=min(1,limit/max(maps['Color'].size)); size=tuple(max(1,round(v*f)) for v in maps['Color'].size)
            def channel(k,d): return maps[k].convert('L').resize(size,Image.Resampling.LANCZOS) if k in maps else Image.new('L',size,d)
            normal=maps['NormalGL'].convert('RGB').resize(size,Image.Resampling.LANCZOS)
            v=np.asarray(normal,dtype=np.float32)/127.5-1
            v/=np.maximum(np.linalg.norm(v,axis=2,keepdims=True),1e-6)
            normal=Image.fromarray(np.rint((v+1)*127.5).clip(0,255).astype('uint8'))
            imgs={'base_color':(maps['Color'].convert('RGB').resize(size,Image.Resampling.LANCZOS),False,'srgb'),'normal_gl':(normal,True,'linear'),'orm':(Image.merge('RGB',(channel('AmbientOcclusion',255),channel('Roughness',255),channel('Metalness',0))),True,'linear')}
            if 'Opacity' in maps: imgs['opacity']=(channel('Opacity',255),True,'linear')
            if tier=='cinematic' and 'Displacement' in maps: imgs['height']=(channel('Displacement',0),True,'linear')
            meta={}
            for role,(im,lossless,space) in imgs.items():
                buf=io.BytesIO(); im.save(buf,format='WEBP',lossless=lossless,quality=0 if lossless else q,method=0)
                data=buf.getvalue(); digest=sha(data); path='textures/'+digest+'.webp'
                if not (out/path).exists(): (out/path).write_bytes(data)
                require(sha((out/path).read_bytes())==digest,'Output hash mismatch')
                with Image.open(io.BytesIO(data)) as check:
                    check.load(); require(check.size==size,'Output dimension mismatch')
                outputs[path]=len(data); meta[role]={'path':path,'sha256':digest,'bytes':len(data),'size':list(size),'color_space':space,'lossless':lossless}
            asset['tiers'][tier]=meta
        assets.append(asset)
    require(len(assets)==len(records)==33,'Unexpected material count')
    m={'schema_version':1,'artifact_id':15860367891,'run_id':47374656800,'artifact_sha256':SHA,'license':'CC0-1.0','license_url':LICENSE,'attribution':'Materials from ambientCG.com (CC0). Derivatives prepared for Dragon Defense.','orm_channels':{'r':'ambient_occlusion','g':'roughness','b':'metalness'},'normal_convention':'OpenGL +Y','assets':assets,'duplicates':dups,'verification':{'archives_crc_passed':len(assets),'unique_output_files':len(outputs),'output_bytes':sum(outputs.values()),'source_image_count':sum(sum('size' in e for e in a['source_entries']) for a in assets),'renderer_tests':'not run'}}
    (out/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
    (out/'ATTRIBUTION.txt').write_text(m['attribution']+'\n'+LICENSE+'\n')
    sheet=Image.new('RGB',(1020,780),'#eeeeee'); d=ImageDraw.Draw(sheet)
    for i,(name,im) in enumerate(thumbs):
        x=i%6*170; y=i//6*130; sheet.paste(im,(x+(170-im.width)//2,y+4)); d.text((x+7,y+107),name,fill='black')
    sheet.save(out/'contact-sheet.jpg',quality=92)
    return m

def package(out,m):
    out=Path(out); result=[]
    for tier,limit,_ in TIERS:
        subset=json.loads(json.dumps(m)); refs={}
        for asset in subset['assets']:
            asset['tiers']={tier:asset['tiers'][tier]}
            for entry in asset['tiers'][tier].values(): refs[entry['path']]=entry
        subset['verification']['unique_output_files']=len(refs)
        subset['verification']['output_bytes']=sum(e['bytes'] for e in refs.values())
        dest=out/('dragon-defense-materials-'+tier+'-v1-rebuild.zip')
        with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            def add(name,data):
                info=zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED; z.writestr(info,data)
            add('manifest.json',(json.dumps(subset,indent=2)+'\n').encode())
            for name in ('ATTRIBUTION.txt','contact-sheet.jpg'): add(name,(out/name).read_bytes())
            for name,e in sorted(refs.items()):
                data=(out/name).read_bytes(); require(sha(data)==e['sha256'],'Texture hash mismatch'); add(name,data)
        with zipfile.ZipFile(dest) as z:
            require(z.testzip() is None,'Package CRC failure')
            require(set(z.namelist())==set(refs)|{'manifest.json','ATTRIBUTION.txt','contact-sheet.jpg'},'Package membership mismatch')
            for name,e in refs.items():
                data=z.read(name); require(sha(data)==e['sha256'] and len(data)==e['bytes'],'Package hash mismatch')
                with Image.open(io.BytesIO(data)) as im:
                    im.load(); require(list(im.size)==e['size'] and max(im.size)<=limit,'Package image mismatch')
        result.append({'tier':tier,'file':dest.name,'bytes':dest.stat().st_size,'sha256':sha(dest.read_bytes()),'textures':len(refs)})
    (out/'batch-verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
if __name__=='__main__':
    package(sys.argv[2],prepare(sys.argv[1],sys.argv[2]))
