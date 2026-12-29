"""Compare direct Wasm with the C interpreter, both compiled for wasm32."""
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build import build_wasm, settings

core, processes = settings()
with tempfile.TemporaryDirectory() as directory:
    modules = [build_wasm(Path(directory), ref, (core, processes)) for ref in (True, False)]
    subprocess.run(["deno", "run", "-A", "wasm/check.mjs", *modules], check=True)
