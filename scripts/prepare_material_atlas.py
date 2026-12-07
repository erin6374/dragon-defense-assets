"""Build lossless atlas candidates from existing verified material tiers.
Only non-repeating, explicitly remapped UVs; no automatic material replacement.
"""
import io,json,sys,zipfile,hashlib
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
def sha(b):return hashlib.sha256(b).hexdigest()
def require(x,msg):
    if not x:raise ValueError(msg)
EXPECTED={'mobile':(6488043,'7e2fe16ffd0c8ac5d5f06a09f9224cf125276403dc241779764af18599341f2c',256),'balanced':(27345092,'4c72a2dce6aacd0f4a3eec274dc8534263db09a030bf148215e786ddd338277f',512)}
ROLES={'base_color':('RGB',(0,0,0),'srgb'),'normal_gl':('RGB',(128,128,255),'linear'),'orm':('RGB',(255,255,0),'linear'),'opacity':('L',255,'linear')}
PAD=16
SIZE=2048
def main(src,out):
    src,out=Path(src),Path(out);out.mkdir(exist_ok=True)
    reports=[]
    for tier,(length,digest,limit) in EXPECTED.items():
        name=f'dragon-defense-materials-{tier}-v1-rebuild.zip'
        b=(src/name).read_bytes();require(len(b)==length and sha(b)==digest,'source mismatch')
        root=out/tier;root.mkdir()
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            require(z.testzip() is None,'CRC')
            m=json.loads(z.read('manifest.json'));require(m['license']=='CC0-1.0' and len(m['assets'])==33,'source inventory')
            cell=limit+2*PAD;grid=SIZE//cell;capacity=grid**2
            pages=[];tiles=[]
            for start in range(0,33,capacity):
                idx=len(pages);items=sorted(m['assets'],key=lambda a:a['id'])[start:start+capacity]
                canvases={r:Image.new(mode,(SIZE,SIZE),fill) for r,(mode,fill,space) in ROLES.items()}
                check=[]
                for i,a in enumerate(items):
                    maps=a['tiers'][tier];w,h=maps['base_color']['size'];require(0<w<=limit and 0<h<=limit,'tile dimensions')
                    x=i%grid*cell+PAD;y=i//grid*cell+PAD;inputs={}
                    for role,(mode,fill,space) in ROLES.items():
                        if role in maps:
                            rec=maps[role];raw=z.read(rec['path']);require(sha(raw)==rec['sha256'] and len(raw)==rec['bytes'] and rec['color_space']==space,'map mismatch')
                            with Image.open(io.BytesIO(raw)) as im:
                                im.load();im=im.convert(mode);require(im.size==(w,h),'map size')
                                arr=np.asarray(im).copy()
                            inputs[role]=rec['sha256']
                        else:
                            require(role=='opacity','missing required map')
                            arr=np.asarray(Image.new(mode,(w,h),fill)).copy();inputs[role]='opaque_default'
                        padding=((PAD,PAD),(PAD,PAD))+(((0,0),) if arr.ndim==3 else ())
                        padded=np.pad(arr,padding,mode='edge')
                        canvases[role].paste(Image.fromarray(padded),(x-PAD,y-PAD));check.append((role,x,y,w,h,sha(arr.tobytes()),sha(padded.tobytes())))
                    tiles.append({'id':a['id'],'page':idx,'pixel_rect_top_left':[x,y,w,h],'uv_top_left_offset':[x/SIZE,y/SIZE],'uv_scale':[w/SIZE,h/SIZE],'uv_rule':'atlas_uv = offset + source_uv * scale; source_uv must be in [0,1] with no repeat, glTF top-left convention','source_map_sha256':inputs})
                files={}
                for role,im in canvases.items():
                    f=root/f'page-{idx:02d}-{role}.png';im.save(f,compress_level=6)
                    with Image.open(f) as decoded:
                        decoded.load();require(decoded.size==(SIZE,SIZE) and decoded.mode==im.mode,'atlas dimensions/mode')
                        for rr,x,y,w,h,dg,pdg in check:
                            if rr!=role:continue
                            require(sha(decoded.crop((x,y,x+w,y+h)).tobytes())==dg,'pixel mismatch')
                            require(sha(decoded.crop((x-PAD,y-PAD,x+w+PAD,y+h+PAD)).tobytes())==pdg,'padding mismatch')
                    files[role]={'path':f.name,'bytes':f.stat().st_size,'sha256':sha(f.read_bytes()),'color_space':ROLES[role][2]}
                pages.append({'page':idx,'maps':files,'tiles':len(items)})
            require(len(tiles)==33 and len({t['id'] for t in tiles})==33,'incomplete tile inventory')
        report={'tier':tier,'source_zip':name,'source_sha256':digest,'license':'CC0-1.0','license_url':'https://docs.ambientcg.com/license/','attribution':'Materials from ambientCG.com (CC0).','atlas_size':[SIZE,SIZE],'edge_padding_px':PAD,'pages':pages,'tiles':tiles,'normal_convention':'OpenGL +Y','orm_channels':{'r':'AO','g':'roughness','b':'metalness'},'state':'offline_pixel_verified_candidate','constraints':'No automatic repeating UVs. Use standalone textures for tiling. Mip bleed not validated; no mipmaps by default until explicit renderer test or per-tile mip chain. Texture color space configured by loader; atlas is not a material assignment. Not runtime approved.'}
        (root/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
        (root/'ATTRIBUTION.txt').write_text(report['attribution']+'\n'+report['license_url']+'\n')
        dest=out/f'material-atlas-{tier}-v1.zip'
        with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(root.iterdir()):z.write(f,f.name)
        with zipfile.ZipFile(dest) as z:
            require(z.testzip() is None,'package CRC')
            for page in pages:
                for v in page['maps'].values():require(sha(z.read(v['path']))==v['sha256'],'package hash')
        require(dest.stat().st_size<=100*1024**2,'package size ceiling')
        reports.append({'tier':tier,'tiles':len(tiles),'pages':len(pages),'maps':len(pages)*len(ROLES),'bytes':dest.stat().st_size,'sha256':sha(dest.read_bytes()),'file':dest.name})
    (out/'atlas-release.json').write_text(json.dumps({'version':'1','source_release':'https://github.com/erin6374/dragon-defense-assets/releases/tag/materials-v1-rebuild','license':'CC0-1.0','packages':reports,'runtime_approved':False},indent=2)+'\n')
    print(json.dumps(reports,indent=2))
if __name__=='__main__':main(*sys.argv[1:])
