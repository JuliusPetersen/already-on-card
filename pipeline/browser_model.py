"""Runs public/model.js outside the browser, in Node or in macOS JavaScriptCore."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"


def run_script(code):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(code)
    out = subprocess.run([shutil.which("node") or JSC, f.name], capture_output=True, text=True, timeout=100)
    Path(f.name).unlink()
    if out.returncode:
        raise RuntimeError(out.stdout[-800:] + out.stderr[-800:])
    return json.loads(out.stdout)


def js(expression, **values):
    names = "".join(f"var {k} = {json.dumps(v)};\n" for k, v in values.items())
    return run_script((PUBLIC / "model.js").read_text() + names + (
        "var show = typeof print === 'undefined' ? console.log : print;\nshow(JSON.stringify(" + expression + "));"))
