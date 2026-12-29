"""Run the exMARS persistent fighter suite with aMARS's extended -F range."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("exmars", type=Path, help="exMARS checkout with dist/wasm built including pMARS")
parser.add_argument("corpus", type=Path, help="benchmark collections, optionally nested under HILL32")
parser.add_argument("--python-module", type=Path, help="directory with the native exMARS Mars extension")
parser.add_argument("--unmodified", action="store_true", help="also enforce the older exMARS seed limit")
args = parser.parse_args()
root = args.exmars.resolve()

with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    for file in ("fighter-client.mjs", "amars.wasm"):
        shutil.copyfile(here / file, stage / file)
    for file in ("client.mjs", "exmars.mjs", "exmars.wasm", "pmars.mjs", "pmars.wasm"):
        shutil.copyfile(root / "dist/wasm" / file, stage / file)
    for name in ("nanobm07", "tinybm04", "psptop50", "94top50", "lp_koenigstuhl"):
        source = args.corpus / name
        if (source / "HILL32").is_dir():
            source /= "HILL32"
        target = stage / "corpus" / name
        target.mkdir(parents=True)
        for path in source.iterdir():
            if path.suffix.lower() == ".red":
                shutil.copyfile(path, target / path.name)
    env = dict(os.environ, EXMARS_FIGHTER_STRICT="1", EXMARS_CORPUS=str(stage / "corpus"), PYTHONUTF8="1")
    if args.python_module:
        env["EXMARS_PYTHON_MODULE_DIR"] = str(args.python_module.resolve())
    suite = root / "wasm/test-fighter.mjs"
    if not args.unmodified:
        # exMARS rejects 76 on Nano. pMARS accepts it and wraps the first
        # placement to 5. Keep the upstream checkout untouched.
        source = suite.read_text(encoding="utf-8")
        old = "assert.throws(() => f.fightMany([h, h], {rounds: 1, position: 76}), /position/);"
        if old in source:
            print("Updating one staged exMARS assertion for pMARS -F 76 on Nano", flush=True)
            new = """assert.deepEqual(f.fightMany([h, h], {rounds: 1, position: 76}),
                              f.fightMany([h, h], {rounds: 1, position: 5}));
    assert.throws(() => f.fightMany([h, h], {rounds: 1, position: 2 ** 30 + 1}), /position/);"""
            source = source.replace(old, new).replace("import.meta.url", repr(suite.as_uri()))
            suite = stage / "test-fighter.mjs"
            suite.write_text(source, encoding="utf-8")
    subprocess.run(["deno", "run", "-A", suite, stage], env=env, check=True)
