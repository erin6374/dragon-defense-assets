"""Bounded CC0 asset intake; Python standard library only."""
import argparse, csv, hashlib, html, io, json, re, time, urllib.parse as u, urllib.request as r, zipfile
from pathlib import Path
from html.parser import HTMLParser
from datetime import datetime, timezone
PACKS=['car-kit','city-kit-roads','city-kit-commercial','city-kit-industrial','furniture-kit','prototype-kit','building-kit','factory-kit','modular-buildings','city-kit-suburban','particle-pack','smoke-particles','light-masks','impact-sounds','interface-sounds','foley-sounds','ui-pack','skyboxes']
QUERIES=['brick','asphalt','concrete','paving','roof','metal','wood','gravel','rubble','stone','plaster','tiles']
KENNEY_PINNED={'car-kit':'https://kenney.nl/media/pages/assets/car-kit/1a312ec241-1775131960/kenney_car-kit.zip'}
MAX_FILE=100*1024**2
MAX_TOTAL=350*1024**2
MAX_UNPACKED=1024**3
MAX_ENTRIES=20000

class TransferBudget:
    def __init__(self, max_file=MAX_FILE, max_total=MAX_TOTAL):
        self.max_file=max_file
        self.max_total=max_total
        self.spent=0
    def copy(self, src, dst):
        declared=src.headers.get('Content-Length')
        declared=int(declared) if declared is not None else None
        if declared is not None and (declared<0 or declared>min(self.max_file,self.max_total-self.spent)):
            raise ValueError('declared download exceeds remaining budget')
        n=0
        while True:
            if declared is not None and n==declared: break
            remaining=min(self.max_file-n,self.max_total-self.spent)
            if declared is not None:remaining=min(remaining,declared-n)
            if remaining<=0:raise ValueError('download budget exhausted before confirmed EOF')
            chunk=src.read(min(1024*1024,remaining))
            if not chunk:break
            n+=len(chunk); self.spent+=len(chunk)
            dst.write(chunk)
        if declared is not None and n!=declared:raise ValueError('incomplete download')
        return n

def inspect_zip(path):
    with zipfile.ZipFile(path) as z:
        entries=z.infolist()
        if len(entries)>MAX_ENTRIES or sum(i.file_size for i in entries)>MAX_UNPACKED:
            raise ValueError('ZIP expansion limit exceeded')
        bad=z.testzip()
        if bad is not None:raise ValueError('ZIP CRC failure: '+bad)
        return {'archive_entries':len(entries),'asset_file_entries':sum(Path(i.filename).suffix.lower() in {'.glb','.gltf','.fbx','.obj','.blend','.png','.jpg','.jpeg','.wav','.ogg','.mp3','.hdr','.exr'} for i in entries),'license_entries':[i.filename for i in entries if 'license' in i.filename.lower()][:20],'zip_crc':'passed','uncompressed_bytes':sum(i.file_size for i in entries)}
def request(url):
    time.sleep(1)
    return r.urlopen(r.Request(url,headers={'User-Agent':'DragonDefenseAssetIntake/0.7'}),timeout=30)
def read(url):
    with request(url) as f: return f.read(8*1024**2).decode('utf-8-sig')
class DownloadLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values=[]
    def handle_starttag(self,tag,attrs):
        for key,value in attrs:
            if key in ('href','data-url','data-download') and value:
                self.values.append(value)
def kenney_links(page,body):
    parser=DownloadLinks()
    parser.feed(body)
    slug=u.urlparse(page).path.rstrip('/').rsplit('/',1)[-1]
    prefix='/media/pages/assets/'+slug+'/'
    links=[]
    for raw in parser.values:
        url=u.urljoin(page,html.unescape(raw))
        p=u.urlparse(url)
        if (p.scheme=='https' and p.netloc in ('kenney.nl','www.kenney.nl')
                and p.path.startswith(prefix) and p.path.lower().endswith('.zip')):
            links.append(url)
    return list(dict.fromkeys(links))
def kenney_candidates(page,body):
    slug=u.urlparse(page).path.rstrip('/').rsplit('/',1)[-1]
    return list(dict.fromkeys(kenney_links(page,body)+([KENNEY_PINNED[slug]] if slug in KENNEY_PINNED else [])))
def ambient_links(body):
    out={}
    for row in csv.reader(io.StringIO(body)):
        for field in row:
            s=field.strip(); p=u.urlparse(s)
            if p.scheme!='https' or not (p.hostname=='ambientcg.com' or (p.hostname or '').endswith('.ambientcg.com')): continue
            name=u.parse_qs(p.query).get('file',[p.path.rsplit('/',1)[-1]])[0]
            if re.fullmatch(r'[A-Za-z0-9]+_1K-JPG\.zip',name): out.setdefault(name,s)
    return out
def main():
    a=argparse.ArgumentParser(); a.add_argument('--output',default='asset-cache'); a.add_argument('--per-material',type=int,default=3,choices=range(1,6)); a.add_argument('--scope',choices=('packs','materials','all'),default='packs'); a.add_argument('--max-total-mib',type=int,default=350); a.add_argument('--plan',action='store_true'); args=a.parse_args()
    if not 1<=args.max_total_mib<=350:a.error('--max-total-mib must be 1 through 350')
    if args.plan:
        print(json.dumps({'scope':args.scope,'kenney_packs':PACKS if args.scope!='materials' else [],'ambientcg_queries':QUERIES if args.scope!='packs' else [],'max_materials':0 if args.scope=='packs' else len(QUERIES)*args.per_material,'max_total_MiB':args.max_total_mib},indent=2)); return 0
    root=Path(args.output); root.mkdir(parents=True,exist_ok=True); report=[]; budget=TransferBudget(max_total=args.max_total_mib*1024**2)
    catalog_dir=Path(__file__).resolve().parents[1]/'catalog'
    seen=set()
    for catalog in sorted(catalog_dir.glob('*-identities.json')):
        for record in json.loads(catalog.read_text(encoding='utf-8'))['records']:
            if record['state']=='downloaded':
                seen.add((record['provider'],record['id']))
    print('Previously acquired identities excluded:',len(seen),flush=True)
    def acquire(provider,key,url,source,license_url):
        if (provider,key) in seen:return True
        dest=root/provider/(key+'.zip'); dest.parent.mkdir(exist_ok=True); tmp=dest.with_suffix('.part'); record={'provider':provider,'id':key,'source':source,'download':url,'claimed_license':'CC0-1.0','license_url':license_url,'file':str(dest.relative_to(root)),'state':'error','review':'pending'}
        try:
            if not dest.exists():
                with request(url) as f, tmp.open('wb') as o:
                    budget.copy(f,o)
                record.update(inspect_zip(tmp))
                tmp.replace(dest)
            else:
                record.update(inspect_zip(dest))
            h=hashlib.sha256()
            with dest.open('rb') as f:
                for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
            record.update(state='downloaded',sha256=h.hexdigest(),bytes=dest.stat().st_size)
            seen.add((provider,key))
        except Exception as e: record['error']=str(e); tmp.unlink(missing_ok=True)
        report.append(record); print(provider,key,record['state'],flush=True)
        return record['state']=='downloaded'
    def fail(provider,key,exc):report.append({'provider':provider,'id':key,'state':'discovery_error','error':str(exc)})
    for slug in (PACKS if args.scope!='materials' else []):
        if budget.spent>=budget.max_total:break
        if ('kenney',slug) in seen:continue
        page='https://kenney.nl/assets/'+slug
        try:
            try:
                body=read(page)
            except Exception as e:
                if slug not in KENNEY_PINNED:raise
                print('Page retrieval failed; using documented public URL:',slug,str(e),flush=True)
                body=''
            links=kenney_candidates(page,body)
            if not links:raise ValueError('no direct free ZIP link found; manual review')
            for url in links[:2]:
                if budget.spent>=budget.max_total:break
                if acquire('kenney',slug,url,page,'https://kenney.nl/support'):break
        except Exception as e:fail('kenney',slug,e)
    for term in (QUERIES if args.scope!='packs' else []):
        if budget.spent>=budget.max_total:break
        try:
            api='https://ambientcg.com/api/v2/downloads_csv?'+u.urlencode({'q':term,'type':'Material','sort':'Popular'})
            links=ambient_links(read(api)); count=0
            for name,url in links.items():
                key=name.removesuffix('.zip')
                if ('ambientcg',key) in seen:continue
                acquire('ambientcg',key,url,'https://ambientcg.com/a/'+name.split('_')[0],'https://docs.ambientcg.com/license/'); count+=1
                if count>=args.per_material or budget.spent>=budget.max_total:break
            if not links:raise ValueError('no matching 1K JPG ZIP links found')
        except Exception as e:fail('ambientcg',term,e)
    result={'version':'0.7','timestamp_utc':datetime.now(timezone.utc).isoformat(),'scope':args.scope,'transfer_bytes':budget.spent,'downloaded':sum(x['state']=='downloaded' for x in report),'records':report,'status':'candidate intake only; not game-ready'}
    (root/'inventory.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Inventory:',root/'inventory.json',flush=True)
    return 0 if result['downloaded'] else 1
if __name__=='__main__':raise SystemExit(main())
