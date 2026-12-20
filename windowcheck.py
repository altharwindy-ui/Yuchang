"""Bounded same-desktop input check. Never activates a window or moves the system cursor."""
import ctypes as ct
from ctypes.wintypes import RECT
import time
import cv2 as cv
import numpy as np
from desktops import current
from maa.controller import Win32Controller
from maa.define import MaaWin32InputMethodEnum as Input

def shift(before,after):
    def edges(frame):
        gray=cv.cvtColor(frame[110:610,180:1100],cv.COLOR_BGR2GRAY)
        return cv.Laplacian(gray,cv.CV_32F)
    return cv.phaseCorrelate(edges(before),edges(after))

def probe(hwnd,log,cancelled,stripe):
    u=ct.windll.user32
    foreground=u.GetForegroundWindow()
    def safe():
        return (not cancelled() and foreground and foreground!=hwnd
                and u.GetForegroundWindow()==foreground and not u.IsIconic(hwnd)
                and current(hwnd) is True)
    if not safe():return log('需要游戏在同桌面后台，保持窗口展开')
    ctl=Win32Controller(hwnd,mouse_method=Input.SendMessage,keyboard_method=Input.SendMessage)
    ctl.set_screenshot_target_short_side(720)
    if not ctl.post_connection().wait().succeeded:return log('后台连接失败')
    def grab():
        if safe() and ctl.post_screencap().wait().succeeded:
            im=ctl.cached_image
            if im is not None and im.shape[:2]==(720,1280):return im.copy()
    a=grab()
    time.sleep(.3)
    b=grab()
    if a is None or b is None or np.array_equal(a,b):return log('截图无变化或焦点改变，取消测试')
    line=stripe(b)
    (x,y),quality=shift(a,b)
    if not line or abs(line[1])>40 or abs(line[2])>6 or max(abs(x),abs(y))>3 or quality<.2:
        return log('请在平直白线上居中站稳后再测试')
    def send(msg,w,l):
        return u.SendMessageTimeoutW(hwnd,msg,w,l,2,100,None)
    if not safe():return
    scan=u.MapVirtualKeyW(87,0)<<16
    try:
        if not send(0x100,87,scan|1):return log('定向按键未送达')
        time.sleep(.16)
    finally:
        send(0x101,87,scan|0xc0000001)
    time.sleep(.35)
    c=grab()
    if c is None:return log('测试中止')
    (x,y),quality=shift(b,c)
    log(f'后台 W  画面纵移 {y:.1f}px  相关度 {quality:.2f}')
    r=RECT()
    if not u.GetClientRect(hwnd,ct.byref(r)) or r.right<400:return
    def move(steps):
        for i in steps:
            if not safe() or not send(0x200,0,((r.bottom//2)<<16)|(r.right//2+i*8)):return False
            time.sleep(.018)
        return True
    if not move(range(11)):return log('转镜测试中止')
    time.sleep(.25)
    d=grab()
    if d is None:return
    before,after=stripe(c),stripe(d)
    if not move(range(9,-1,-1)):return log('镜头回正中止')
    if not before or not after:return log('白线不可见，转镜结果未知')
    angle=abs(before[2]-after[2])
    log(f'定向转镜  白线角度变化 {angle:.1f}°')
    log('检测到移动和转镜响应，仍需验证抛竿' if quality>.2 and y>5 and angle>2 else '未确认后台移动及转镜，不启用自动输入')
