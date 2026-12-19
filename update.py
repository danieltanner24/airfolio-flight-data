"""Refresh recent UTC indexes, rebuilding yesterday's file for overnight arrivals."""
import datetime as dt
import tempfile
from daily import build, Path
from index import compile_day, manifest, ROOT

out=ROOT/'days'
out.mkdir(exist_ok=True)
today=dt.datetime.now(dt.timezone.utc).date()
latest=today-dt.timedelta(days=1)
# Recover missed runs without reprocessing the whole archive.
missing=[latest-dt.timedelta(days=i) for i in range(14)
         if not (out/f'{latest-dt.timedelta(days=i)}.zip').exists()]
if not missing:
    print("Already current")
else:
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        for day in sorted(set(missing[:3]+[max(missing)-dt.timedelta(days=1)])):
            for target in (day,day+dt.timedelta(days=1)):
                if target<=latest:
                    try:build(target,folder)
                    except Exception as exc:print(target,str(exc)[:240])
            if (folder/f'{day}.csv').exists() and (day==latest or (folder/f'{day+dt.timedelta(days=1)}.csv').exists()):
                compile_day(day,folder,out)
    manifest(out)
