"""Update missing UTC indexes and refresh provisional overnight arrivals."""
import datetime as dt
import tempfile, os
from daily import build, Path
from index import compile_day, manifest, ROOT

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
            compile_day(day,folder,out)
            rebuilt.add(day)
        if day>first and day-one not in rebuilt and available(day-one):
            compile_day(day-one,folder,out)
            rebuilt.add(day-one)
manifest(out)
if not (out/f'{latest-one}.zip').exists():
    print("::warning::Daily feed is more than one day behind. Check the upstream releases.")
print("Latest indexed day",max(p.stem for p in out.glob('*.zip')))
