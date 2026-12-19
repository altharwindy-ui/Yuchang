"""Local adjustments for the straight pond. Only imported by the running worker."""
import json
import time
from collections import deque
from pathlib import Path
from statistics import median

import maapetit.agent.coastal_vision as vision
import maapetit.agent.action.inland_lake_fishing as lake
from satiety import Reader

BASE_AIM = lake.aim_and_cast_reticle
BASE_SCHOOL = lake._run_confirmed_school_session
BASE_READY = lake.is_ready_to_cast_inland
GAINS = (deque(maxlen=12), deque(maxlen=12))

def forward(fish, *, water_mask=None):
    return fish.cy < 415 and BASE_READY(fish, water_mask=water_mask)


def school(runtime,adapter,patrol,**kw):
    """Turn towards a pond, reacquire after the camera change, restore travel yaw."""
    fish=kw['initial_target']
    dx=fish.cx-640
    if fish.cy>415:
        return 'continue',time.monotonic()+.18
    turn=0
    try:
        if abs(dx)>135 and fish.cy>232:
            turn=146 if dx>0 else -146
            patrol.stop_walk(adapter)
            adapter.check()
            runtime.log('转向'+('右' if turn>0 else '左')+'侧鱼塘，重新确认鱼影')
            patrol._cam(runtime.controller,turn,0)
            runtime.sleep(.16)
            if runtime.stopped:return 'stopped',0.
            frame=runtime.capture()
            # Screen y points down. A pan toward the fish moves it upward.
            x=fish.cx-(420-fish.cy)*.34*(1 if dx>0 else -1)
            y=fish.cy-abs(dx)*.26
            matches=[f for f in kw['detect_fish'](frame)
                     if f.cy<415 and (f.cx-640)*dx>0 and f.is_gold==fish.is_gold
                     and (f.cx-x)**2+(f.cy-y)**2<165**2]
            if not matches:
                runtime.log('转向后未确认原鱼影，继续前进')
                return 'continue',time.monotonic()+.24
            kw['initial_target']=min(matches,key=lambda f:(f.cx-x)**2+(f.cy-y)**2)
            kw['initial_frame']=frame
            kw['water_mask']=None
        return BASE_SCHOOL(runtime,adapter,patrol,**kw)
    finally:
        if turn and not runtime.stopped:
            adapter.check()
            patrol._cam(runtime.controller,-turn,0)
            runtime.sleep(.17)
        if not runtime.stopped:
            patrol.restore_heading(runtime)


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
        last = (target.cx, target.cy)
        def nearby(frame):
            nonlocal last
            visible = detector(frame)
            radius = 260 if time.monotonic()-begin < .85 else 165
            group = [f for f in visible if (f.cx-last[0])**2+(f.cy-last[1])**2 <= radius**2]
            if group:
                best = min(group,key=lambda f:(f.cx-last[0])**2+(f.cy-last[1])**2)
                last = best.cx, best.cy
            return group
        kwargs['fish_detector'] = nearby
        if not target.is_gold:
            kwargs['timeout_s'] = min(kwargs.get('timeout_s',4.5),3.3)
    result = BASE_AIM(runtime,*args,**kwargs)
    elapsed = time.monotonic()-begin
    reason = result.cancel_reason or result.status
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
    vision._ReticleServo = PondServo
    lake.aim_and_cast_reticle = aim
    lake._run_confirmed_school_session = school
    lake.is_ready_to_cast_inland = forward
    lake.FISH_CONFIRM_SETTLE_S = .09

