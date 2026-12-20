"""1280x720 pond detector. Keep native hits and revisit dark or crowded water."""
import math
import time
import cv2 as cv
import maapetit.agent.inland_fishing_vision as vision

_retry={}

def duplicate(a,b):
    x,y,w,h=a.box
    X,Y,W,H=b.box
    overlap=max(0,min(x+w,X+W)-max(x,X))*max(0,min(y+h,Y+H)-max(y,Y))
    distance=math.hypot(a.cx-b.cx,a.cy-b.cy)
    return (distance<16 or overlap>.54*min(w*h,W*H)
            or (distance<.34*max(w,h,W,H) and overlap>.28*min(w*h,W*H)))

def full(im):
    return vision.detect_inland_fish_shadows(im,use_inland_seg=False,mask_route_line=False)

def merge(found,extra):
    # Already NMS-filtered detections from one pass may be overlapping fish.
    found.extend([candidate for candidate in extra if not any(duplicate(candidate,f) for f in found)])

def plausible(im,f):
    if f.peak_contrast>=40:return True
    x,y,w,h=f.box
    roi=im[y:y+h,x:x+w,1]
    if not roi.size:return False
    return cv.meanStdDev(roi)[1][0,0]>=4

def scan(im,*,tracking=False,expected=None,local=True):
    hits=full(im)
    if im.shape[:2]!=(720,1280):return hits
    light=cv.mean(im[100:420:8,180:1100:8])[1]
    boosted=im
    if 6<light<62:
        gain=min(3.8,94/light)
        boosted=cv.convertScaleAbs(im,alpha=gain,beta=-min(16,6*(gain-1)))
        hits=[f for f in hits if f.dist_to_player>=130 or f.peak_contrast>=40 or tracking]
        merge(hits,[f for f in full(boosted) if plausible(boosted,f)])
    if tracking and (expected is None or any(math.hypot(f.cx-expected[0],f.cy-expected[1])<32 for f in hits)):
        return hits
    found=hits if tracking else [f for f in hits if f.cy<=418 and f.dist_to_player<490]
    detector=vision.get_fish_detector()
    if detector is None or light<6:return found
    hints=[]
    if local and not tracking:
        import minifish
        try:hints=minifish.suggest(im,found)
        except (cv.error,OSError,ValueError,IndexError):
            minifish.suggest.model=None
    # Two overlapping crops, preserving the full-frame player and HUD exclusions.
    mask=None
    for left in ((80 if expected[0]<640 else 560,) if tracking else (80,560)):
        tile=boosted[25:505,left:left+640]
        nearby=[f for f in found if left+50<f.cx<left+590]
        targets=[(x,y) for _,x,y in hints if left+48<x<left+592]
        if not tracking and not nearby and not targets:
            # Probe empty banks too. Repeat immediately on the confirmation frame.
            now=time.monotonic()
            if not local or now<_retry.get(left,0):continue
            _retry[left]=now+.40
        if mask is None:mask=vision._build_inland_exclusion_mask(im,mask_route_line=False)
        extra=detector.detect(tile,conf_fish=.29 if targets else .40,conf_gold=.52,iou_nms=.55,
            min_y=40,max_y=393,hud_mask=mask[25:505,left:left+640],
            player_xy=(640-left,395))
        for d in sorted(extra,key=lambda d:-d.confidence):
            x,y,w,h=d.box
            if d.dist_to_player>=490 or x<3 or x+w>=637 or max(w,h)<24:continue
            if d.is_gold and max(w,h)<=45:continue
            if d.confidence<.40 and not any(math.hypot(d.cx+left-u,d.cy+25-v)<28 for u,v in targets):continue
            fish=vision.FishShadow(cx=d.cx+left,cy=d.cy+25,box=(x+left,y+25,w,h),
                area_px=d.area_px,peak_contrast=round(d.confidence*100,1),
                dist_to_player=d.dist_to_player,is_gold=d.is_gold,
                source='ai_gold' if d.is_gold else 'ai_fish')
            merge(found,[fish])
            if not tracking and local:_retry[left]=0
    return found
