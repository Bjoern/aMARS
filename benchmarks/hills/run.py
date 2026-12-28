"""Single-core cross-engine comparison using canonical preassembled inputs."""
import argparse, hashlib, json, os, shutil, statistics, subprocess as sp, sys
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[1]
sys.path.insert(0,str(root))
import handlers

parser = argparse.ArgumentParser()
parser.add_argument("corpus",type=Path,help="Directory with prepared corpus files")
parser.add_argument("pmars",type=Path,help="pMARS source directory containing sim.c")
parser.add_argument("fmars",nargs="?",type=Path,help="Generated fMARS directory containing fm_sim.c")
mode=parser.add_mutually_exclusive_group()
mode.add_argument("--tiny", action="store_true",help="Run Tiny Benchmark 2004")
mode.add_argument("--pspace",action="store_true",help="Run the separate P-space corpus")
parser.add_argument("--historical",action="store_true",help="Reproduce the full-scan specialization experiment")
parser.add_argument("--resume",action="store_true",help="Continue using the same built binaries and inputs")
args=parser.parse_args()
if not args.pspace and not args.fmars:
    parser.error("Supply generated fMARS sources for non-P-space tests")
out=here.parent/"hill-run"
if not args.historical: out=out/"current"
if args.tiny: out=out/"tiny"
if args.pspace: out=out/"pspace"
out.mkdir(exist_ok=True,parents=True)
vendor=root/"vendor/exmars"
suites={"nano":(80,80,50,142),"standard":(8000,8000,59,8),"limited":(8000,8,59,8)}
corpora=json.loads((here/"corpora.json").read_text())
inputs={"94top50":"standard","nanobm07":"nano"}
variants={"generic":["-DRUNTIME_SIZE"],"core":["-DVARIABLE_PROCS"],
          "processes":["-DVARIABLE_CORE"],"fixed":[],"no_pspace":[]}
if args.tiny:
    suites={"tiny":(800,800,25,400)}
    inputs={"tinybm04":"tiny"}
if args.pspace:
    suites={"pspace":(8000,8000,53,8)}
    inputs={"psptop50":"pspace"}
    variants.pop("no_pspace")
if not args.historical:
    variants={key:variants[key] for key in ("generic","fixed")}
names=["pmars","exmars"]+([] if args.pspace else ["fmars"])+list(variants)
def cc(*items,cwd=out):
    extra=["-DHILL_PSPACE"] if args.pspace else []
    sp.run(["gcc",*extra,"-O3","-std=gnu17","-fomit-frame-pointer","-fno-strict-aliasing",*items],cwd=cwd,check=True)
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def build():
    for suite,dst in inputs.items():
        p=args.corpus/(suite+".txt")
        if digest(p)!=corpora[suite]["assembled_sha256"]:
            raise ValueError(f"Different corpus: {p}")
        shutil.copyfile(p,out/(dst+".txt"))
    if "standard" in suites:
        standard=(out/"standard.txt").read_text()
        assert standard.startswith("8000 80000 8000 100 59")
        (out/"limited.txt").write_text(standard.replace("8000 80000 8000 ","8000 80000 8 ",1))
    pm=args.pmars.resolve()
    text=(pm/"sim.c").read_text()
    old="warrior[1].position = separation + seed % positions;"
    assert text.count(old)==1
    (out/"positions.c").write_text("extern unsigned benchmark_position(unsigned);\n"+
        text.replace(old,"warrior[1].position = benchmark_position(round_num - 1);"))
    flags=["-DEXT94","-DPERMUTATE","-DRWLIMIT","-DSERVER","-I",pm]
    cc(*flags,"-Dmain=pmars_cli_main","-c",pm/"pmars.c","-o","pmars.o")
    cc(*flags,here/"pmars_adapter.c","pmars.o","positions.c",
       *[pm/(f+".c") for f in "asm eval disasm cdb pos clparse global token str_eng".split()],"-o","pmars.exe")
    if not args.pspace:
        fm=args.fmars.resolve()
        cc("-I",fm,here/"fmars_adapter.c",fm/"fmars.c",fm/"fm_sim.c",fm/"fm_asm.c","-o","fmars.exe")
    cc("-I",vendor,"-DEARLY=1","-c",here/"exhaust_adapter.c","-o","driver.o")
    cc("-I",vendor,"-c",vendor/"pspace.c","-o","pspace.o")
    cc("-I",vendor,"driver.o","pspace.o",vendor/"sim.c","-o","exmars.exe")
    prepared=[] if args.historical else ["-DAMARS_PREPARED"]
    # AMARS_ASSEMBLY selects the 8-byte cells of the assembly engines.
    cc("-I",vendor,"-DEARLY=1",*prepared,"-DAMARS_ASSEMBLY","-c",here/"exhaust_adapter.c","-o","amars_driver.o")
    shutil.copyfile(root/"duel.S",out/"duel.S")
    (out/"tuning").mkdir(exist_ok=True)
    shutil.copyfile(root/"tuning/profile.json",out/"tuning/profile.json")
    for restricted in (False,True):
        if restricted and "no_pspace" not in variants: break
        if restricted:
            handlers.ops=handlers.ops[:16]
        start=Path.cwd()
        try:
            os.chdir(out)
            handlers.generate()
        finally:
            os.chdir(start)
        if not restricted:
            # Use the same C object and a single assembly entry point for every
            # aMARS variant. Only the linked duel loop and dispatch tables vary.
            cc("-I",vendor,*prepared,"-DRUNTIME_ONLY","-DAMARS_ASSEMBLY","-I.","-I",root,"-c",vendor/"sim.c","-o","sim.o")
            cc("-c",root/"solo.S","-o","solo.o")
            cc("-c",root/"melee.S","-o","melee.o")
        for hill,(core,procs,_,_) in suites.items():
            for key,defines in variants.items():
                if restricted!=(key=="no_pspace"): continue
                cc("-Dduel=runtime_duel",f"-DDUEL_CORE={core}",f"-DDUEL_PROCS={procs}",
                   *(["-DEXPANDED_HANDLERS"] if not args.historical and (core <= 800 or args.pspace) else []),
                   *defines,"amars_driver.o","pspace.o","sim.o","duel.S","melee.o","solo.o","-o",hill+"-"+key+".exe")

def binary(hill,name):
    return out/((hill+"-" if name in variants else "")+name+".exe")
record=out/"runs.json"
if not args.resume:
    build()
    data={"compiler":sp.check_output(["gcc","--version"],text=True).splitlines()[0],
          "hashes":{binary(h,n).name:digest(binary(h,n)) for h in suites for n in names},"runs":[]}
else:
    data=json.loads(record.read_text())
for index in range(3):
    for hill,(_,_,n,rounds) in suites.items():
        order=[names,names[3:]+names[:3],names[::-1]][index]
        for engine in order:
            exe=binary(hill,engine)
            assert digest(exe)==data["hashes"][exe.name]
            if any((r["hill"],r["engine"],r["pass"])==(hill,engine,index) for r in data["runs"]):continue
            r=json.loads(sp.check_output([exe,out/(hill+".txt"),"1"]))
            assert len(r["scores"])==n*(n-1)//2 and r["rounds"]==rounds*len(r["scores"])
            assert all(sum(x)==rounds for x in r["scores"])
            ref=next((x for x in data["runs"] if x["hill"]==hill and x["engine"]=="pmars"),r)
            mismatches=sum(a!=b for a,b in zip(ref["scores"],r["scores"]))
            r.update(hill=hill,engine=engine,**{"pass":index},mismatches=mismatches)
            data["runs"].append(r)
            record.write_text(json.dumps(data))
            print(index+1,hill,engine,round(r["seconds"],5),mismatches,flush=True)
summary={}
for hill in suites:
    summary[hill]={}
    for engine in names:
        rows=[r for r in data["runs"] if r["hill"]==hill and r["engine"]==engine]
        times=[r["seconds"] for r in rows]
        mismatch=[r["mismatches"] for r in rows]
        summary[hill][engine]=dict(seconds=times,mismatches=mismatch,rounds=rows[0]["rounds"],
            median=statistics.median(times) if not any(mismatch) else None)
(out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
