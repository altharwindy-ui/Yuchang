"""Independent local contrast proposals + OpenCV forest for 720p frames."""
import cv2 as cv
import numpy as np
import math
from pathlib import Path

MODEL=Path('stats/model')
def candidates(im):
    # Search both sides even if the full-frame detector returned nothing.
    small=cv.resize(im,(320,180),interpolation=cv.INTER_AREA)
    g=small[:,:,1].astype(np.float32)
    bg=cv.GaussianBlur(g,(0,0),7)
    dark=bg-cv.GaussianBlur(g,(0,0),1.45)
    ratio=dark/(bg+12)
    peaks=(ratio==cv.dilate(ratio,np.ones((9,9),np.uint8)))&(ratio>.046)&(dark>2)
    yy,xx=np.where(peaks)
    indices=np.argsort(-ratio[yy,xx])
    count=0
    for i in indices:
        x,y=int(xx[i]),int(yy[i])
        cx,cy=x*4+2,y*4+2
        d=math.hypot(cx-640,cy-420)
        if not (70<=cy<=418 and 125<d<490 and 17<=x<=302):continue
        if abs(cx-640)<72 and cy>277:continue
        if y<17:continue
        p=small[y-16:y+17,x-16:x+17].astype(np.float32)
        features=[]
        for radius in (3,7,12,16):
            sub=p[16-radius:17+radius,16-radius:17+radius]
            means,std=cv.meanStdDev(sub)
            b,green,r=means.ravel()
            features.extend([b/(green+1),r/(green+1),green/(bg[y,x]+1),*list(std.ravel()/(green+1))])
        v=p[:,:,1]
        centered=(v-v.mean())/(v.std()+1.)
        patch=cv.resize(centered,(7,7),interpolation=cv.INTER_AREA)
        features.extend([ratio[y,x],float((centered<-.55).mean()),*patch.ravel()])
        yield (cx,cy),features
        count+=1
        if count>=60:break

def predict(model,im):
    data=list(candidates(im))
    if not data:return []
    xy,features=zip(*data)
    votes=model.getVotes(np.array(features,np.float32),0)
    pos=int(np.where(votes[0]==1)[0][0])
    scores=votes[1:,pos]/votes[1:].sum(axis=1)
    return sorted(((float(s),x,y) for s,(x,y) in zip(scores,xy)),reverse=True)

def extras(model,im,hits,threshold=.82):
    existing=[(f.cx,f.cy) for f in hits]
    picked=[]
    for score,x,y in predict(model,im):
        if score<threshold:break
        if any(math.hypot(x-u,y-v)<45 for u,v in existing+picked):continue
        picked.append((x,y))
        yield score,x,y
        if len(picked)>=4:break

def fit(records,folder,output):
    cv.setRNGSeed(7)
    data=[];labels=[]
    for row in records:
        im=cv.imread(str(folder/(row['key']+'.jpg')))
        if im is None:raise ValueError('缺少样本 '+row['key'])
        for flip in (False,True):
            frame=cv.flip(im,1) if flip else im
            for (cx,cy),f in candidates(frame):
                x=1279-cx if flip else cx
                dist=min((math.hypot((x-u-w/2)/max(18,.4*w),(cy-v-h/2)/max(16,.4*h))
                          for u,v,w,h,_ in row['boxes']),default=100)
                if 1<dist<1.7:continue
                data.append(f);labels.append(int(dist<=1))
    n=sum(labels)
    if n<12 or len(data)-n<25:raise ValueError('可用正负样本不足，请继续审核有鱼和无鱼场景')
    model=cv.ml.RTrees_create()
    model.setMaxDepth(10);model.setMinSampleCount(3)
    model.setTermCriteria((cv.TERM_CRITERIA_MAX_ITER,64,0))
    neg=len(data)-n
    # Without balancing, shore and grass peaks swamp the fish samples.
    ix=np.concatenate([np.tile(np.flatnonzero(labels),3),
        np.random.default_rng(1).choice(np.flatnonzero(np.array(labels)==0),size=min(6*n,neg),replace=False)])
    data=np.array(data)[ix];labels=np.array(labels)[ix]
    model.train(np.array(data,np.float32),cv.ml.ROW_SAMPLE,np.array(labels,np.int32))
    output.parent.mkdir(parents=True,exist_ok=True)
    model.save(str(output))
    return model,n,neg

def suggest(im,hits):
    import time
    now=time.monotonic()
    if now-getattr(suggest,'last',-1)<.23:return []
    suggest.last=now
    if not hasattr(suggest,'model'):
        path=MODEL/'reviewed.xml.gz'
        if not path.exists():path=Path(__file__).with_name('pilot.xml.gz')
        suggest.model=cv.ml.RTrees_load(str(path)) if path.exists() else None
    return [] if suggest.model is None else list(extras(suggest.model,im,hits,.50))
