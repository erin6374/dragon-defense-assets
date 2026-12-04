"""Bounded CC0 asset intake; Python standard library only."""
import argparse, csv, hashlib, html, io, json, re, time, urllib.parse as u, urllib.request as r, zipfile
from pathlib import Path
from html.parser import HTMLParser
from datetime import datetime, timezone
PACKS=['car-kit','city-kit-commercial','city-kit-industrial','city-kit-roads','city-kit-suburban','furniture-kit','particle-pack','smoke-particles','light-masks','impact-sounds','interface-sounds','foley-sounds','ui-pack','skyboxes']
QUERIES=['brick','asphalt','concrete','paving','roof','metal','wood','gravel','rubble','stone','plaster','tiles']
KENNEY_PINNED={'car-kit':'https://kenney.nl/media/pages/assets/car-kit/1a312ec241-1775131960/kenney_car-kit.zip'}
MAX_FILE=100*1024**2
MAX_TOTAL=350*1024**2
def request(url):
    time.sleep(1)
    return r.urlopen(r.Request(url,headers={'User-Agent':'DragonDefenseAssetIntake/0.5'}),timeout=30)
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
    a=argparse.ArgumentParser(); a.add_argument('--output',default='asset-cache'); a.add_argument('--per-material',type=int,default=3,choices=range(1,6)); a.add_argument('--plan',action='store_true'); args=a.parse_args()
    if args.plan:
        print(json.dumps({'kenney_packs':PACKS,'ambientcg_queries':QUERIES,'max_materials':len(QUERIES)*args.per_material,'max_total_MiB':350},indent=2)); return 0
    root=Path(args.output); root.mkdir(parents=True,exist_ok=True); report=[]; spent=0
    catalog_dir=Path(__file__).resolve().parents[1]/'catalog'
    seen=set()
    for catalog in sorted(catalog_dir.glob('*-identities.json')):
        for record in json.loads(catalog.read_text(encoding='utf-8'))['records']:
            if record['state']=='downloaded':
                seen.add((record['provider'],record['id']))
    print('Previously acquired identities excluded:',len(seen),flush=True)
    def acquire(provider,key,url,source,license_url):
        nonlocal spent
        if (provider,key) in seen:return
        seen.add((provider,key)); dest=root/provider/(key+'.zip'); dest.parent.mkdir(exist_ok=True); tmp=dest.with_suffix('.part'); record={'provider':provider,'id':key,'source':source,'download':url,'claimed_license':'CC0-1.0','license_url':license_url,'file':str(dest.relative_to(root)),'state':'error','review':'pending'}
        try:
            if not dest.exists():
                n=0
                with request(url) as f, tmp.open('wb') as o:
                    declared=f.headers.get('Content-Length')
                    if declared is not None and int(declared)>min(MAX_FILE,MAX_TOTAL-spent):
                        raise ValueError('declared download exceeds remaining budget')
                    while True:
                        remaining=min(MAX_FILE-n,MAX_TOTAL-spent)
                        if remaining<=0:
                            if declared is not None and n==int(declared): break
                            raise ValueError('download budget exhausted before confirmed EOF')
                        chunk=f.read(min(1024*1024,remaining))
                        if not chunk: break
                        n+=len(chunk); spent+=len(chunk)
                        o.write(chunk)
                    if declared is not None and n!=int(declared):
                        raise ValueError('incomplete download')
                if not zipfile.is_zipfile(tmp):raise ValueError('not a ZIP archive')
                tmp.replace(dest)
            with zipfile.ZipFile(dest) as z:
                record['archive_entries']=len(z.infolist()); record['asset_file_entries']=sum(Path(i.filename).suffix.lower() in {'.glb','.gltf','.fbx','.obj','.blend','.png','.jpg','.jpeg','.wav','.ogg','.mp3','.hdr','.exr'} for i in z.infolist()); record['license_entries']=[i.filename for i in z.infolist() if 'license' in i.filename.lower()][:20]
            h=hashlib.sha256()
            with dest.open('rb') as f:
                for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
            record.update(state='downloaded',sha256=h.hexdigest(),bytes=dest.stat().st_size)
        except Exception as e: record['error']=str(e); tmp.unlink(missing_ok=True)
        report.append(record); print(provider,key,record['state'],flush=True)
    def fail(provider,key,exc):report.append({'provider':provider,'id':key,'state':'discovery_error','error':str(exc)})
    for slug in PACKS:
        if spent>=MAX_TOTAL:break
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
            acquire('kenney',slug,links[0],page,'https://kenney.nl/support')
        except Exception as e:fail('kenney',slug,e)
    for term in QUERIES:
        if spent>=MAX_TOTAL:break
        try:
            api='https://ambientcg.com/api/v2/downloads_csv?'+u.urlencode({'q':term,'type':'Material','sort':'Popular'})
            links=ambient_links(read(api)); count=0
            for name,url in links.items():
                key=name.removesuffix('.zip')
                if ('ambientcg',key) in seen:continue
                acquire('ambientcg',key,url,'https://ambientcg.com/a/'+name.split('_')[0],'https://docs.ambientcg.com/license/'); count+=1
                if count>=args.per_material or spent>=MAX_TOTAL:break
            if not links:raise ValueError('no matching 1K JPG ZIP links found')
        except Exception as e:fail('ambientcg',term,e)
    result={'version':'0.5','timestamp_utc':datetime.now(timezone.utc).isoformat(),'transfer_bytes':spent,'downloaded':sum(x['state']=='downloaded' for x in report),'records':report,'status':'candidate intake only; not game-ready'}
    (root/'inventory.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Inventory:',root/'inventory.json',flush=True)
    return 0 if result['downloaded'] else 1
if __name__=='__main__':raise SystemExit(main())
