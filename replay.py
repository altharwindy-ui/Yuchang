"""Replay camera displacement against actual pre/post-turn coordinates."""
import json,re,math,statistics,sys
from pathlib import Path
from collections import Counter
def pairs(root):
    events=[json.loads(s) for s in (root/'decisions.jsonl').read_text('utf8').splitlines()]
    coords=re.findall(r'([0-9:]{8}) .*?确认鱼影（位置 (\d+),(\d+)',(root/'pond.log').read_text('utf8'))
    for t,x,y in coords:
        chosen=[e for e in events if e['reason']=='确认' and e['time']==t]
        if len(chosen)==1:
            yield chosen[0],int(x),int(y)

def error(row,factor,delta):
    e,x,y=row
    t=e['turn']*factor
    dx=e['x']-640
    dy=420-e['y']
    a=640+dx*math.cos(t)-dy*math.sin(t)
    b=420-dy*math.cos(t)-dx*math.sin(t)+delta
    return math.hypot(a-x,b-y)
if __name__=='__main__':
    rows=list(pairs(Path(sys.argv[1])))
    for step in (True,False):
        sub=[p for p in rows if p[0]['step']==step and p[0]['turn']]
        if not sub:continue
        for factor,delta in [(.0021,0),(.0021,65),(.0016,40),(.0015,0)]:
            errs=[error(p,factor,delta) for p in sub]
            print(step,len(sub),factor,delta,round(statistics.median(errs)),round(max(errs)))
