"""Local per-run fishing settings. Shared by the launcher and worker."""
import json
from pathlib import Path

path=Path('pond-settings.json')
defaults=dict(bite=12,reel=25,angle=55,terrain=True,step=True)
def validate(data):
    if type(data)!=dict or data.keys()!=defaults.keys():raise ValueError
    for k,lo,hi in [('bite',8,40),('reel',15,60),('angle',35,80)]:
        if type(data[k])!=int or not lo<=data[k]<=hi:raise ValueError
    if any(type(data[k])!=bool for k in ('terrain','step')):raise ValueError
    return data

def read():
    try:return validate(json.loads(path.read_text('utf8')))
    except (OSError,ValueError):return defaults.copy()
