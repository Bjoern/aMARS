from pathlib import Path
import subprocess as sp, json, os, itertools, random, hashlib, sys
import argparse
parser=argparse.ArgumentParser(description="Compare exMARS and aMARS in one process")
parser.add_argument("corpus",type=Path,help="Directory containing the 59 .red files")
parser.add_argument("--smoke",action="store_true",help="Verify one pair without a timing claim")
mode=parser.add_mutually_exclusive_group()
mode.add_argument("--trace",action="store_true",help="Compare the C and assembly solo_trace APIs")
mode.add_argument("--sizes",action="store_true",help="Compare fixed 8000 vs runtime-sized assembly")
args=parser.parse_args()
folder=args.corpus.resolve()
project=Path(__file__).resolve().parents[1]
os.chdir(project)
sys.path.insert(0,str(project))
from handlers import generate
src=Path("vendor/exmars").resolve()
manifest=json.loads(Path("benchmarks/corpus.json").read_text())
names=list(manifest)
paths=[folder/name for name in names]
for name,path in zip(names,paths):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest[name]:
        raise ValueError(f"Corpus file differs from the measured input: {name}")
flags=["gcc","-O3","-std=gnu17","-fomit-frame-pointer","-DDUEL_CORE=8000","-DDUEL_PROCS=8000","-I",str(src)]
commands=[]
def run(*args):
    cmd=list(map(str,args))
    commands.append(cmd)
    sp.run(cmd,check=True)
generate()
out=Path('benchmarks/trace-run' if args.trace else 'benchmarks/sizes' if args.sizes else 'benchmarks/run')
if args.smoke: out=out/'smoke'
out.mkdir(parents=True,exist_ok=True)
if args.trace:
    # Time the actual shared library through its public export.
    import shutil
    run(sys.executable,'build.py','--library')
    shutil.copyfile('amars.dll',out/'amars.dll')
    run(*flags,'-Dmain=cli_main','-c',src/'pmars.c','-o',out/'front.o')
    run(*flags,'benchmarks/trace.c',out/'front.o',src/'match.c',
        src/'pspace.c',src/'sim.c','-o',out/'bench.exe')
    for budget in (500,5000,80000):
        print(f"Solo trace cycle limit {budget}",flush=True)
        sp.run([str((out/'bench.exe').resolve()),*paths,str(budget)],cwd=out,check=True)
    sys.exit(0)
loop=(src/'sim_loop.inc').read_text()
mark='    w = &(warTab[nwar-1]);'
assert loop.count(mark)==1
(out/'sim_loop.inc').write_text(loop.replace(mark,Path('bridge.inc').read_text()+mark))
(out/'sim.c').write_bytes((src/'sim.c').read_bytes())
run(*flags,'-Dmain=cli_main','-c',src/'pmars.c','-o',out/'front.o')
for tag,source in [('ex',src/'sim.c'),('asm',out/'sim.c')]:
    if args.sizes: source=out/'sim.c'
    extra=['-DRUNTIME_ONLY'] if args.sizes and tag=='asm' else []
    if tag=='asm' or args.sizes: extra.extend(['-DAMARS_TRACE','-DAMARS_PREPARED'])
    run(*flags,*extra,'-c',source,'-o',out/(tag+'.o'))
syms=sp.check_output(['nm','-g','--defined-only',out/'asm.o'],text=True)
rename=[line.split()[-1] for line in syms.splitlines() if line.split()[-2] in ('T','B','D','R')]
assert 'sim_mw' in rename
(out/'rename.txt').write_text(''.join(f'{s} asm_{s}\n' for s in rename))
run('objcopy',f'--redefine-syms={out}/rename.txt',out/'asm.o',out/'renamed.o')
bench=Path('benchmarks/bench.c')
run(*flags,'-DAMARS_PREPARED',bench,out/'front.o',src/'match.c',src/'pspace.c',out/'ex.o',out/'renamed.o','duel.S','runtime.S','melee.S','solo.S','-o',out/'bench.exe')
for tag in ['ex','asm']:
    refs=sp.check_output(['nm','-u',out/(tag+'.o')],text=True).split()
    assert ('solo' in refs)==(args.sizes or tag=='asm')
    assert ('duel' in refs)==(tag=='ex' if args.sizes else tag=='asm')
    assert ('runtime_duel' in refs)==(args.sizes or tag=='asm')
rng=random.Random(5900)
with (out/'pairs.txt').open('w') as f:
    for p in range(1 if args.smoke else 3):
        pairs=list(itertools.combinations(range(59),2))
        rng.shuffle(pairs)
        if args.smoke: pairs=pairs[:1]
        for a,b in pairs: print(p,a,b,(a+b+p)%2,file=f)
files=[*paths,*src.glob('*.h'),src/'sim.c',src/'match.c',src/'pmars.c',src/'pspace.c',src/'sim_loop.inc',Path('duel.S'),Path('runtime.S'),Path('melee.S'),Path('scheduler.inc'),Path('solo.S'),Path('solo_loop.inc'),Path('trace.inc'),Path('handlers.py'),Path('ops.inc'),Path('fast.inc'),Path('bridge.inc'),out/'bench.exe',Path('benchmarks/bench.c'),out/'pairs.txt']
(out/'inputs.json').write_text(json.dumps(dict(commands=commands,compiler=sp.check_output(['gcc','--version'],text=True),warriors=names,sha256={str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in files}),indent=2))
with (out/'pairs.txt').open() as f:
    sp.run([str((out/'bench.exe').resolve()),*paths],stdin=f,cwd=out,check=True)

if not args.smoke:
    sp.run([sys.executable,'benchmarks/analyze.py',out],check=True)
