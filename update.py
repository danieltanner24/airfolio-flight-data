"""Update missing UTC indexes and refresh provisional overnight arrivals."""
import datetime as dt
import tempfile, os, json
from daily import build, Path
from index import compile_day, manifest, ROOT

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
if os.getenv("GITHUB_EVENT_NAME")=="workflow_dispatch":
    published=max((p.stem for p in out.glob('*.zip')),default=None)
    if published:
        targets.add(dt.date.fromisoformat(published))
# Work backwards in small batches. Reserve a slot to retry gaps without
# allowing an unavailable upstream day to block the rest of the archive.
history=dt.date(2024,1,1)
known=json.loads((ROOT/'paths.json').read_text()) if (ROOT/'paths.json').exists() else {}
pending=[latest-i*one for i in range(1,(latest-history).days+1)
         if str(latest-i*one) not in known]
deferred=ROOT/'deferred.json'
retry=json.loads(deferred.read_text()) if deferred.exists() else {}
backfill=[d for d in pending if str(d) not in retry][:6]
due=[d for d in pending if retry.get(str(d),'9999')<=str(latest)]
if due:backfill.append(due[-1])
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
            continue
        if day==latest or available(day+one) or not (out/f'{day+one}.zip').exists():
            compile_day(day,folder,out,paths)
            rebuilt.add(day)
        if day>first and day-one not in rebuilt and available(day-one):
            compile_day(day-one,folder,out,paths)
            rebuilt.add(day-one)
    for day in backfill:
        if day in rebuilt:continue
        if available(day) and available(day+one):
            compile_day(day,folder,None,paths)
            retry.pop(str(day),None)
        else:
            retry[str(day)]=str(latest+7*one)
    deferred.write_text(json.dumps(retry,sort_keys=True,indent=1)+'\n')
manifest(out)
if not (out/f'{latest-one}.zip').exists():
    print("::warning::Daily feed is more than one day behind. Check the upstream releases.")
print("Latest indexed day",max(p.stem for p in out.glob('*.zip')))
