"""Compile the original Redcode corpora with the local Python binding."""
import hashlib
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]))
import Mars

folder=Path(sys.argv[1])
out=here.parent/"hill-run"/"inputs"
out.mkdir(exist_ok=True,parents=True)
for suite,entry in json.loads((here/"corpora.json").read_text()).items():
    if len(sys.argv)>2 and suite not in sys.argv[2:]: continue
    size,limit={"tinybm04":(800,20),"nanobm07":(80,5)}.get(suite,(8000,100))
    m=Mars.Mars(2,size,size*10,size,limit,limit)
    names=entry["warriors"]
    lines=[f"{size} {size*10} {size} {limit} {len(names)}"]
    for name in names:
        f=folder/suite/name
        if hashlib.sha256(f.read_bytes()).hexdigest()!=entry["input_sha256"][name]:
            raise ValueError(f"Different source {f}")
        w=m.parse_file(str(f))
        header=f"{len(w.instructions)} {w.startPos}"
        if suite=="psptop50":
            header+=f" {int(w.pin is not None)} {w.pin or 0}"
        lines.append(header)
        for ins in w.instructions:
            if suite!="psptop50" and ins.data[0]>=16:
                raise ValueError(f"Unexpected P-space in {f}")
            lines.append(" ".join(map(str,ins.data)))
    data=("\r\n".join(lines)+"\r\n").encode("ascii")
    sha=hashlib.sha256(data).hexdigest()
    print(suite,len(names),sha)
    if entry["assembled_sha256"]!=sha:
        raise ValueError("Assembled input differs")
    (out/(suite+".txt")).write_bytes(data)
