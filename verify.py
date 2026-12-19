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

    def test_invalid_scene(self):
        self.assertIsNone(pond.stripe(pond.np.zeros((720,1280,3),dtype='uint8')))

if __name__=='__main__':
    unittest.main(argv=[sys.argv[0]],verbosity=2)


