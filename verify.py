"""Read-only video and controller regression checks. No game inputs."""
import sys
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent.resolve()))
sys.argv=['verify.py','probe']
import cv2 as cv
import pond
import fishing
from satiety import Reader

def sample(t):
    im=cv.imread(f'test-frames/{t}.jpg')
    return cv.resize(im,(1280,720))

class Tests(unittest.TestCase):
    def test_label_review(self):
        import tempfile,samples
        with tempfile.TemporaryDirectory(dir='stats') as tmp,patch.object(samples,'ROOT',Path(tmp)):
            key='vid1234abcd-000001'
            row=dict(key=key,source='vid1234abcd',boxes=[],original=[],revision=0,status='pending')
            samples.write(samples.path_for(key),row)
            with self.assertRaises(ValueError):samples.path_for('../pond')
            with self.assertRaises(ValueError):samples.review(dict(row,boxes=[[1278,0,10,10,0]]))
            saved=samples.review(dict(row,status='verified',boxes=[[11,12,55,40,0]]))
            self.assertEqual(saved['revision'],1)
            self.assertEqual(saved['original'],[])
            with self.assertRaises(ValueError):samples.review(row)
            with self.assertRaises(ValueError):samples.train()

    def test_proposals(self):
        import minifish
        im=sample('route3')
        data=list(minifish.candidates(im))
        self.assertLessEqual(len(data),60)
        self.assertTrue(any(abs(x-1044)<40 and abs(y-328)<40 for (x,y),_ in data))
        if Path('pilot.xml.gz').exists():
            model=cv.ml.RTrees_load('pilot.xml.gz')
            self.assertTrue(all(0<=score<=1 for score,_,_ in minifish.predict(model,im)))
    def test_dense_pond(self):
        for alpha in (1,.38,.23):
            frame=sample('route3')
            if alpha<1:
                frame=cv.GaussianBlur(cv.convertScaleAbs(frame,alpha=alpha,beta=7),(3,3),.7)
            hits=pond.fast_fish(frame)
            for x,y in [(486,311),(976,315),(1044,328)]:
                self.assertEqual(sum((f.cx-x)**2+(f.cy-y)**2<24**2 for f in hits),1)

    def test_window_motion(self):
        from windowcheck import shift
        import numpy as np
        a=sample('route3')
        (x,y),quality=shift(a,np.roll(a,18,axis=0))
        self.assertAlmostEqual(y,18,delta=1)
        self.assertGreater(quality,.2)

    def test_engine_focus_exit(self):
        with patch.object(pond,'managed',True), patch.object(pond,'cancelled',return_value=False), \
             patch.object(pond,'u') as win, patch.object(pond,'switched') as signal:
            signal.is_set.return_value=False
            win.GetForegroundWindow.return_value=pond.hw+1
            self.assertTrue(pond.lost_focus())
            win.GetForegroundWindow.return_value=pond.hw
            self.assertFalse(pond.lost_focus())
            signal.is_set.return_value=True
            with patch.object(pond,'cancelled',return_value=True):
                self.assertFalse(pond.lost_focus())

    def test_desktop_resume(self):
        from desktops import ReturnGate
        gate=ReturnGate()
        for here,focused,now in [(False,True,0),(True,True,1),(None,True,2),
                                 (True,True,3),(True,False,4),(True,True,5),(True,True,6)]:
            self.assertFalse(gate.ready(here,focused,now))
        self.assertTrue(gate.ready(True,True,6.3))

    def test_desktop_cancel(self):
        with patch.object(pond,'cancelled',return_value=True):
            with patch.object(pond,'Win32Controller') as ctl:
                self.assertFalse(pond.observe())
                ctl.assert_not_called()

    def test_turn(self):
        import numpy as np
        # Input-free test of heading lock. Vary the theoretical sensitivity.
        for half_turn in (960,1550,3000):
            total=[0]
            def cam(controller,dx,dy):
                total[0]+=dx
            def capture():
                frame=np.zeros((720,1280,3),dtype=np.uint8)
                a=np.pi*(1-total[0]/half_turn)
                end=(640+round(425*np.sin(a)),450-round(425*np.cos(a)))
                cv.line(frame,(640,450),end,(197,182,151),15)
                return frame
            runtime=SimpleNamespace(stopped=False,controller=None,capture=capture,sleep=lambda s:None)
            p=pond.Patrol(camera_move_fn=cam)
            with patch.object(pond,'log'), patch.object(pond.m,'_hold_keys_pulse'):
                self.assertTrue(p.face_route(runtime,None))
            self.assertLess(abs(total[0]-half_turn)/half_turn,.025)
            self.assertEqual(p.key,'forward')

    def test_food(self):
        from maapetit.agent.stamina.service import StaminaService,ToolIdlePolicy
        zero=sample(100)
        recovered=sample(20)
        class Replay:
            stopped=False
            horizontal_scale=1.
            capture_horizontal_scale=1.
            def __init__(self):
                self.keys=[]
            def log(self,*a,**k):pass
            def diagnostic(self,*a,**k):pass
            def capture(self):return recovered if self.keys else zero
            def sleep(self,seconds):pond.time.sleep(seconds)
            def press_key(self,key,**kwargs):
                self.keys.append(key)
                return True
            def ocr(self,**kwargs):return []
        policy=ToolIdlePolicy(is_idle=lambda im:True)
        for enabled in (False,True):
            r=Replay()
            service=StaminaService(r,fishing.FoodMonitor(r),auto_eat=enabled)
            service.ensure(recovered,policy=policy)
            self.assertEqual(r.keys,[])
            state=service.ensure(zero,policy=policy)
            self.assertEqual(r.keys,['food'] if enabled else [])
            if enabled:
                self.assertEqual(state.eats_added,1)
                service.ensure(zero,policy=policy)
                self.assertEqual(r.keys,['food'])

    def test_hud(self):
        reader=Reader()
        vision=pond.m.FoodVision()
        for t,n in [(20,13),(52,7),(80,3),(100,0)]:
            frame=sample(t)
            self.assertEqual(reader.read(frame),n)
            self.assertEqual(vision.inspect(frame).hunger_zero,n==0)
        self.assertFalse(vision.inspect(sample(42)).hud_visible)

    def test_seat(self):
        for file in Path('test-frames').glob('[0-9]*.jpg'):
            self.assertLess(pond.score(sample(int(file.stem))),.74)
        v=cv.VideoCapture(str(Path.home()/'Videos'/'2026-12-19 18-11-48.mp4'))
        if not v.isOpened():self.skipTest('original video unavailable')
        v.set(cv.CAP_PROP_POS_MSEC,4000)
        im=cv.resize(v.read()[1],(1280,720))
        self.assertGreater(pond.score(im),.76)
        v.release()

    def test_front(self):
        self.assertFalse(fishing.forward(SimpleNamespace(cy=501)))
        for t in [42,80,400]:
            targets=pond.fast_fish(sample(t))
            self.assertTrue(targets)
            self.assertTrue(all(f.cy<=418 for f in targets))
            self.assertTrue(any(fishing.forward(f) for f in targets))

    def test_terrace(self):
        from terrain import boundaries,barrier
        edges=boundaries(sample("route21"))
        self.assertIsNotNone(barrier(edges,SimpleNamespace(cx=299,cy=316)))
        self.assertIsNone(barrier(edges,SimpleNamespace(cx=299,cy=470)))
        self.assertIsNone(barrier([(300,0,246,480)],SimpleNamespace(cx=299,cy=180)))

    def test_pan_prediction(self):
        import math
        from statistics import median
        predict=fishing.predict_position
        self.assertEqual(predict(744,311,0,False),(744,311))
        for step in (True,False):
            x,y=predict(940,311,230,step)
            a,b=predict(340,311,-230,step)
            self.assertAlmostEqual(x+a,1280)
            self.assertAlmostEqual(y,b)
        # Independently observed stationary turns, in normalized screen pixels.
        samples=[(1022,338,230,959,272),(797,349,205,776,340),
                 (482,371,-226,526,343),(316,284,-208,366,258),
                 (784,357,205,754,344),(438,272,-167,481,245),
                 (818,274,158,770,261)]
        errors=[math.dist(predict(x,y,t,False),(a,b)) for x,y,t,a,b in samples]
        self.assertLess(median(errors),35)
        self.assertLess(max(errors),90)

    def test_stall_message(self):
        self.assertIn('白线不可见',pond.stall_message(None))
        self.assertIn('白线仍可见',pond.stall_message((163,17,0,635)))

    def test_tracking(self):
        def fish(x,area,gold=False):return SimpleNamespace(cx=x,cy=220,is_gold=gold,area_px=area)
        target=fish(300,960)
        next_fish=fish(321,920)
        self.assertIs(fishing.match([fish(315,990,True),fish(314,160),next_fish],target,314,220,40),next_fish)
        self.assertIsNone(fishing.match([fish(600,960)],target,314,220,40))

    def test_settings(self):
        import settings
        for opts in [dict(bite=7),dict(reel=61),dict(angle=90),dict(step=1),dict(bite=10.5)]:
            with self.assertRaises(ValueError):settings.validate(dict(settings.defaults,**opts))

    def test_reel_timeout(self):
        with patch.object(fishing,'BASE_REEL',return_value=SimpleNamespace(outcome='timeout')),patch.object(fishing,'event') as event:
            fishing.timed_reel(reel_timeout=25)
            event.assert_called_once_with('reel_timeout',seconds=25)

    def test_bite_timeout(self):
        from unittest.mock import Mock
        import inspect
        shared=inspect.getmodule(fishing.BASE_FINISH)
        confirm=inspect.getsource(fishing.BASE_FINISH).split('confirm = ')[1].split('(')[0].strip()
        runtime=Mock(stopped=False)
        with patch.object(shared,confirm,return_value=SimpleNamespace(frame=None)),patch.object(shared,'wait_for_bite',return_value=shared.BiteTimeout(None)) as wait,patch.object(shared._fv,'retract_cast_and_wait',return_value=False) as retract,patch.object(fishing,'event') as event:
            result=fishing.finish(runtime,Mock(),Mock(),Mock(),Mock(),policy=pond.m._INLAND_CAST_REEL_POLICY,
                bite_timeout=12,reel_timeout=25,cast_idx=1,record_harvest=False)
            self.assertEqual(wait.call_args.kwargs['bite_timeout'],12)
            self.assertEqual(result.cause,'bite_timeout')
            retract.assert_called_once()
            self.assertEqual(event.call_args.args[0],'bite_timeout')

    def test_invalid_scene(self):
        self.assertIsNone(pond.stripe(pond.np.zeros((720,1280,3),dtype='uint8')))

if __name__=='__main__':
    unittest.main(argv=[sys.argv[0]],verbosity=2)






