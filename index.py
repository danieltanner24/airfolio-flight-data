"""Produce UTC departure files with matched airport endpoints."""
from collections import defaultdict
from pathlib import Path
import csv, datetime as dt, hashlib, json, math, re, zipfile

ROOT = Path(__file__).resolve().parent
registry = {h:(r,t) for h,r,t in csv.reader((ROOT/'registry.csv').open())}
# Additional address assignments scoped to confirmed operators and dates.
assignments=list(csv.reader((ROOT/'assignments.csv').open()))
def aircraft(day):
    return {(h,op):(reg,model) for h,reg,model,first,last,op in assignments
            if first<=str(day)<=last}

supplements=list(csv.reader((ROOT/'supplements.csv').open()))
def additions(day):
    key=str(day)
    return {h:(reg,model) for h,reg,model,start,end,_ in supplements
            if start<=key and (not end or key<=end) and h not in registry}

def repairs(days,coverage,latest,limit=2):
    # Avoid stale lookups without downloading the whole archive every refresh.
    stale,unseen=[],[]
    for path in sorted(days.glob('????-??-??.zip'),reverse=True):
        day=dt.date.fromisoformat(path.stem)
        if day>=latest:continue
        tracked=coverage/f'{day}.csv'
        if not tracked.exists():
            unseen.append(day)
            continue
        current=additions(day)
        with tracked.open() as f:
            if any(tuple(row[1:])!=current.get(row[0],()) for row in csv.reader(f)):
                stale.append(day)
    return (stale+unseen)[:limit]

grid = defaultdict(list)
for code,y,x in csv.reader((ROOT/'airports.csv').open()):
    y,x=float(y),float(x)
    for i in range(int(y*4)-1,int(y*4)+2):
        for j in range(int(x*4)-2,int(x*4)+3):
            grid[i,j].append((code,y,x))

def airport(lat,lon):
    lat,lon=lat/1e6,lon/1e6
    scale=math.cos(math.radians(lat))
    best,code=(6/111)**2,None
    for name,y,x in grid[int(lat*4),int(lon*4)]:
        d=(lat-y)**2+((lon-x)*scale)**2
        if d<best:best,code=d,name
    return code

def read(path,table,extra,seen=None):
    if not path.exists():return
    with path.open() as f:
        for row in csv.reader(f):
            call,hexcode,*points=row
            if hexcode not in registry:
                if seen is not None:seen.add(hexcode)
                if hexcode not in extra and (hexcode,call[:3]) not in table:continue
            yield (call,hexcode),tuple(map(int,points[:6]))+(points[6],)

def compile_day(day,folder,out,paths=None):
    start=int(dt.datetime.combine(day,dt.time(),tzinfo=dt.timezone.utc).timestamp())
    table=aircraft(day)
    extra=additions(day)
    seen=set()
    grouped=defaultdict(list)
    for key,track in read(folder/f'{day}.csv',table,extra,seen):
        grouped[key].append(track)
    tomorrow=day+dt.timedelta(days=1)
    for key,track in read(folder/f'{tomorrow}.csv',table,extra):
        if key in grouped:grouped[key].append(track)
    lines=set()
    samples=defaultdict(list)
    for (call,h),tracks in grouped.items():
        reg,model=table.get((h,call[:3]),registry.get(h) or extra.get(h))
        tracks.sort()
        for i,(ts,stop,y,x,ey,ex,_) in enumerate(tracks):
            if not start<=ts<start+86400:break
            origin=airport(y,x)
            if not origin:continue
            for j in range(i,len(tracks)):
                begin,end,sy,sx,lat,lon,_=tracks[j]
                if end-ts>21*3600 or (j>i and begin-tracks[j-1][1]>6*3600):break
                if j>i and airport(sy,sx) not in (None,origin):break
                dest=airport(lat,lon)
                if dest and dest!=origin and end-ts>=300:
                    lines.add(f'{call},{ts},{origin},{dest},{reg},{model}')
                    if paths and call[3:].isdigit():
                        trace=' '.join(t[6].strip() for t in tracks[i:j+1])
                        samples[int(call[3:])%16].append(f'{call},{ts},{origin},{dest},{reg},{model},{trace}')
                    break
    if len(lines)<1000:raise ValueError(f'{day} only {len(lines)} observations')
    if paths:
        if len(samples)!=16:raise ValueError('Missing track shards')
        paths.mkdir(exist_ok=True)
        for shard,rows in samples.items():
            with zipfile.ZipFile(paths/f'{day}-{shard}.zip','w') as z:
                z.writestr(zipfile.ZipInfo('tracks.csv'),'\n'.join(sorted(rows))+'\n',compress_type=zipfile.ZIP_DEFLATED,compresslevel=3)
    if out is None:return
    if out==ROOT/'days':
        # Only track addresses that could gain or lose a supplemental mapping.
        coverage=ROOT/'coverage'
        coverage.mkdir(exist_ok=True)
        with (coverage/f'{day}.csv').open('w') as file:
            for h in sorted(seen):
                if h in extra:file.write(f'{h},{extra[h][0]},{extra[h][1]}\n')
                else:file.write(h+'\n')
    path=out/f'{day}.zip'
    info=zipfile.ZipInfo('flights.csv')
    with zipfile.ZipFile(path.with_suffix('.part'),'w') as archive:
        archive.writestr(info,'\n'.join(sorted(lines))+'\n',compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    path.with_suffix('.part').replace(path)
    print(day,len(lines),flush=True)

def manifest(folder):
    days={p.stem:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob('????-??-??.zip'))}
    (folder/'days.json').write_text(json.dumps(days,sort_keys=True,indent=2)+'\n')
