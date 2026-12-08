import json, os, subprocess, sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def run(script, arg, payload, env=None):
    e = {**os.environ, **(env or {})}
    return subprocess.run([sys.executable, str(SCRIPTS / script), arg], input=payload, capture_output=True, text=True, env=e)


def test_cli_exit_codes():
    ok = run("jobhunt_gates.py", "lint", '{"text":"plain words"}')
    assert ok.returncode == 0 and json.loads(ok.stdout)["allow"] is True
    bad = run("jobhunt_gates.py", "lint", '{"text":"a — b"}')
    assert bad.returncode == 3
    invalid = run("jobhunt_gates.py", "lint", '{"nope":1}')
    assert invalid.returncode == 2
    unknown = run("jobhunt_gates.py", "nope", "{}")
    assert unknown.returncode == 2


def test_bootstrap_finds_pydantic_in_plugin_data(tmp_path, monkeypatch):
    from jobhunt import bootstrap
    site = tmp_path / "site"
    site.mkdir()
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    assert str(site) in bootstrap._candidates()


def test_missing_pydantic_fails_closed(tmp_path):
    shim = tmp_path / "block.py"
    shim.write_text(
        "import sys, runpy\n"
        "sys.modules['pydantic'] = None\n"
        f"sys.argv = ['x', 'lint']\n"
        f"runpy.run_path(r'{SCRIPTS / 'jobhunt_gates.py'}', run_name='__main__')\n"
    )
    r = subprocess.run([sys.executable, str(shim)], input='{"text":"x"}', capture_output=True, text=True)
    assert r.returncode == 2 and "pydantic is not installed" in r.stdout
