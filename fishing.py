"""Local adjustments for the straight pond. Only imported by the running worker."""
import math
import json
import time
from collections import deque
from pathlib import Path
from statistics import median

import maapetit.agent.coastal_vision as vision
import maapetit.agent.action.inland_lake_fishing as lake
import shadows
from satiety import Reader

BASE_AIM = lake.aim_and_cast_reticle
BASE_SCHOOL = lake._run_confirmed_school_session
BASE_READY = lake.is_ready_to_cast_inland
GAINS = (deque(maxlen=12), deque(maxlen=12))

def forward(fish, *, water_mask=None):
    return fish.cy < 415 and BASE_READY(fish, water_mask=water_mask)


from settings import read
from terrain import boundaries,barrier
CFG=read()
BASE_FINISH=lake.finish_cast_and_reel
import maapetit.agent.fishing_vision as fv
BASE_REEL=fv.run_reel_loop

def timed_reel(*args,**kw):
    result=BASE_REEL(*args,**kw)
    if result.outcome=='timeout':
        event('reel_timeout',seconds=kw['reel_timeout'])
    return result

def event(reason, **data):
    with open('decisions.jsonl','a',encoding='utf8') as out:
        print(json.dumps(dict(time=time.strftime('%H:%M:%S'),reason=reason,**data),ensure_ascii=False),file=out)

def finish(runtime,*args,**kw):
    start=time.monotonic()
    result=BASE_FINISH(runtime,*args,**kw)
    reason=getattr(result,'cause',None) or type(result).__name__
    if reason=='reel_incomplete' and not runtime.stopped:
        adapter,rod=args[:2]
        if lake.is_cast_line_active(rod,runtime.capture()):
            runtime.sleep(.15)
            if not runtime.stopped and lake.is_cast_line_active(rod,runtime.capture()):
                runtime.log('收线未完成，检测到残留鱼线，尝试收回')
                if not lake.retract_cast_and_wait(runtime,adapter,rod):
                    runtime.log('未确认鱼线已收回，停止巡逻')
                    Path('stop.flag').touch()
    event(reason,seconds=round(time.monotonic()-start,2))
    return result

def match(visible,fish,x,y,radius):
    choices=[]
    for f in visible:
        if f.is_gold!=fish.is_gold:continue
        ratio=max(f.area_px,1)/max(fish.area_px,1)
        d=math.hypot(f.cx-x,f.cy-y)
        if .27<ratio<3.7 and d<=radius:
            choices.append((d+23*abs(math.log(ratio)),f))
    return min(choices,key=lambda p:p[0])[1] if choices else None

def predict_position(cx,cy,turn,stepped):
    """Predict the same shadow after the camera settles at 1280 x 720."""
    if not turn:
        return cx,cy
    theta=turn*(.0021 if stepped else .0019)
    dx,dy=cx-640,420-cy
    x=640+dx*math.cos(theta)-dy*math.sin(theta)
    y=420-dy*math.cos(theta)-dx*math.sin(theta)
    return x,y+(65 if stepped else 50)

def school(runtime,adapter,patrol,**kw):
    fish=kw['initial_target']
    dx=fish.cx-640
    angle=round(math.degrees(math.atan2(abs(dx),420-fish.cy)))
    side=1 if dx>0 else -1
    turn=0
    stepped=False
    info=dict(x=round(fish.cx),y=round(fish.cy),angle=angle,leg=round(patrol.leg,2))
    def skip(reason):
        runtime.log(f'{reason}  目标 {info["x"]},{info["y"]}  偏角 {angle}°')
        event(reason,**info)
        return 'continue',time.monotonic()+.24
    patrol.stop_walk(adapter)
    if fish.cy>415:return skip('超出前方')
    if CFG['terrain']:
        edge=barrier(boundaries(kw['initial_frame']),fish)
        if edge:
            info['edge']=edge
            return skip('疑似跨阶')
    try:
        line=patrol.stripe(kw['initial_frame'])
        if angle>=32:
            adapter.check()
            turn=side*min(230,round(angle*3.1))
            patrol._cam(runtime.controller,turn,0)
            runtime.sleep(.16)
            if runtime.stopped:return 'stopped',0.
            if CFG['step'] and angle>=CFG['angle'] and line and -27<side*line[1]<85 and abs(line[2])<5 and fish.dist_to_player>=200:
                adapter.check()
                lake._hold_keys_pulse(adapter,('forward','right' if side>0 else 'left'),.068)
                stepped=True
                runtime.sleep(.16)
        if runtime.stopped:return 'stopped',0.
        info.update(turn=turn,step=stepped)
        x,y=predict_position(fish.cx,fish.cy,turn,stepped)
        frame=runtime.capture()
        found=match(kw['detect_fish'](frame),fish,x,y,110 if turn else 54)
        if not found:return skip('转向后丢失')
        runtime.sleep(.07)
        if runtime.stopped:return 'stopped',0.
        frame=runtime.capture()
        target=match(kw['detect_fish'](frame),found,found.cx,found.cy,40)
        if not target or target.cy>=410:return skip('鱼影不稳定')
        if target.dist_to_player<130 or (target.cy>375 and target.dist_to_player<155):return skip('落点过近')
        info['motion']=round(math.hypot(target.cx-found.cx,target.cy-found.cy),1)
        info.update(target_x=round(target.cx),target_y=round(target.cy),error=round(math.hypot(x-target.cx,y-target.cy),1))
        event('确认',**info)
        runtime.log(f'偏角 {angle}°  转镜 {turn}  '+('斜走校正' if stepped else '原地')+f'  鱼影移动 {info["motion"]}px')
        kw.update(initial_target=target,initial_frame=frame,water_mask=None)
        # Do not switch to unverified targets after a cancellation.
        kw['detect_fish_with_water']=lambda img,wm:[]
        return BASE_SCHOOL(runtime,adapter,patrol,**kw)
    finally:
        if turn and not runtime.stopped:
            adapter.check()
            patrol._cam(runtime.controller,-turn,0)
            runtime.sleep(.17)
        if not runtime.stopped:
            patrol.restore_heading(runtime)
            if (stepped or (line and abs(line[1])>48)) and not runtime.stopped:
                patrol.align(runtime,adapter,False,recovery=True)

class PondServo(vision._ReticleServo):
    """Estimate small correction response independently of the first camera pan."""

    def calibrate(self, ret, *, direct=False):
        sample = None if self._sample_consumed else self._history.motion_sample(ret)
        super().calibrate(ret, direct=direct)
        if direct or sample is None or ret.state != 'miss':
            return
        for axis, values in enumerate(GAINS):
            sent, measured = sample[axis], sample[axis+2]
            if abs(sent) < 60 or abs(measured) < 7 or sent*measured <= 0:
                continue
            ratio = abs(sent/measured)
            if 1.5 <= ratio <= 13:
                values.append(ratio)

    def approach_move(self, ret, aim_x, aim_y, dist, *, direct=False, center=False):
        move = super().approach_move(ret, aim_x, aim_y, dist, direct=direct, center=center)
        if direct or ret.state != 'miss' or dist < 35:
            return move
        out = list(move)
        for i, samples in enumerate(GAINS):
            if len(samples) < 3:
                continue
            ratio = median(samples)
            if median(abs(s-ratio) for s in samples) > ratio*.29:
                continue
            error = (aim_x-ret.cx, aim_y-ret.cy)[i]
            if abs(error) < 10:
                continue
            cap = min((395,245)[i],abs(move[i])*1.9)
            out[i] = round(max(-cap,min(cap,error*ratio*.72)))
        return tuple(out)


def aim(runtime, *args, **kwargs):
    target = kwargs.get('initial_target')
    detector = kwargs.get('fish_detector')
    begin = time.monotonic()
    if target and detector:
        # Don't switch ponds when the camera slides during the cast.
        last=target
        vx=vy=0.
        seen=begin
        def nearby(frame):
            nonlocal last,vx,vy,seen
            now=time.monotonic()
            dt=min(.25,now-seen)
            visible=shadows.scan(frame,tracking=True,expected=(last.cx+vx*dt,last.cy+vy*dt))
            best=match(visible,last,last.cx+vx*dt,last.cy+vy*dt,220 if now-begin<.75 else 126)
            if not best:return []
            if .025<now-seen<.32:
                vx=.5*vx+.5*max(-180,min(180,(best.cx-last.cx)/dt))
                vy=.5*vy+.5*max(-180,min(180,(best.cy-last.cy)/dt))
            last,seen=best,now
            return [best]

        kwargs['fish_detector'] = nearby
        if not target.is_gold:
            kwargs['timeout_s'] = min(kwargs.get('timeout_s',4.5),4.0)
    result = BASE_AIM(runtime,*args,**kwargs)
    elapsed = time.monotonic()-begin
    reason = result.cancel_reason or result.status
    if reason!='hit_cast':event(reason,seconds=round(elapsed,2))
    runtime.log(f'瞄准用时 {elapsed:.2f}s  {reason}')
    with open('aim.jsonl','a',encoding='utf8') as out:
        print(json.dumps(dict(time=time.strftime('%Y-%m-%d %H:%M:%S'),seconds=round(elapsed,3),
            outcome=reason, gain=[round(median(v),2) if v else None for v in GAINS])),file=out)
    return result


class FoodMonitor(lake.FoodVision):
    last = None
    def __init__(self, runtime):
        super().__init__(horizontal_scale_fn=lambda:runtime.capture_horizontal_scale)
        self.report = runtime.log
        self.reader = Reader()
        self.updated = 0

    def inspect(self, frame):
        state = super().inspect(frame)
        if state.hud_visible or state.low_stamina_toast:
            label = '体力不足' if state.low_stamina_toast else ('归零' if state.hunger_zero else '未检测到归零')
            if state.hud_visible:
                number = self.reader.read(frame)
                if number is not None and not state.low_stamina_toast:
                    label = str(number)
                label += ' · 快捷栏' + ('有食物' if state.food_configured else '未配置食物')
            if label != self.last or time.monotonic()-self.updated>24:
                self.report('饱食度  '+label)
                self.last = label
                self.updated = time.monotonic()
        return state


def install():
    fv.run_reel_loop=timed_reel
    lake.finish_cast_and_reel=finish
    lake.MAX_CHAINED_SCHOOL_CATCHES=1
    vision._ReticleServo = PondServo
    lake.aim_and_cast_reticle = aim
    lake._run_confirmed_school_session = school
    lake.is_ready_to_cast_inland = forward
    lake.FISH_CONFIRM_SETTLE_S = .09








