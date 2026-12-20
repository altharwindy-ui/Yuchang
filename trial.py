"""Run one bounded fishing trial through the local console, preserving F9."""
import json,time,ctypes,sys
from datetime import datetime,timedelta
from pathlib import Path
from collections import Counter
from http.client import HTTPConnection

def api(action):
    c=HTTPConnection('127.0.0.1',18769,timeout=4)
    try:
        c.request('GET' if action=='summary' else 'POST','/'+action,headers={'Origin':'http://127.0.0.1:18769'})
        r=c.getresponse()
        if r.status!=200:raise RuntimeError(r.status)
        return json.loads(r.read()) if action=='summary' else r.read()
    finally:c.close()

def run(seconds):
    config=api('summary')
    if config['active']:raise RuntimeError('busy')
    start=datetime.now()
    end=start+timedelta(seconds=seconds)
    folder=Path('stats')/start.strftime('trial-%Y%m%d-%H%M%S')
    folder.mkdir(parents=True)
    paths=[Path(n) for n in ('pond.log','aim.jsonl','fish.jsonl','decisions.jsonl','engine.log')]
    offsets={p:p.stat().st_size if p.exists() else 0 for p in paths}
    (folder/'config.json').write_text(json.dumps(dict(start=str(start),end=str(end),auto=config['auto'],config=config['config'])),'utf8')
    def save(status):
        for p in paths:
            if not p.exists():continue
            with p.open('rb') as f:
                f.seek(offsets[p])
                data=f.read()
            with (folder/p).open('ab') as f:f.write(data)
            offsets[p]+=len(data)
        def read(name):
            p=folder/name
            return p.read_text('utf8',errors='replace') if p.exists() else ''
        def counts(name,key):
            c=Counter()
            for line in read(name+'.jsonl').splitlines():
                try:c[json.loads(line)[key]]+=1
                except (KeyError,ValueError):pass
            return c
        a=counts('aim','outcome')
        fish=counts('fish','name')
        log=read('pond.log')
        n=sum(a.values())-a['stopped']
        report=dict(start=str(start),deadline=str(end),updated=str(datetime.now()),status=status,attempts=n,
            hit_rate=round(a['hit_cast']/n,4) if n else None,aims=a,catches=sum(fish.values()),fish=fish,
            events=counts('decisions','reason'),food=log.count('已自动按 Z'),turns=log.count('确认「坐下」'),tail=log.splitlines()[-5:])
        tmp=folder/'summary.tmp'
        tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
        tmp.replace(folder/'summary.json')
    api('fish')
    time.sleep(1)
    try:
        while True:
            if datetime.now()>=end:
                Path('stop.flag').touch()
                time.sleep(4)
                save('deadline')
                break
            if not api('summary')['active']:
                save('ended')
                break
            save('running')
            time.sleep(min(5,max(0,(end-datetime.now()).total_seconds())))
    except BaseException:
        Path('stop.flag').touch()
        save('monitor_error')
        raise

if __name__=='__main__':run(int(sys.argv[1]))
