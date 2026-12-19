"""Build day indexes from the public adsb.lol replay files."""
import ctypes, datetime as dt, pathlib, subprocess, os, re, tarfile, tempfile, time
from isal import igzip
Path=pathlib.Path
ROOT=Path(__file__).resolve().parent

def request(url,start,end):
    result=subprocess.run(['curl','-fsSL','--retry','2','--max-time','140','--max-filesize',str(end-start+1),'-r',f'{start}-{end}',url],capture_output=True,check=True)
    return result.stdout

def length(url):
    r=subprocess.check_output(['curl','-fsSL','--retry','2','--max-time','60','-D','-','-r','0-0','--max-filesize','1',url])
    return int(re.search(rb'(?i)content-range: bytes 0-0/(\d+)',r)[1])

def fetch(day,seed=None,replica='prod'):
    tag=f'v{day:%Y.%m.%d}-planes-readsb-{replica}-0'
    url=f'https://github.com/adsblol/globe_history_{day.year}/releases/download/{tag}/{tag}.tar.a'
    first=seed.read_bytes() if seed else request(url+'a',0,2097151)
    if b'./heatmap/' in first[:2097152]:
        block=first+request(url+'a',len(first),1048575999)
    else:
        blocks=[]
        remaining=1048576000
        part='a'
        end=length(url+part)
        while end==2000000000:
            part=chr(ord(part)+1)
            end=length(url+part)
        while remaining:
            n=min(end,remaining)
            blocks.append(request(url+part,end-n,end-1))
            remaining-=n
            part=chr(ord(part)-1)
            end=2000000000
        block=b''.join(reversed(blocks))
    chunks={}
    for match in re.finditer(rb'\./heatmap/(\d\d)\.bin\.ttf\x00',block):
        at=match.start()
        member=tarfile.TarInfo.frombuf(block[at:at+512],'ascii','strict')
        if at+512+member.size<=len(block):
            chunks[int(match[1])]=memoryview(block)[at+512:at+512+member.size]
    if len(chunks)!=48: raise ValueError(f'{day} incomplete replay ({len(chunks)})')
    return chunks

def build(day,folder,seed=None):
    file=folder/f'{day}.csv'
    if file.exists():return
    lib=ctypes.CDLL(str(ROOT/('replay.dll' if os.name=='nt' else 'replay.so')))
    try:chunks=fetch(day,seed)
    except Exception:chunks=fetch(day,None,'staging')
    temp=file.with_suffix('.tmp')
    if not lib.start(os.fsencode(temp)):raise IOError(temp)
    try:
        for i in sorted(chunks):
            buf=igzip.decompress(chunks[i])
            stamp=lib.ingest(buf,len(buf))
            if dt.datetime.fromtimestamp(stamp,dt.timezone.utc).date()!=day:raise ValueError(stamp)
    finally:lib.finish()
    if temp.stat().st_size<200000:raise ValueError(temp)
    temp.replace(file)
    print(day,len(chunks),file.stat().st_size,flush=True)
