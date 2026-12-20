"""Local pond samples. Coordinate system: 1280x720, x/y/w/h/gold."""
import json,os,re,time,hashlib
from pathlib import Path

ROOT=Path('stats/labels')
def collect(im):
    """Optional, bounded collection. Never queue frames behind a busy detector."""
    if not Path('collect.enabled').is_file() or im.shape[:2]!=(720,1280):return
    now=time.monotonic()
    if now<getattr(collect,'due',0) or getattr(collect,'busy',False):return
    collect.due=now+8
    if not hasattr(collect,'remaining'):
        collect.remaining=500-sum(1 for _ in ROOT.glob('live*.json'))
        collect.source='live'+os.urandom(4).hex()
        collect.start=now
    if collect.remaining<=0:return
    import threading
    def worker(frame):
        try:
            save(frame,collect.source,int(1000*(now-collect.start)))
            collect.remaining-=1
        except Exception as exc:print('样本保存失败',exc)
        finally:collect.busy=False
    collect.busy=True
    threading.Thread(target=worker,args=(im.copy(),),daemon=True).start()
def path_for(key):
    if type(key)!=str or not re.fullmatch(r'(vid|live)[a-f0-9]{8}-[0-9]{6,12}',key):raise ValueError
    return ROOT/(key+'.json')

def records():
    return [json.loads(p.read_text('utf8')) for p in sorted(ROOT.glob('*.json')) if p.is_file()]

def review(data):
    path=path_for(data['key'])
    row=json.loads(path.read_text('utf8'))
    if row['revision']!=data['revision']:raise ValueError
    boxes=data['boxes']
    if data['status'] not in ('verified','skip','pending') or type(boxes)!=list or len(boxes)>50:raise ValueError
    for box in boxes:
        if type(box)!=list or len(box)!=5 or any(type(k)!=int for k in box):raise ValueError
        x,y,w,h,g=box
        if not (0<=x<=1280-w and 0<=y<=720-h and min(w,h)>=6 and g in (0,1)):raise ValueError
    row.update(status=data['status'],boxes=boxes,revision=row['revision']+1)
    write(path,row)
    return row

def train():
    from minifish import MODEL,fit,predict
    import math,cv2 as cv
    rows=[r for r in records() if r['status']=='verified']
    sources=sorted(set(r['source'] for r in rows),key=lambda s:sum(r['source']==s for r in rows))
    if len(sources)<2:raise ValueError('请至少审核两段不同来源，较少的一段用于验证')
    valid=[r for r in rows if r['source']==sources[0]]
    training=[r for r in rows if r['source']!=sources[0]]
    if len(valid)<5 or len(training)<15:raise ValueError('至少需要 15 张训练帧和另一来源的 5 张验证帧')
    tmp=MODEL/'candidate.xml.gz'
    model,pos,neg=fit(training,ROOT,tmp)
    matched=total=other=0
    for r in valid:
        truth=[(x+w/2,y+h/2) for x,y,w,h,_ in r['boxes']]
        total+=len(truth)
        for score,x,y in predict(model,cv.imread(str(ROOT/(r['key']+'.jpg')))):
            if score<.50:break
            dist,idx=min(((math.hypot(x-u,y-v),i) for i,(u,v) in enumerate(truth)),default=(100,-1))
            if dist<=35:
                matched+=1;truth.pop(idx)
            else:other+=1
    if total<5:raise ValueError('请在验证来源中至少标出 5 条鱼')
    ok=matched>0 and matched>=other
    if ok:os.replace(tmp,MODEL/'reviewed.xml.gz')
    return f'训练 {len(training)} 张，验证 {len(valid)} 张。候选命中 {matched}/{total}，未匹配 {other}。'+('下次启动生效' if ok else '候选误报过多或无命中，保留旧模型')
def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False),'utf8')
    os.replace(tmp,path)

def save(im,source,stamp):
    import cv2 as cv
    import shadows
    im=cv.resize(im,(1280,720),interpolation=cv.INTER_AREA)
    key=f'{source}-{stamp:06d}'
    path=ROOT/(key+'.json')
    if path.exists():return
    hits=shadows.scan(im,local=False)
    boxes=[[*map(int,f.box),int(f.is_gold)] for f in hits]
    ROOT.mkdir(parents=True,exist_ok=True)
    cv.imencode('.jpg',im,[cv.IMWRITE_JPEG_QUALITY,94])[1].tofile(str(path.with_suffix('.jpg')))
    write(path,dict(key=key,source=source,stamp=stamp,boxes=boxes,original=boxes,
                    status='pending',revision=0,light=int(cv.mean(im[100:420,180:1100])[1])))

def video(file,step):
    import cv2 as cv
    cap=cv.VideoCapture(str(file))
    if not cap.isOpened():raise ValueError(file)
    fps=cap.get(cv.CAP_PROP_FPS)
    source='vid'+hashlib.sha256((file.name+str(file.stat().st_size)).encode()).hexdigest()[:8]
    i=0
    while cap.grab():
        if i%round(step*fps)==0:
            ok,frame=cap.retrieve()
            if ok:save(frame,source,round(i*1000/fps))
        i+=1
    cap.release()
    print(source,i,flush=True)

if __name__=='__main__':
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    files=sys.argv[1:]
    sys.argv=['samples','probe']
    import pond
    if files==['--train']:
        try:result=train()
        except Exception as e:result='训练未完成 '+str(e)[:200]
        write(Path('stats/model/train.json'),dict(result=result))
    else:
        for file in files:video(Path(file),1 if '18-46-45' in file else 3)
