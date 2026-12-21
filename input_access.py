"""Read the elevation flag of the actual game window before sending input."""
import ctypes as c
from ctypes import wintypes as w
import os

k=c.WinDLL('kernel32',use_last_error=True)
a=c.WinDLL('advapi32',use_last_error=True)
u=c.WinDLL('user32',use_last_error=True)
k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
k.OpenProcess.restype=w.HANDLE
k.CloseHandle.argtypes=[w.HANDLE]
a.OpenProcessToken.argtypes=[w.HANDLE,w.DWORD,c.POINTER(w.HANDLE)]
a.GetTokenInformation.argtypes=[w.HANDLE,c.c_int,w.LPVOID,w.DWORD,c.POINTER(w.DWORD)]
u.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]

def elevated(pid):
    process=k.OpenProcess(0x1000,False,pid)
    if not process:return None
    token=w.HANDLE()
    try:
        if not a.OpenProcessToken(process,8,c.byref(token)):return None
        flag,size=w.DWORD(),w.DWORD()
        if a.GetTokenInformation(token,20,c.byref(flag),c.sizeof(flag),c.byref(size)):
            return bool(flag.value)
    finally:
        if token.value:k.CloseHandle(token)
        k.CloseHandle(process)

def permission(hwnd):
    if not hwnd:return 'missing'
    pid=w.DWORD()
    u.GetWindowThreadProcessId(hwnd,c.byref(pid))
    game=elevated(pid.value)
    own=elevated(os.getpid())
    if game is None or own is None:return 'unknown'
    return 'higher' if game and not own else 'ok'
