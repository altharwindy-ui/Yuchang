"""Measure retention under simulated dimming, not ground-truth accuracy."""
from pathlib import Path
import sys
import time
import cv2 as cv
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.argv=['replay','probe']
import pond
import shadows

def base(im):
    return [f for f in shadows.full(im) if f.cy<=418 and f.dist_to_player<490]

def retained(ref,hits):
    # One prediction can satisfy only one reference in a school.
    distances=sorted(((a.cx-b.cx)**2+(a.cy-b.cy)**2,i,j)
        for i,a in enumerate(ref) for j,b in enumerate(hits))
    used=set()
    matched=set()
    for distance,i,j in distances:
        if distance<24**2 and i not in matched and j not in used:
            matched.add(i)
            used.add(j)
    return len(matched)

if __name__=='__main__':
    samples=[]
    for path in sorted(Path('test-frames').glob('*.jpg')):
        if not path.stem.removeprefix('route').isdigit():continue
        im=cv.resize(cv.imread(str(path)),(1280,720))
        samples.append((im,base(im)))
    for factor in (1,.38,.23):
        times=[]
        counts=np.zeros(4,dtype=int)
        for im,ref in samples:
            if factor!=1:
                im=cv.GaussianBlur(cv.convertScaleAbs(im,alpha=factor,beta=7),(3,3),.7)
            old=base(im)
            t=time.perf_counter()
            new=pond.fast_fish(im)
            times.append(1000*(time.perf_counter()-t))
            n=retained(ref,new)
            counts+=[len(ref),retained(ref,old),n,len(new)-n]
        print('factor',factor,'frames',len(samples),'ref/old/new/unmatched',counts,
              'median ms',round(np.median(times)))
