"""Update missing UTC indexes and refresh provisional overnight arrivals."""
import datetime as dt
import tempfile, os, json
from backlog import choose
from daily import build, Path
from index import compile_day, manifest, ROOT, repairs

paths=ROOT/'routez'
out=ROOT/'days'
out.mkdir(exist_ok=True)
one=dt.timedelta(days=1)
latest=dt.datetime.now(dt.timezone.utc).date()-one
first=dt.date(2026,9,30)
missing=[latest-i*one for i in range((latest-first).days+1)
         if not (out/f'{latest-i*one}.zip').exists()]
# Limit recovery work per run. Retry older gaps in rotation.
targets=set(missing[:2])
if len(missing)>2:
    targets.add(missing[2+latest.toordinal()%(len(missing)-2)])
# Manual runs also exercise live downloads and decoding on the latest published day.
if os.getenv("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.getenv("MODE")!="history":
    published=max((p.stem for p in out.glob('*.zip')),default=None)
    if published:
        targets.add(dt.date.fromisoformat(published))
known=json.loads((ROOT/'paths.json').read_text())
deferred=ROOT/'deferred.json'
retry=json.loads(deferred.read_text())
mode=os.getenv("MODE","daily")
if mode=="repair":
    day=dt.date.fromisoformat(os.environ["REBUILD_DATE"])
    if day<first or day>=latest:raise ValueError("Choose a completed daily archive date")
    targets={day}
    backfill=[]
elif mode=="history":
    targets=set()
    backfill=choose(latest,known,retry,int(os.getenv("BATCH") or "12"))
else:
    backfill=[]
# Recheck previously skipped registrations and bootstrap the old daily indexes.
fixes=[]
if mode=='history':
    fixes=[day for day in repairs(out,ROOT/'coverage',latest,limit=10000)
           if retry.get(str(day),'')<=str(latest)][:2]
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    tried=set()
    def available(day):
        if day not in tried:
            tried.add(day)
            try:
                build(day,folder)
            except Exception as exc:
                print(f"::warning::No complete replay for {day}. {str(exc)[:240]}")
        return (folder/f'{day}.csv').exists()
    rebuilt=set()
    for day in sorted(targets,reverse=True):
        if not available(day):
            if mode=="repair":raise ValueError("Source unavailable")
            continue
        if mode=="repair":
            if not available(day+one):raise ValueError("Overnight source unavailable")
            compile_day(day,folder,out,paths)
            continue
        if day==latest or available(day+one) or not (out/f'{day+one}.zip').exists():
            compile_day(day,folder,out,paths)
            rebuilt.add(day)
        if day>first and day-one not in rebuilt and available(day-one):
            compile_day(day-one,folder,out,paths)
            rebuilt.add(day-one)
    for day in fixes:
        if not available(day) or not available(day+one):
            retry[str(day)]=str(latest+7*one)
            continue
        compile_day(day,folder,out,paths)
        rebuilt.add(day)
        retry.pop(str(day),None)
    for day in backfill:
        if day in rebuilt or day in fixes:continue
        try:
            if not available(day):raise ValueError("Missing departure day")
            complete=available(day+one)
            compile_day(day,folder,None,paths)
            if complete:retry.pop(str(day),None)
            else:
                retry[str(day)]=str(latest+7*one)
                print(f"::warning::{day} missing overnight arrivals, retrying in a week")
        except Exception as exc:
            print(f"::warning::Deferring {day}: {str(exc)[:160]}")
            retry[str(day)]=str(latest+7*one)
    deferred.write_text(json.dumps(retry,sort_keys=True,indent=1)+'\n')
if mode!="history" or fixes:manifest(out)
if not (out/f'{latest-one}.zip').exists():
    print("::warning::Daily feed is more than one day behind. Check the upstream releases.")
print("Latest indexed day",max(p.stem for p in out.glob('*.zip')))
