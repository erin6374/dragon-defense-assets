"""Generate experimental LOD candidates only for the four budget misses."""
import json, sys, zipfile, tempfile
from pathlib import Path
from prepare_urban_models import audit_glb, check, digest, run
def main():
    src,out=map(Path,sys.argv[1:]);out.mkdir(exist_ok=True)
    catalog=json.loads(Path('catalog/batch-003-prepared-release.json').read_text())
    results=[]
    for tier,targets in [('mobile',{'fire_hydrant':1000,'modular_urban_apartments_facade':15000}),('balanced',{'fire_hydrant':5000,'modular_urban_apartments_facade':50000})]:
        name=f'urban-models-{tier}-v1.zip'
        rec=next(a for a in catalog['assets'] if a['name']==name)
        raw=(src/name).read_bytes()
        check(len(raw)==rec['bytes'] and digest(raw)==rec['sha256'],'source mismatch')
        with zipfile.ZipFile(src/name) as z, tempfile.TemporaryDirectory() as tmp:
            check(z.testzip() is None,'CRC')
            for slug,target in targets.items():
                path=f'{tier}/{slug}.glb'; original=Path(tmp)/'original.glb';original.write_bytes(z.read(path))
                before=audit_glb(original)
                candidates=[]
                for error in (0.02,0.05,0.1):
                    dest=Path(tmp)/f'{error}.glb'
                    run('simplify',original,dest,'--ratio',str(target/before['triangles']),'--error',str(error))
                    after=audit_glb(dest)
                    check(after['triangles']<=before['triangles'] and after['materials']==before['materials'],'geometry/material regression')
                    check(sorted(i['sha256'] for i in after['images'])==sorted(i['sha256'] for i in before['images']),'texture change')
                    candidates.append((error,after,dest))
                    if after['triangles']<=target:break
                error,after,dest=min(candidates,key=lambda c:(c[1]['triangles']>target,c[0] if c[1]['triangles']<=target else c[1]['triangles']))
                output=out/f'{tier}-{slug}.glb';output.write_bytes(dest.read_bytes())
                results.append({'file':output.name,'source_sha256':before['sha256'],'target':target,'before':before['triangles'],'after':after,'error_parameter':error,'target_met':after['triangles']<=target,'state':'experimental_not_approved'})
    (out/'manifest.json').write_text(json.dumps({'license':'CC0-1.0','source':catalog['release_url'],'attribution':'Powered by Poly Haven. https://polyhaven.com/license','variants':results,'limitations':'No visual or world bounds validation; do not replace approved assets automatically.'},indent=2))
    print((out/'manifest.json').read_text())
if __name__=='__main__':main()
