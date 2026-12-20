import sys,os
from pathlib import Path
import tkinter as tk
import numpy as np
import cv2
sys.argv=['selftest','probe']
import pond,fishing
import minifish,samples
from maa.resource import Resource
from maapetit.paths import app_root

root=Path(__file__).resolve().parent
assert app_root()==root
if (root/'pilot.xml.gz').exists():
    pilot=cv2.ml.RTrees_load(str(root/'pilot.xml.gz'))
    assert pilot.isTrained() and pilot.getVarCount()==75
assert Path(sys.executable).resolve()==root/'python/python.exe'
assert all(Path(p).resolve().is_relative_to(root) for p in sys.path)
ui=tk.Tk()
ui.withdraw()
ui.update()
ui.destroy()
res=Resource()
assert res.post_bundle(str(root/'resource')).wait().succeeded
rod=pond.m.FishingVision(fullscreen=True,horizontal_scale_fn=lambda:1.)
assert rod.bite_ready and rod.rod_action_ready
fishing.install()
reader=fishing.Reader()
img=np.zeros((720,1280,3),dtype=np.uint8)
print('targets',pond.fast_fish(img))
assert pond.m.get_inland_segmenter().segment(img) is not None
assert fishing.FoodMonitor(type('Test',(),{'log':print,'capture_horizontal_scale':1.})()).ready
print('OK',root,sys.path)


