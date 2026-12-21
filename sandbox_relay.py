"""Local-only relay for a single Windows Sandbox session."""
import json, os, re, sys, time, secrets, threading, http.client
from pathlib import Path


import shutil, subprocess, uuid, html
assets=Path(__file__).resolve().parent
root=Path.cwd()
stats=root/'stats'
marker=stats/'sandbox-session.json'
inside=os.environ.get('YUCHANG_GUEST')=='1'
busy=threading.Lock()
message=''
launching=False
connected=False
def saved():
    try:
        conf=json.loads(marker.read_text('utf8'))
        uuid.UUID(conf['id'])
        if re.fullmatch('exchange-[a-f0-9]{4,32}',conf['folder']):return conf
    except (OSError,ValueError,KeyError,TypeError):pass
    return {}

def current():
    name=saved().get('folder')
    return stats/name if name else None
folder=Path(r'C:\PondExchange') if inside else current()
addr='127.0.0.1'
port=18769
origin=f'http://{addr}:{port}'
actions=set('/'+x for x in 'walk fish probe stop inputtest collect/on collect/off review train settings food/on food/off watch/on watch/off desktop/on desktop/off'.split())

def allowed(method,path):
    if method=='POST': return path in actions
    return method=='GET' and (path in ('/state','/summary','/export','/labels','/training') or re.fullmatch(r'/preview\?[\w=.-]*|/sample/[\w.-]+',path))

lock=threading.Lock()
def write_packet(name,key,body):
    packet=key+len(body).to_bytes(4,'little')+body
    for _ in range(10):
        try:
            if inside:
                with (folder/name).open('wb') as f:f.write(packet)
            else:
                tmp=stats/(secrets.token_hex(16)+'.tmp')
                try:
                    tmp.write_bytes(packet)
                    tmp.replace(folder/name)
                finally:tmp.unlink(missing_ok=True)
            return
        except OSError: time.sleep(.01)
    raise IOError(name)

def read_packet(name):
    try:
        if (folder/name).is_symlink():return None,None
        with (folder/name).open('rb') as f:
            header=f.read(20)
            if len(header)!=20:return None,None
            n=int.from_bytes(header[16:],'little')
            if n>16000016:return None,None
            body=f.read(n)
            if len(body)==n:return header[:16],body
    except OSError:pass
    return None,None

def guest():
    last=None
    while True:
        time.sleep(.035)
        key,content=read_packet('request.bin')
        if key is None or key==last:continue
        last=key
        try:
            meta,body=content.split(b'\n',1)
            m,path,deadline=json.loads(meta)
            if time.time()>deadline or not allowed(m,path) or len(body)>8192:continue
            conn=http.client.HTTPConnection(addr,port,timeout=3)
            try:
                conn.request(m,path,body,{'Origin':origin})
                res=conn.getresponse()
                payload=str(res.status).encode()+b'\n'+res.read(16000000)
            finally:conn.close()
            write_packet('reply.bin',key,payload)
        except Exception:continue

def exchange(method,path,body,timeout=4):
    with lock:
        if folder is None or not folder.is_dir():return b'503',b''
        deadline=time.time()+timeout
        key=secrets.token_bytes(16)
        write_packet('request.bin',key,json.dumps([method,path,deadline]).encode()+b'\n'+body)
        while time.time()<deadline:
            time.sleep(.02)
            answer,data=read_packet('reply.bin')
            if answer==key:
                write_packet('reply.bin',key,b'')
                return data.split(b'\n',1) if b'\n' in data else (b'502',b'')
        return b'504',b''



def config(kit,game,shared):
    maps=''
    for src,dest,ro in [(kit,'YuchangKit','true'),(game,'PondGame','true'),(shared,'PondExchange','false')]:
        maps+=f'<MappedFolder><HostFolder>{html.escape(str(src))}</HostFolder><SandboxFolder>C:\\{dest}</SandboxFolder><ReadOnly>{ro}</ReadOnly></MappedFolder>'
    return ('<Configuration><VGpu>Enable</VGpu><MemoryInMB>8192</MemoryInMB>'
            '<Networking>Enable</Networking><ClipboardRedirection>Disable</ClipboardRedirection>'
            '<AudioInput>Disable</AudioInput><MappedFolders>'+maps+
            r'</MappedFolders><LogonCommand><Command>cmd.exe /d /c C:\YuchangKit\sandbox-start.cmd</Command></LogonCommand></Configuration>')

def game_dir():
    path=root/'Yuchang.wsb'
    if path.exists():
        raw=path.read_text('utf-8-sig')
        for value in re.findall(r'<HostFolder>([^<]+)</HostFolder>',raw):
            game=Path(html.unescape(value))
            if game.drive and len(game.drive)==2 and (game/'PetitPlanet.exe').is_file():return game
    for drive in 'ECDFG':
        game=Path(drive+':/miHoYo Launcher/games/PetitPlanet Game')
        if (game/'PetitPlanet.exe').is_file():return game
    raise ValueError('找不到游戏，请用 prepare-sandbox.ps1 指定游戏目录。')

def cli():
    apps=Path(os.environ['LOCALAPPDATA'])/'Microsoft/WindowsApps'
    cmd=apps/'wsb.exe'
    if not cmd.exists():raise ValueError('请先安装并启用 Windows 沙盒及 wsb 命令行。')
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    pkg=subprocess.check_output([ps,'-NoProfile','-NonInteractive','-Command','(Get-AppxPackage MicrosoftWindows.WindowsSandbox).InstallLocation'],creationflags=subprocess.CREATE_NO_WINDOW,timeout=25).decode('mbcs').strip()
    env=dict(os.environ,PATH=str(apps)+';'+pkg+';'+os.environ['PATH'])
    def run(*args,window=False):
        call=[str(cmd),*args,'--raw']
        if window:
            return subprocess.Popen(call,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stderr=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
        result=subprocess.run(call,env=env,creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,timeout=100)
        if result.returncode:raise ValueError('Windows 沙盒命令失败，请检查系统组件和虚拟化。')
        return result.stdout.decode('utf-8-sig')
    return run

def online():
    try:return exchange('GET','/summary',b'',1.4)[0]==b'200'
    except OSError:return False

def launch():
    global folder,message,launching,connected
    try:
        message='正在检查已有会话…'
        if online():
            connected=True
            message='已连接现有沙盒'
            return
        run=cli()
        ids={str(uuid.UUID(i['Id'])) for i in json.loads(run('list'))['WindowsSandboxEnvironments']}
        sid=saved().get('id')
        if sid not in ids:
            game=game_dir()
            message='正在准备独立版与专用交换目录…'
            stats.mkdir(exist_ok=True)
            sid=str(uuid.uuid4())
            kit=stats/('kit-'+assets.name)
            kit.mkdir(exist_ok=True)
            if kit.is_symlink() or kit.is_junction() or any(f.name not in ('Yuchang.exe','sandbox-start.cmd') or f.is_symlink() or not f.is_file() for f in kit.iterdir()):
                raise ValueError('沙盒启动目录含额外文件，已取消映射。')
            shutil.copyfile(os.environ['YUCHANG_EXE'],kit/'Yuchang.exe')
            shutil.copyfile(assets/'sandbox-start.cmd',kit/'sandbox-start.cmd')
            shared=stats/('exchange-'+sid.replace('-',''))
            shared.mkdir()
            xml=config(kit,game,shared)
            tmp=marker.with_suffix('.tmp')
            tmp.write_text(json.dumps(dict(id=sid,folder=shared.name)),'utf8')
            tmp.replace(marker)
            folder=shared
            message='正在启动 Windows 沙盒…'
            run('start','--id',sid,'-c',xml)
        message='正在连接沙盒桌面，等待控制台自测…'
        run('connect','--id',sid,window=True)
        for i in range(50):
            if online():
                connected=True
                message='沙盒已连接'
                return
            time.sleep(1)
        message='未收到控制台响应，请检查沙盒窗口后重连。'
    except ValueError as e:message=str(e) if type(e)==ValueError else '未能读取沙盒列表，请检查 wsb 版本。'
    except Exception as e:message='启动失败，请检查 Windows 沙盒和游戏目录。'+type(e).__name__
    finally:launching=False

def handle(web):
    global launching,connected,message
    p=web.path
    post=web.command=='POST'
    if inside:return web.send_error(403)
    if p=='/sandbox/start' and post:
        with busy:
            if not launching:
                launching=True
                threading.Thread(target=launch,daemon=True).start()
        return web.respond(b'ok','text/plain')
    if p=='/sandbox/status' and not post:
        return web.respond(json.dumps(dict(busy=launching,note=message,configured=folder is not None)).encode(),'application/json')
    path=p[len('/sandbox'):]
    if not post and path in ('/','/review'):
        return web.respond((assets/('index.html' if path=='/' else 'review.html')).read_bytes(),'text/html;charset=utf-8')
    if not allowed(web.command,path):return web.send_error(404)
    try:n=int(web.headers.get('Content-Length','0'))
    except ValueError:return web.send_error(400)
    if n<0 or n>8192:return web.send_error(413)
    try:code,data=exchange(web.command,path,web.rfile.read(n),4 if post or connected else 1.2)
    except OSError:code,data=b'503',b''
    if path=='/summary':
        connected=code==b'200'
        if not connected and message in ('沙盒已连接','已连接现有沙盒'):message=''
    if code!=b'200':return web.send_error(int(code) if code in (b'400',b'403',b'404',b'409') else 503)
    web.respond(data,'image/jpeg' if path.startswith(('/preview','/sample/')) else 'application/json')
