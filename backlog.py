"""Balance historic processing across archive years without delaying new days."""
import datetime as dt
import json,os
from pathlib import Path

def choose(latest,known,retry,limit):
    first=dt.date(2024,1,1)
    groups={}
    due=[]
    for i in range(1,(latest-first).days+1):
        day=latest-dt.timedelta(days=i)
        key=day.isoformat()
        if key in retry:
            if retry[key]<=latest.isoformat():due.append(day)
        elif key not in known:groups.setdefault(day.year,[]).append(day)
    chosen=due[-1:]
    if chosen and chosen[0].year in groups:
        groups[chosen[0].year]=groups.pop(chosen[0].year)
    while len(chosen)<limit and any(groups.values()):
        for group in groups.values():
            if group and len(chosen)<limit:chosen.append(group.pop(0))
    return sorted(chosen,reverse=True)

if __name__=='__main__':
    latest=dt.datetime.now(dt.timezone.utc).date()-dt.timedelta(days=1)
    pending=choose(latest,json.loads(Path('paths.json').read_text()),
                   json.loads(Path('deferred.json').read_text()),int(os.getenv('BATCH') or 12))
    from index import repairs
    run=bool(repairs(Path('days'),Path('coverage'),latest)) or os.getenv('MODE')!='history' or bool(pending)
    print('Next historical batch:',*[str(d) for d in pending])
    with open(os.environ['GITHUB_OUTPUT'],'a') as output:
        print('run='+('yes' if run else 'no'),file=output)
