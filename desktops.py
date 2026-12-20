"""Windows virtual desktop membership. Only a confirmed switch permits suspension."""
import ctypes as c
import uuid

def current(hwnd):
    ole=c.windll.ole32
    hr=ole.CoInitializeEx(None,2)
    manager=c.c_void_p()
    def guid(value):
        return c.create_string_buffer(uuid.UUID(value).bytes_le)
    try:
        if ole.CoCreateInstance(guid("aa509086-5ca9-4c25-8f95-589d3c07b48a"),None,1,
                guid("a5cd92ff-29be-454c-8d04-d82879fb3f1b"),c.byref(manager))!=0:
            return None
        table=c.cast(manager,c.POINTER(c.POINTER(c.c_void_p))).contents
        try:
            query=c.WINFUNCTYPE(c.c_long,c.c_void_p,c.c_void_p,c.POINTER(c.c_int))(table[3])
            result=c.c_int()
            if query(manager,hwnd,c.byref(result))==0:
                return bool(result.value)
        finally:
            c.WINFUNCTYPE(c.c_ulong,c.c_void_p)(table[2])(manager)
    finally:
        if hr>=0:ole.CoUninitialize()

class ReturnGate:
    def __init__(self):
        self.since=None

    def ready(self,here,focused,now):
        if here is not True or not focused:
            self.since=None
            return False
        if self.since is None:self.since=now
        return now-self.since>=1.2
