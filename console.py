import sys,ctypes,os,subprocess,threading,time,webbrowser,json,tkinter as tk, socket
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from queue import SimpleQueue
import settings
import samples
import sandbox_relay as sandbox
from input_access import permission
trainer=None
trainlog=Path('stats/model/train.json')
collect=Path('collect.enabled')
settings_lock=threading.Lock()
u=ctypes.windll.user32
u.SetProcessDPIAware()
assets=Path(__file__).resolve().parent
base=assets
exe=assets/'python/python.exe'
if not exe.exists():raise SystemExit('独立版运行库不完整，请重新打开 Yuchang-Standalone.exe')
os.environ['MAAPETIT_ROOT']=str(base)
os.environ['MAAFW_BINARY_PATH']=str(base/'maafw')
url='http://127.0.0.1:18769'

q=SimpleQueue()
proc=None
flag=Path('stop.flag')
status='待机'
lines=[]
eat=Path('auto-eat.enabled')
desktop=Path('desktop.enabled')
watch=Path('watch.enabled')
def recent(name):
    path=Path(name)
    if not path.exists():return []
    with path.open('rb') as f:
        f.seek(max(0,os.fstat(f.fileno()).st_size-32768))
        rows=[]
        for line in f.readlines()[-100:]:
            try:rows.append(json.loads(line))
            except (ValueError,UnicodeError):pass
        return rows

def summary():
    fish=recent('fish.jsonl')
    aims=recent('aim.jsonl')[-20:]
    return dict(auto=eat.exists(),fish=fish,aims=aims,config=settings.read(),events=recent('decisions.jsonl')[-40:],
                hunger=next((s for s in reversed(lines) if '饱食度  ' in s),'暂无读数'),
                access=permission(u.FindWindowW(None,'星布谷地')),
                desktop=desktop.exists(),watch=watch.exists(),active=proc is not None)
class Web(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def respond(self,data,mime):
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.headers.get('Host')!=url[7:]:return self.send_error(403)
        if self.path.startswith('/sandbox/'):return sandbox.handle(self)
        if self.path=='/environment':return self.respond(json.dumps(dict(guest=sandbox.inside)).encode(),'application/json')
        if self.path=='/':self.respond((assets/'index.html').read_bytes(),'text/html;charset=utf-8')
        elif self.path=='/review':self.respond((assets/'review.html').read_bytes(),'text/html;charset=utf-8')
        elif self.path=='/labels':
            self.respond(json.dumps(samples.records()).encode(),'application/json')
        elif self.path=='/training':
            result=json.loads(trainlog.read_text('utf8'))['result'] if trainlog.exists() else '尚未训练人工审核版'
            self.respond(json.dumps(dict(result=result,active=trainer is not None and trainer.poll() is None,collect=collect.exists())).encode(),'application/json')
        elif self.path.startswith('/sample/'):
            try:self.respond(samples.path_for(self.path[8:]).with_suffix('.jpg').read_bytes(),'image/jpeg')
            except (ValueError,OSError):self.send_error(404)
        elif self.path=='/state':self.respond(json.dumps([status,lines]).encode(),'application/json')
        elif self.path=='/summary':self.respond(json.dumps(summary()).encode(),'application/json')
        elif self.path=='/export':
            self.respond(json.dumps(summary(),ensure_ascii=False,indent=2).encode(),'application/json;charset=utf-8')
        elif self.path.startswith('/preview?') and Path('preview.jpg').exists():self.respond(Path('preview.jpg').read_bytes(),'image/jpeg')
        else:self.send_error(404)
    def do_POST(self):
        global trainer
        if self.headers.get('Host')!=url[7:]:return self.send_error(403)
        if self.headers.get('Origin')!=url:return self.send_error(403)
        if self.path.startswith('/sandbox/'):return sandbox.handle(self)
        if self.path in ('/collect/on','/collect/off'):
            if self.path.endswith('/on'):collect.touch()
            else:collect.unlink(missing_ok=True)
            return self.respond(b'ok','text/plain')
        if self.path=='/review':
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=8192:raise ValueError
                data=json.loads(self.rfile.read(size))
                with settings_lock:row=samples.review(data)
            except (ValueError,KeyError,TypeError,OSError):return self.send_error(400)
            return self.respond(json.dumps(row).encode(),'application/json')
        if self.path=='/train':
            with settings_lock:
                if trainer is not None and trainer.poll() is None:return self.send_error(409)
                trainlog.unlink(missing_ok=True)
                with open('engine.log','ab') as out:
                    trainer=subprocess.Popen([exe,'-B','-X','utf8',str(assets/'samples.py'),'--train'],stdout=out,stderr=out,creationflags=subprocess.CREATE_NO_WINDOW)
            return self.respond(b'ok','text/plain')
        if self.headers.get('Origin')==url and self.path=='/settings':
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 1<=size<=512:raise ValueError
                config=settings.validate(json.loads(self.rfile.read(size)))
                with settings_lock:
                    tmp=settings.path.with_suffix('.tmp')
                    tmp.write_text(json.dumps(config),'utf8')
                    tmp.replace(settings.path)
            except ValueError:return self.send_error(400)
            except OSError:return self.send_error(500)
            return self.respond(b'ok','text/plain')
        if self.headers.get('Origin')==url and self.path in ('/watch/on','/watch/off'):
            if self.path.endswith('/on'):watch.touch()
            else:watch.unlink(missing_ok=True)
            return self.respond(b'ok','text/plain')
        if self.headers.get('Origin')==url and self.path in ('/desktop/on','/desktop/off'):
            if self.path.endswith('/on'):desktop.touch()
            else:desktop.unlink(missing_ok=True)
            return self.respond(b'ok','text/plain')
        if self.headers.get('Origin')==url and self.path in ('/food/on','/food/off'):
            if self.path=='/food/on':eat.touch()
            else:eat.unlink(missing_ok=True)
            return self.respond(b'ok','text/plain')
        if self.headers.get('Origin')!=url or self.path not in ['/walk','/fish','/stop','/probe','/inputtest']:return self.send_error(403)
        q.put(self.path[1:])
        self.respond(b'ok','text/plain')
class Shortcut(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if self.headers.get('Host','').lower() not in ('yuchang.com','yuchang.com:80') or self.path!='/':
            return self.send_error(404)
        self.send_response(302)
        self.send_header('Location',url+'/')
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Length','0')
        self.end_headers()
    do_HEAD=do_GET

class LocalServer(ThreadingHTTPServer):
    allow_reuse_address=False
    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

try:
    server=LocalServer(('127.0.0.1',18769),Web)
except OSError:
    webbrowser.open(url)
    raise SystemExit(0)
threading.Thread(target=server.serve_forever,daemon=True).start()
if sandbox.inside and sandbox.folder.is_dir():
    threading.Thread(target=sandbox.guest,daemon=True).start()
try:
    shortcut=LocalServer(('127.0.0.1',80),Shortcut)
    threading.Thread(target=shortcut.serve_forever,daemon=True).start()
except OSError as e:
    print('本机 80 端口不可用，请使用',url,e)
win=tk.Tk()
win.overrideredirect(True)
win.attributes('-topmost',True,'-transparentcolor','#010203')
label=tk.Label(win,bg='#010203',fg='#a3ffda',font=('Microsoft YaHei UI',14,'bold'),justify='left',anchor='sw',wraplength=820)
label.pack()
win.geometry('+40+'+str(int(win.winfo_screenheight()*.66)))
win.update()
handle=u.GetParent(win.winfo_id()) or win.winfo_id()
u.SetWindowLongW(handle,-20,u.GetWindowLongW(handle,-20)|0x80000|0x20|0x8000000|0x80)
keys=set()
def tick():
    global proc,status,lines,keys
    h=u.FindWindowW(None,'星布谷地')
    fg=h and u.GetForegroundWindow()==h
    down={k for k in [0x77,0x78,0x79] if u.GetAsyncKeyState(k)&32768}
    for k in down-keys:
        if k==0x78 or fg:q.put({0x77:'walk',0x78:'stop',0x79:'fish'}[k])
    keys=down
    if proc and proc.poll() is not None:
        status='已停止' if not proc.returncode else '启动或运行失败，请查看日志'
        if proc.returncode==1223:status='已取消 Windows 授权，未启动操作'
        proc=None
    while not q.empty():
        action=q.get()
        if action=='stop':
            flag.touch()
            if proc:status='停止中'
        elif not proc and h and 0x78 not in down:
            flag.unlink(missing_ok=True)
            Path('observing.flag').unlink(missing_ok=True)
            status={'walk':'仅往返','fish':'往返钓鱼','probe':'识别测试','inputtest':'定向输入测试'}[action]
            from desktops import current
            if action in ('walk','fish') and not sandbox.inside and permission(h)=='higher':
                status='游戏权限较高，请确认 Windows 授权后切回游戏'
                try:
                    proc=subprocess.Popen([os.environ['YUCHANG_EXE'],'--request-'+action],creationflags=subprocess.CREATE_NO_WINDOW)
                except (KeyError,OSError):status='无法启动授权，请使用新版独立版'
                continue
            if action in ('walk','fish') and not watch.exists() and (not desktop.exists() or current(h) is True):u.SetForegroundWindow(h)
            with open('engine.log','ab') as out:
                proc=subprocess.Popen([exe,'-B','-X','utf8',str(assets/'pond.py'),action],stdout=out,stderr=out,creationflags=subprocess.CREATE_NO_WINDOW)
        elif not h:status='找不到星布谷地'
    if Path('pond.log').exists():
        with open('pond.log','rb') as f:
            f.seek(max(0,os.fstat(f.fileno()).st_size-10000))
            lines=f.read().decode('utf8','ignore').strip().splitlines()[-50:]
    if proc and not flag.exists():
        if Path('observing.flag').exists():status='后台观察中 · 回到游戏后续跑'
        elif status.startswith('后台观察'):status='恢复运行'
    label.config(text=('渔场   '+status+'    F8 往返    F9 停止    F10 钓鱼\n'+'\n'.join(s[:60] for s in lines if 'InlandLakeFishingResult' not in s)[-250:]) if fg and proc else '')
    win.after(100,tick)
print('渔场控制台',url,'关闭前请先按 F9')
if not os.environ.get('YUCHANG_NO_BROWSER'):webbrowser.open(url)
tick()
try:win.mainloop()
finally:flag.touch()


