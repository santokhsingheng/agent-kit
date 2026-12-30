import subprocess
import sys

import pytest

from agent_kit.cli import _scaffold, main


def test_scaffold_creates_a_working_agent(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = _scaffold("billing-helper", tmp_path)
    assert sorted(p.name for p in root.iterdir()) == [
        "README.md", "__init__.py", "agent.py", "evals", "test_billing_helper.py", "tools.py",
    ]
    # The generated tests must pass out of the box.
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(root)],
        cwd=tmp_path, capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_scaffold_rejects_bad_names(tmp_path):
    with pytest.raises(SystemExit):
        _scaffold("class", tmp_path)
    _scaffold("ok", tmp_path)
    with pytest.raises(SystemExit):
        _scaffold("ok", tmp_path)


def test_new_command(tmp_path, capsys):
    assert main(["new", "demo", "--dir", str(tmp_path)]) == 0
    assert (tmp_path / "demo" / "agent.py").exists()
