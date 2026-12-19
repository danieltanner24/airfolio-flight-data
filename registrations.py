"""Refresh airline aircraft supplements. Only airframe fields leave memory."""
import csv,datetime as dt,io,json,re,subprocess,tempfile,zipfile
from collections import Counter,defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parent
MIC='https://raw.githubusercontent.com/Mictronics/aircraft-database/main/indexedDB_old.zip'
FAA='https://github.com/PlaneQuery/OpenAirframes/releases/latest/download/ReleasableAircraft_{0}.zip'
TYPES=set("""A306 A310 A318 A319 A320 A321 A19N A20N A21N A332 A333 A338 A339 A342 A343 A345 A346 A359 A35K A388 BCS1 BCS3
B712 B732 B733 B734 B735 B736 B737 B738 B739 B37M B38M B39M B3XM B744 B748 B752 B753 B762 B763 B764 B772 B773 B77L B77W B788 B789 B78X
E135 E145 E170 E75L E75S E190 E195 E290 E295 CRJ1 CRJ2 CRJ7 CRJ9 CRJX AT43 AT45 AT46 AT72 AT75 AT76 DH8A DH8B DH8C DH8D MD11 MD82 MD83 MD88 MD90 SF34 SU95 C919 ARJ2 F70 F100""".split())

def download(url,path):
    subprocess.run(['curl','-fsSL','--max-time','120','--retry','2','--max-filesize','160000000',url,'-o',str(path)],check=True)

def valid(h,r,t):
    return (t in TYPES and re.fullmatch('[0-9A-F]{6}',h) and h not in ('000000','FFFFFF')
            and re.fullmatch('[A-Z0-9]{1,3}-?[A-Z0-9]{2,6}',r) and len(r.replace('-',''))>=4
            and r not in ('UNKNOWN','NONE','NULL','UNKN','BLOCKED','N00000'))

def worldwide(path):
    with zipfile.ZipFile(path) as z:
        info=z.getinfo('aircrafts.json')
        if info.file_size>100_000_000:raise ValueError('Oversized directory')
        data=json.loads(z.read(info))
        stamp=dt.date(*info.date_time[:3])
    result={}
    for h,row in data.items():
        r,t=row.get('r') or '',row.get('t') or ''
        if valid(h,r,t):result[h]=(r,t)
    if len(result)<15000:raise ValueError('Incomplete worldwide directory')
    return stamp,result

def american(path,reference,stamp):
    # Learn FAA model-code equivalents only from multiple agreeing tail/hex pairs.
    votes=defaultdict(Counter)
    rows=[]
    with zipfile.ZipFile(path) as z:
        if z.getinfo('MASTER.txt').file_size>500_000_000:raise ValueError('Oversized FAA file')
        with z.open('MASTER.txt') as file:
            reader=csv.reader(io.TextIOWrapper(file,encoding='utf-8-sig',errors='replace'))
            header=[x.strip() for x in next(reader)]
            fields=[header.index(k) for k in ['N-NUMBER','MFR MDL CODE','MODE S CODE HEX','CERT ISSUE DATE','STATUS CODE']]
            for row in reader:
                if len(row)<=max(fields):continue
                n,m,h,date,status=(row[i].strip() for i in fields)
                if status!='V' or not m or not re.fullmatch(r'\d{8}',date):continue
                r='N'+n
                if h in reference and reference[h][0]==r:votes[m][reference[h][1]]+=1
                rows.append((h,r,m,date))
    if len(rows)<100000:raise ValueError('Incomplete FAA file')
    models={}
    for m,counts in votes.items():
        t,count=counts.most_common(1)[0]
        if t in TYPES and count>=5 and count>=0.98*sum(counts.values()):models[m]=t
    result={}
    for h,r,m,date in rows:
        if m not in models or not valid(h,r,models[m]):continue
        try:first=dt.date.fromisoformat(date)
        except ValueError:continue
        if first<=stamp:result[h]=(r,models[m],first)
    if len(result)<3000:raise ValueError('Insufficient FAA model matches')
    return result

def merge(base,mic,faa):
    result={}
    stamp,world=mic
    for h,(r,t) in world.items():
        if h not in base:result[h]=(r,t,stamp,'Mictronics')
    for h,(r,t,first) in faa.items():
        if h in base:continue
        if h in world and world[h]!=(r,t):
            result.pop(h,None)
            continue
        result[h]=(r,t,first,'FAA')
    counts=Counter(r for r,t,first,s in result.values())
    existing={r for r,t in base.values()}
    return {h:v for h,v in result.items() if counts[v[0]]==1 and v[0] not in existing}

def refresh(today):
    base={h:(r,t) for h,r,t in csv.reader((ROOT/'registry.csv').open())}
    with tempfile.TemporaryDirectory() as tmp:
        mic=Path(tmp)/'world.zip'
        faa=Path(tmp)/'faa.zip'
        download(MIC,mic)
        world=worldwide(mic)
        for age in range(3):
            stamp=today-dt.timedelta(days=age)
            try:download(FAA.format(stamp),faa)
            except subprocess.CalledProcessError:continue
            break
        else:raise ValueError('No recent FAA release')
        us=american(faa,base,stamp)
    if not 0<=(today-world[0]).days<=30:raise ValueError('Worldwide source stale')
    live=merge(base,world,us)
    file=ROOT/'supplements.csv'
    old=list(csv.reader(file.open())) if file.exists() else []
    prior={h:(r,t) for h,r,t,start,end,source in old if end==''}
    if len(live)<1000 or len(live)<len(prior)*0.85:raise ValueError('Unexpected drop in registrations')
    if len(set(prior)-set(live))>max(100,len(prior)*0.10):raise ValueError('Unexpected churn')
    updated=[]
    stopped={}
    for h,r,t,start,end,source in old:
        if not end and live.get(h,())[:2]!=(r,t):end=str(today-dt.timedelta(days=1))
        if end:stopped[h]=max(end,stopped.get(h,''))
        if not end or end>=start:updated.append([h,r,t,start,end,source])
    for h,(r,t,start,source) in live.items():
        if prior.get(h)==(r,t):continue
        if h in stopped:start=max(start,dt.date.fromisoformat(stopped[h])+dt.timedelta(days=1))
        updated.append([h,r,t,str(start),'',source])
    temp=file.with_suffix('.tmp')
    with temp.open('w',newline='') as f:csv.writer(f,lineterminator='\n').writerows(sorted(updated))
    temp.replace(file)
    print('FAA',stamp,'Mictronics',world[0],'active supplements',len(live),'added',len(set(live)-set(prior)))

if __name__=='__main__':
    try:refresh(dt.datetime.now(dt.timezone.utc).date())
    except Exception as exc:
        print(f'::warning::Registration refresh failed. Keeping prior snapshot. {str(exc)[:160]}')
        if not (ROOT/'supplements.csv').exists():raise
