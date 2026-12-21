"""Build the self-contained Windows payload. Inputs are read only."""
import ast,sys,zipfile
from pathlib import Path

base,tk,out=map(Path,sys.argv[1:4])
site=Path('python/Lib/site-packages')
modules=base/site
files={}
def add(src,dest):
    if not src.is_file():raise FileNotFoundError(src)
    files[Path(dest).as_posix()]=src
for name in ('sandbox_relay.py','sandbox-start.cmd','input_access.py'):
    add(Path(name),name)
def tree(root,rel,where=None):
    path=root/rel
    if not path.is_dir():raise FileNotFoundError(path)
    for f in path.rglob('*'):
        if not f.is_file() or f.suffix in ('.pyc','.pyo','.whl','.lib','.pdb') or '__pycache__' in f.parts:continue
        if f.name.startswith('opencv_videoio_ffmpeg') or 'tests' in f.parts or 'demos' in f.parts:continue
        add(f,Path(where or rel)/f.relative_to(path))

# Include static and lazy imports in the fishing dependency graph, plus parents.
def collect(name):
    if name.split('.')[0]!='maapetit':return
    p=Path(*name.split('.'))
    if (modules/p).is_dir():
        package=name
        p=p/'__init__.py'
    else:
        package=name.rpartition('.')[0]
        p=p.with_suffix('.py')
    if (site/p).as_posix() in files or not (modules/p).is_file():return
    add(modules/p,site/p)
    if '.' in name:collect(name.rpartition('.')[0])
    for node in ast.walk(ast.parse((modules/p).read_text('utf-8-sig'))):
        if isinstance(node,ast.Import):
            for alias in node.names:collect(alias.name)
        if isinstance(node,ast.ImportFrom):
            mod=node.module or ''
            if node.level:
                prefix=package.split('.')[:len(package.split('.'))-node.level+1]
                mod='.'.join(prefix+([mod] if mod else []))
            collect(mod)
            for alias in node.names:collect(mod+'.'+alias.name)
for m in ('agent.action.inland_lake_fishing','agent.coastal_vision','agent.fishing_vision','agent.stamina.service'):
    collect('maapetit.'+m)
print('MaaPetit Python files',len(files))
for name in 'console.py index.html pond.py fishing.py settings.py terrain.py satiety.py desktops.py shadows.py windowcheck.py minifish.py samples.py review.html digits.npz sit.png selftest.py'.split():
    add(Path(name),name)
if Path('pilot.xml.gz').exists():add(Path('pilot.xml.gz'),'pilot.xml.gz')
for name in 'LICENSE THIRD_PARTY_NOTICES.md'.split():add(base/name,name)
for f in (base/'licenses').glob('*'):
    if f.is_file():add(f,f.relative_to(base))
for f in (base/'python').iterdir():
    if f.suffix.lower() in ('.dll','.pyd','.zip','.txt') or f.name=='python.exe':add(f,f.relative_to(base))
for f in modules.iterdir():
    if f.name in ('cv2','maa','numpy','numpy.libs','strenum') or f.name.endswith('.dist-info'):
        tree(base,site/f.name)
for f in (base/'maafw').glob('*.dll'):
    if f.name.startswith(('MaaAdb','MaaGamepad','MaaRecord','MaaReplay','ViGEm')):continue
    add(f,f.relative_to(base))
for d in ('ocr','fish','inland','coastal'):tree(base,'resource/model/'+d)
for d in ('fishing','exploration','dialogue','game','nav','ui'):tree(base,'resource/image/'+d)
add(base/'resource/image/empty.png','resource/image/empty.png')
tree(base,'resource/pipeline')
for name in ('_tkinter.pyd','zlib1.dll','tcl86t.dll','tk86t.dll'):add(tk/'DLLs'/name,'python/'+name)
for name in ('vcruntime140.dll','vcruntime140_1.dll','msvcp140.dll','msvcp140_1.dll','concrt140.dll'):
    add(Path(sys.argv[4])/name,'python/'+name)
tree(tk,'Lib/tkinter','python/Lib/tkinter')
for name in ('tcl8','tcl8.6','tk8.6'):tree(tk,'tcl/'+name)
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
    for dest,src in sorted(files.items()):z.write(src,dest)

    z.writestr('python/python312._pth','python312.zip\n.\nLib\nLib/site-packages\n..\n')
    z.writestr('NOTICE.txt','Yuchang standalone build. Includes selected MaaPetit source modules (AGPL-3.0-only) from https://github.com/architect9331/MaaPetit and MaaFramework. See LICENSE, THIRD_PARTY_NOTICES.md, licenses/ and dependency notices. The desktop client and account data are excluded.\n')
print(len(files),'files,',out.stat().st_size,'bytes compressed')




