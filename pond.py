import os, sys, time, ctypes, json, threading, traceback
# Use platform's registry fallback when WMI is unresponsive on Windows.
if sys.platform=='win32':
    import platform
    def _no_wmi(*args,**kwargs):
        raise OSError('WMI unavailable')
    platform._wmi_query=_no_wmi
from pathlib import Path

import cv2 as cv
import numpy as np
sys.stdout.reconfigure(encoding='utf-8',line_buffering=True)
root=Path(os.environ['MAAFW_BINARY_PATH']).parent
from maa.controller import Win32Controller
from maa.resource import Resource
from maa.tasker import Tasker
import maapetit.agent.action.inland_lake_fishing as m

from maa.library import Library
Library.open(root/'maafw',agent_server=False)
u=ctypes.windll.user32
u.SetProcessDPIAware()
hw=u.FindWindowW(None,'星布谷地')
mode=sys.argv[1]
limit=float(sys.argv[2]) if len(sys.argv)>2 else 0
stop=threading.Event()
switched=threading.Event()
watch=Path('watch.enabled').exists()
managed=mode in ('walk','fish') and (watch or Path('desktop.enabled').exists())
def cancelled():
    return (not u.IsWindow(hw) or u.FindWindowW(None,'星布谷地')!=hw or
            u.GetAsyncKeyState(0x78)&32768 or Path('stop.flag').exists() or
            (limit and time.monotonic()-start>limit))
auto_eat=Path('auto-eat.enabled').is_file()
def log(s,**kw):
    if str(s).startswith(('瞄准[','首段复测','纠偏校准','首段校准','甩狙跳过学习')):
        return
    if str(s).startswith('鱼塘自动钓鱼已启动'):
        s='往返钓鱼已启动  端点校准 · 快速甩竿 · 全部鱼影 · 自动进食'+('开启' if auto_eat else '关闭')
    if getattr(log,'stalled',False) and str(s).startswith('看不到脚下的白线'):return
    if str(s).startswith('连续停滞，白线仍可见'):log.stalled=True
    if getattr(log,'stalled',False) and str(s).startswith('鱼塘自动钓鱼已完成'):s=str(s).replace('丢失白线','移动停滞')
    line=time.strftime('%H:%M:%S ')+str(s)
    print(line)
    with open('pond.log','a',encoding='utf8') as out: print(line,file=out)

template=cv.resize(cv.imdecode(np.frombuffer(Path(__file__).with_name('sit.png').read_bytes(),np.uint8),0),(49,27),interpolation=cv.INTER_AREA)
def score(im):
    roi=cv.cvtColor(im[365:512,835:1020],cv.COLOR_BGR2GRAY)
    return max(cv.minMaxLoc(cv.matchTemplate(roi,cv.resize(template,None,fx=k,fy=k),cv.TM_CCOEFF_NORMED))[1] for k in (.9,1,1.1))

class Context:
    def __init__(self):
        self.tasker=Tasker()
        self.resource=Resource()
        ctl=Win32Controller(hw)
        ctl.set_screenshot_target_short_side(720)
        if not ctl.post_connection().wait().succeeded: raise RuntimeError('连接游戏失败')
        if not self.resource.post_bundle(str(root/'resource')).wait().succeeded: raise RuntimeError('资源加载失败')
        if not self.tasker.bind(self.resource,ctl): raise RuntimeError('绑定失败')
    def get_node_data(self,name):
        return self.resource.get_node_data(name) or {}
    def run_recognition(self,name,image,override=None,**kw):
        data=self.get_node_data(name)
        rec=data.get('recognition',{})
        typ=rec.get('type','OCR') if isinstance(rec,dict) else rec
        param=rec.get('param',{}).copy() if isinstance(rec,dict) else {}
        param.update((override or {}).get(name,{}))
        import maa.pipeline as pipe
        obj=getattr(pipe,'J'+typ)
        detail=self.tasker.post_recognition(typ,obj(**{k:v for k,v in param.items() if k in obj.__dataclass_fields__}),image).wait().get()
        return detail.nodes[-1].recognition if detail and detail.nodes else None

class Runtime(m.Runtime):
    log=staticmethod(log)
    @property
    def stopped(self):
        if cancelled():
            stop.set()
        elif u.GetForegroundWindow()!=hw:
            switched.set()
            stop.set()
        return stop.is_set()
    def capture(self,**kw):
        im=super().capture(**kw)
        if im is not None and time.monotonic()-self.last>.45:
            self.last=time.monotonic()
            if mode in ('fish','walk'):
                from samples import collect
                collect(im)
            if hasattr(self,'monitor'):
                self.monitor.inspect(im)
            cv.imwrite('next.jpg',cv.resize(im,(640,360)))
            try: os.replace('next.jpg','preview.jpg')
            except PermissionError: pass
        return im
    last=0
    def ocr(self,**kw):
        hits=super().ocr(**kw)
        text=' '.join(h.text for h in hits if h.score>=.65 and not any(c.isdigit() for c in h.text))
        if text and text!=getattr(self,'previous',''):
            log('识别  '+text[:90])
            self.previous=text
        return hits

from shadows import scan as fast_fish

def route(im):
    return m.LineContour2DPlan(found=True,at_dead_end=False,reach_px=400.)

class Journal(m.FishingSessionTracker):
    def try_detect_account(self,*a,**kw):return False
    def record_catch(self,fish_name,**kw):
        name=fish_name or '未识别'
        log('上鱼  '+name+'  '+str(kw.get('rarity') or ''))
        with open('fish.jsonl','a',encoding='utf8') as f:
            print(json.dumps(dict(time=time.strftime('%Y-%m-%d %H:%M:%S'),name=name,**kw),default=str,ensure_ascii=False),file=f)
        return super().record_catch(fish_name,**kw)

def stripe(im):
    # Find long narrow bright strips. Project each to the player's foot level.
    g=im[:,:,1]
    edges=cv.Canny(g,42,90)
    lines=cv.HoughLinesP(edges,1,np.pi/360,44,minLineLength=74,maxLineGap=16)
    best=None
    if lines is None:return None
    for x,y,X,Y in lines[:,0].astype(float):
        if abs(Y-y)<max(72,abs(X-x)*.9):continue
        slope=(X-x)/(Y-y)
        foot=x+slope*(450-y)
        if abs(foot-640)>166:continue
        yy=np.linspace(y,Y,32).astype(int)
        xx=np.rint(x+(yy-y)*slope).astype(int)
        if xx.min()<45 or xx.max()>1234:continue
        for sign in (-1,1):
            center=xx+sign*8
            col=im[yy,center].astype(float)
            bright=(col[:,0]>115)&(col[:,1]>85)&(col[:,2]>43)
            delta=col[:,1]-np.maximum(g[yy,xx-sign*6],g[yy,xx+sign*28])
            hits=np.count_nonzero(bright&(delta>19))
            if hits<16:continue
            rank=abs(Y-y)*hits/32-.4*abs(foot-640)
            if rank<55:continue
            if best is None or rank>best[0]:best=(rank,foot+sign*8-640,-np.degrees(np.arctan(slope)),(Y+y)/2)
    return best

def stall_message(line):
    if line is None:return '连续停滞且白线不可见，停止'
    return f'连续停滞，白线仍可见，横偏 {line[1]:.0f}px，角度 {line[2]:.1f}°。请检查角色能否手动移动'

class Patrol(m._ContinuousLinePatrol):
    stripe=staticmethod(stripe)
    turns=gap=clear=last_log=locked_ticks=0
    locked=False
    key='forward'
    held=None
    next_sprint=0
    reference=None
    recoveries=0
    def stop_walk(self,adapter):
        if self.held:
            self.leg+=time.monotonic()-self.started
            self.started=None
            m.release_binding(adapter,self.held)
            self.held=None
            self.reference=None
        self.walking=False

    leg=0
    started=None
    def align(self,runtime,adapter,initial,recovery=False):
        shifts=0
        pulse=.105
        previous=None
        aligned=False
        for i in range(34 if initial else 10):
            if runtime.stopped:return None
            im=runtime.capture()
            line=stripe(im)
            if not line:
                if aligned:
                    if initial:
                        self.locked=score(im)>.75
                        if self.locked and y>450:self.key='backward'
                    return im
                if not initial:
                    log('端点白线不可见，沿原方向返回')
                    return im
                dx=106
            else:
                _,offset,angle,y=line
                if not initial and abs(angle)>(38 if recovery else 25):return im
                aligned=abs(angle)<1.1
                if abs(offset)>29 and abs(angle)<5 and shifts<3:
                    if previous is not None:
                        if previous*offset<0:pulse=max(.017,pulse*.5)
                        elif abs(previous-offset)<10:pulse=min(.11,pulse+.03)
                    previous=offset
                    log(f'校准横移 {offset:.0f}px  {pulse:.3f}s')
                    m._hold_keys_pulse(adapter,('right' if offset>0 else 'left',),pulse)
                    shifts+=1
                    runtime.sleep(.18)
                    continue
                if abs(angle)<.8:
                    if initial:
                        self.locked=score(im)>.75
                        if self.locked and y>450:self.key='backward'
                    log(f'白线校准  横偏 {offset:.0f}px  角度 {angle:.2f}°')
                    return im
                dx=int(np.clip(round(angle*5),-130,130))
            self._cam(runtime.controller,dx,0)
            runtime.sleep(.115)
        return None if initial else im

    def restore_heading(self,runtime):
        # Only after an actual cast or side scan. Do not follow gaps while walking.
        for _ in range(4):
            if runtime.stopped:return
            line=stripe(runtime.capture())
            if line is None or abs(line[2])<.8 or abs(line[2])>39:return
            self._cam(runtime.controller,int(np.clip(round(line[2]*5),-145,145)),0)
            runtime.sleep(.12)

    def face_route(self,runtime,adapter):
        self.stop_walk(adapter)
        self.key='forward'
        # The far segment must extend above the player. A vertical stripe
        # behind the sofa-facing player is not a valid lock.
        begin=time.monotonic()
        self._turn_in_pieces(runtime,960)
        runtime.sleep(.17)
        step=240
        for i in range(20):
            if runtime.stopped:return False
            if i:
                self._cam(runtime.controller,step,0)
                runtime.sleep(.105)
            line=stripe(runtime.capture())
            # Switch to short increments for a narrow or partially occluded stripe.
            if i>=8 or (line and line[3]<350):
                step=115
            if line and line[3]<350 and abs(line[2])<36:
                im=self.align(runtime,adapter,False,recovery=True)
                if im is None:return False
                check=stripe(im)
                if check and abs(check[2])<4 and (check[3]<390 or
                        (abs(line[2])<36 and check[3]<450 and abs(check[2])<1.2)):
                    log(f'转向完成  用时 {time.monotonic()-begin:.2f}s  前方白线 {check[2]:.1f}°')
                    return True
        log('未找到朝前延伸的白线，停止')
        return False

    def startup(self,runtime,adapter,**kw):
        light=self.refresh_lighting()
        m.pitch_to_top_down(runtime,adapter,camera_move_fn=self._cam)
        im=self.align(runtime,adapter,True)
        if im is None:
            log('无法校准，请站到有白线的路段')
            return False,'no_line',None,light
        if self.locked and self.key=='backward':
            if not self.face_route(runtime,adapter):return False,'no_line',None,light
            im=runtime.capture()
        return True,'',im,light
    def step(self,runtime,adapter,frame,plan,**kw):
        s=score(frame)
        if self.locked:
            self.clear=self.clear+1 if s<.59 else 0
            self.locked_ticks+=1
            if self.clear>=3:
                self.locked=False
                log('已离开沙发范围')
            elif self.locked_ticks>18:
                self.stop_walk(adapter)
                log('未离开沙发，停止')
                return 'line_lost',0.
        elif s>.76:
            self.stop_walk(adapter)
            runtime.sleep(.06)
            if runtime.stopped or score(runtime.capture())<.74:return 'pivoted',0.
            self.turns+=1
            self.key='forward'
            self.locked=True
            self.clear=self.locked_ticks=self.gap=0
            log(f'确认「坐下」  折返 {self.turns}  '+self.key)
            self.previous_legs=getattr(self,'previous_legs',0.)+self.leg
            self.leg=0
            if not self.face_route(runtime,adapter):return 'line_lost',0.
            self.next_sprint=0
            self.recoveries=0
        elapsed=self.leg+(time.monotonic()-self.started if self.started is not None else 0)
        # Compare scenery only. No line tracking during normal travel.
        if self.walking and not self.locked:
            scene=cv.resize(frame[115:600,325:955,1],(48,36),interpolation=cv.INTER_AREA)
            scene[14:30,19:29]=0
            if self.reference is None or cv.absdiff(scene,self.reference).mean()>6:
                self.reference=scene
                self.changed=time.monotonic()
            elif time.monotonic()-self.changed>1.15:
                self.stop_walk(adapter)
                self.recoveries+=1
                if self.recoveries>2:
                    log(stall_message(stripe(frame)))
                    return 'line_lost',0.
                log('画面停滞，退半步重新居中')
                m._hold_keys_pulse(adapter,('backward' if self.key=='forward' else 'forward',),.19)
                runtime.sleep(.15)
                self.align(runtime,adapter,False,recovery=True)
                return 'pivoted',0.
        if elapsed>25:
            self.stop_walk(adapter)
            log('单程超过 25 秒未检测到沙发，停止')
            return 'line_lost',0.
        if time.monotonic()-self.last_log>1:
            self.last_log=time.monotonic()
            key='W' if self.key=='forward' else 'S'
            log(f'直行 {key}  本程 {elapsed:.1f}s  坐下 {s:.2f}  折返 {self.turns}')

        adapter.check()
        if self.held and not self.walking:
            self.stop_walk(adapter)
        if not self.held:
            self.started=time.monotonic()
            self.held=adapter.bindings.get(self.key)
            adapter._down(self.held)
            self.walking=True
        if not self.locked and time.monotonic()>self.next_sprint:
            self.sync_sprint(runtime,adapter,frame,time.monotonic(),want=True)
            self.next_sprint=time.monotonic()+2.2
        delay=.036 if mode=='walk' else .018
        adapter.wait(delay,restore=False)
        self.walk_seconds=elapsed+getattr(self,'previous_legs',0.)+delay
        return 'moved',26.

def main(resume=False):
    global start
    if not hw: raise RuntimeError('找不到星布谷地窗口')
    if not resume:u.SetForegroundWindow(hw)
    time.sleep(.1)
    if mode!='probe':
        for _ in range(60):
            if u.GetForegroundWindow()==hw or Path('stop.flag').exists():break
            time.sleep(.1)
    if mode!="probe" and u.GetForegroundWindow()!=hw: raise RuntimeError('请切回游戏后启动')
    if not resume:start=time.monotonic()
    if resume and cancelled():return
    ctx=Context()
    r=Runtime(ctx)
    r.display_profile=m.DisplayProfile.FULLSCREEN
    a=r._foreground_input()
    try:
        im=r.capture()
        log(f'已连接 {im.shape} 坐下 {score(im):.2f}')
        if mode=='probe':
            sys.path.insert(0,str(Path(__file__).resolve().parent))
            from fishing import FoodMonitor
            FoodMonitor(r).inspect(im)
            log(fast_fish(im))
            return
        if mode=='walk':
            p=Patrol(plan_fn=route)
            try:
                ok,reason,_,_=p.startup(r,a,align_camera=True)
                if not ok: log(reason);return
                while not r.stopped:
                    im=r.capture()
                    plan=None
                    if r.stopped:break
                    state,_=p.step(r,a,im,plan,now=time.monotonic(),align_camera=True,loop_at_end=True,has_fish_candidate=False,enable_sprint=False)
                    if state in ('line_lost','route_end','corner_needs_camera'):break
            finally:p.close(a)
        elif mode=='fish':
            sys.path.insert(0,str(Path(__file__).resolve().parent))
            import fishing
            rod=m.FishingVision(fullscreen=True,horizontal_scale_fn=lambda:r.capture_horizontal_scale)
            if rod.rod_action_ready and m.is_cast_line_active(rod,im):
                r.sleep(.13)
                if m.is_cast_line_active(rod,r.capture()):
                    log('启动时检测到未收回的鱼线，先收竿')
                    if not m.retract_cast_and_wait(r,a,rod):
                        log('收竿状态未确认，停止')
                        return
                    r.sleep(.25)
                    im=r.capture()
            fishing.install()
            monitor=fishing.FoodMonitor(r)
            if not monitor.ready:
                raise RuntimeError('饱食度模板缺失，请检查 MaaPetit 安装')
            r.monitor=monitor
            monitor.inspect(im)
            m._ContinuousLinePatrol=Patrol
            m._emit_inland_telemetry=lambda *a,**k:None
            m.submit_aim_samples=lambda *a,**k:None
            m.CoastalSampleCollector.submit=lambda *a,**k:None
            m.CoastalSampleCollector.maybe_capture_lighting_shift=lambda *a,**k:None
            log(m.run_inland_lake_fishing(r,a,dict(bite_timeout=fishing.CFG["bite"],reel_timeout=fishing.CFG["reel"],auto_eat=auto_eat,enable_sprint=True,cast_strategy='flick_cast',record_harvest=True,approach_shore=False),food_vision=monitor,fish_detector_fn=fast_fish,plan_line_fn=route,stats_tracker=Journal('inland_lake',root=Path.cwd()/'stats')))
    finally:
        a.release()
        log('已释放按键')
def observe(starting=False):
    from desktops import current,ReturnGate
    from maa.define import MaaWin32InputMethodEnum as Input
    if not starting and not watch:
        for _ in range(35):
            if cancelled():return False
            if current(hw) is False:break
            time.sleep(.1)
        else:
            log('未确认切换虚拟桌面，保持停止')
            return False
    if cancelled():return False
    marker=Path('observing.flag')
    marker.touch()
    try:
        log('托管等待游戏前台，仅观察鱼影' if starting else '游戏失去焦点，暂停输入，仅观察鱼影')
        c=Win32Controller(hw,mouse_method=Input.PostMessage,keyboard_method=Input.PostMessage)
        c.set_screenshot_target_short_side(720)
        connected=c.post_connection().wait().succeeded
        gate=ReturnGate()
        last=None
        changed=due=0
        previous=''
        while not cancelled():
            now=time.monotonic()
            if gate.ready(current(hw),u.GetForegroundWindow()==hw and not u.IsIconic(hw),now):
                log('游戏已回到前台，重新校准')
                return True
            if now>=due:
                due=now+2
                msg='后台截图不可用'
                if u.IsIconic(hw):
                    msg='已最小化，等待还原窗口'
                elif connected and c.post_screencap().wait().succeeded:
                    im=c.cached_image
                    if im is not None and im.shape[:2]==(720,1280) and im.std()>5:
                        small=cv.resize(im,(640,360))
                        if not np.array_equal(last,small):changed=now
                        last=small
                        if now-changed<6:
                            from samples import collect
                            collect(im)
                            msg=f'后台观察  鱼影 {len(fast_fish(im))}'
                            cv.imwrite('next.jpg',small)
                            try:os.replace('next.jpg','preview.jpg')
                            except PermissionError:pass
                        else:msg='后台画面已冻结'
                if msg!=previous:log(msg)
                previous=msg
            time.sleep(.2)
    finally:marker.unlink(missing_ok=True)

def lost_focus():
    # The fishing engine can finish on its own focus check before Runtime.stopped.
    return managed and not cancelled() and (switched.is_set() or u.GetForegroundWindow()!=hw)

def run():
    global start
    if hw and mode in ('walk','fish'):
        from input_access import permission
        if permission(hw)=='higher':
            raise RuntimeError('游戏权限高于操作进程，已停止输入。请重新授权或用普通权限打开游戏。')
        if Path('stop.flag').exists():return
        log('输入权限检查完成，等待游戏前台')
        if limit or (not managed and u.GetForegroundWindow()!=hw):u.SetForegroundWindow(hw)
    if mode=='inputtest':
        from windowcheck import probe
        start=time.monotonic()
        probe(hw,log,cancelled,stripe)
        return
    resume=False
    if managed:
        from desktops import current
        if current(hw) is not True or u.GetForegroundWindow()!=hw:
            start=time.monotonic()
            if not observe(starting=True) or cancelled():return
            resume=True
    while True:
        try:main(resume)
        except m.NavigationError:
            if not lost_focus():raise
        if not lost_focus() or not observe() or cancelled():return
        stop.clear()
        switched.clear()
        log.stalled=False
        resume=True

if __name__=='__main__':
    try:run()
    except m.NavigationError as exc:
        if stop.is_set(): log('已停止')
        else: log(str(exc));sys.exit(1)
    except Exception:log(traceback.format_exc());sys.exit(1)






























