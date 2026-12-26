"""Immutable input and submission support. No access to any other study."""
from pathlib import Path
import hashlib,json,os,sys,zipfile,secrets,fcntl
ROOT=Path(__file__).resolve().parent
R=ROOT/'results'
F=('draft','final')
K=('plain','astra')
H=('head','shaped')
views={'portrait':(1024,12),'front':(1024,12),'side':(1024,12),'bust':(832,8),
       'profile':(720,6),'three':(960,8),'hands':(540,8),'rear':(832,6)}
headviews=('portrait','profile','bust')
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8')) if p.is_file() else default
def write(p,value):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.tmp'+str(os.getpid()))
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    tmp.replace(p)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def name(p):return p.relative_to(ROOT).as_posix()
def model(i,b):
    assert i in (*F,*H,'finish_step') and b in K
    return ROOT/'artist'/b/(i+'.blend')
def shot(i,b,v):return R/i/b/(v+'.png')
def seals(fn):
    for line in fn.read_text().splitlines():
        h,p=line.split('  ',1)
        assert sha(ROOT/p)==h,p
def check_inputs():
    seals(ROOT/'inputs.sha256')
    seals(ROOT/'protocol.sha256')
    for b in K:
        d=model('head',b).parent
        for f in ('studio.py','reference.png','render.sh'):
            assert sha(ROOT/'public'/f)==sha(d/f)
        brief=(d/'BRIEF.md').read_text()
        assert brief.startswith((ROOT/'public'/'COMMON.md').read_text())
        if b=='astra':
            with zipfile.ZipFile(ROOT/'tools'/'astra_modeler-0.1.0.zip') as z:
                for x in z.namelist():
                    if not x.endswith('/'):assert (d/'astra_modeler'/x).read_bytes()==z.read(x),x
def check_model(p):
    assert read(R/'frozen.json',{})[name(p)]==sha(p),name(p)
def check_frozen():
    check_inputs()
    for p,h in read(R/'frozen.json',{}).items():assert sha(ROOT/p)==h,p
def freeze(b,stage):
    with (ROOT/'work'/'write.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX)
        check_frozen()
        path=R/'frozen.json'
        data=read(path,{})
        required=['head','shaped','draft']+(['finish_step'] if b=='astra' else [])+['final']
        for i in required[:required.index(stage)+1]:
            p=model(i,b)
            assert p.stat().st_size>4096 and not p.is_symlink()
            data[name(p)]=sha(p)
        write(path,data)
        print('Frozen',b,stage,len(data),flush=True)
def key_for_review():
    path=ROOT/'work'/'order.json'
    if not path.exists():
        assert not (ROOT/'order.sha256').exists()
        write(path,list(K) if secrets.randbits(1) else list(reversed(K)))
        (ROOT/'order.sha256').write_text(sha(path)+'  work/order.json\n')
    seals(ROOT/'order.sha256')
    return read(path)
def check_renders(i,b):
    p=model(i,b)
    check_model(p)
    rec=read(shot(i,b,'portrait').parent/'renders.json')
    for v in (headviews if i in H else views):
        assert rec[v]['blend']==sha(p) and rec[v]['png']==sha(shot(i,b,v))
        assert rec[v]['camera']==sha(ROOT/'public'/'studio.py')
        assert [rec[v][k] for k in ['height','samples']]==list(views[v]) and rec[v]['seed']==124
if __name__=='__main__':
    op,*args=sys.argv[1:]
    if op=='blind':key_for_review()
    if op=='freeze':freeze(*args)
    if op=='check':
        check_frozen();print('Frozen scenes and original inputs intact.')
        if '--complete' in args:
            assert len(read(R/'frozen.json'))==9
            for i in (*H,*F):
                for b in K:check_renders(i,b)
            print('All 44 renders and 9 source stages checked.')
