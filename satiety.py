"""Read the HUD for display only. Never issue inputs from a numerical estimate."""
from pathlib import Path

import cv2 as cv
import numpy as np


def glyphs(img):
    white=cv.inRange(img,(137,160,165),(255,255,255))
    orange=cv.inRange(img,(0,49,130),(105,162,255))
    groups=[]
    for mask in (white,orange):
        stats=cv.connectedComponentsWithStats(mask)[2]
        parts=[]
        for x,y,w,h,area in stats[1:]:
            if not 12<=h<=21 or not 5<=w<=16 or area<37 or not 10<=y+h/2<=27:
                continue
            if not 8<=x+w/2<=51: continue
            cropped=mask[y:y+h,x:x+w]
            norm=cv.resize(cropped,(14,20),interpolation=cv.INTER_AREA)
            parts.append((int(x),norm))
        if 1<=len(parts)<=2:
            parts.sort(key=lambda p:p[0])
            if len(parts)==2 and not 9<=parts[1][0]-parts[0][0]<=19:continue
            groups.append(parts)
    return max(groups,key=len,default=[])


class Reader:
    def __init__(self):
        self.samples=np.load(Path(__file__).with_name('digits.npz'),allow_pickle=False)
        self.labels=self.samples['labels']
        self.masks=self.samples['masks'].astype('float32')/255

    def read(self,frame):
        found=glyphs(frame[554:588,994:1052])
        if not found:return None
        result=''
        for _,digit in found:
            errs=np.mean(np.abs(self.masks-digit.astype('float32')/255),axis=(1,2))
            i=np.argmin(errs)
            if errs[i]>.22:return None
            result+=str(self.labels[i])
        return int(result) if int(result)<=99 else None

