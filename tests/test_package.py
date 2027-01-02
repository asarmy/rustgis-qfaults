"""Packaging downloads nothing unless asked, and runs only the reviewed registry script."""

import importlib.util
import io
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "package.py"


@pytest.fixture
def package(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("package_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "DIST", tmp_path)
    return module


def serve(package, monkeypatch, body: bytes) -> list[str]:
    asked = []

    def urlopen(url, timeout):
        asked.append(url)
        return io.BytesIO(body)

    monkeypatch.setattr(package.urllib.request, "urlopen", urlopen)
    return asked


def test_nothing_is_downloaded_unless_asked(package, monkeypatch):
    asked = serve(package, monkeypatch, b"")
    monkeypatch.setattr(sys, "argv", ["package.py"])
    assert package.main() == 0
    assert asked == []


def test_a_changed_script_is_not_run(package, monkeypatch, tmp_path):
    ran = tmp_path / "ran"
    changed = f"open({str(ran)!r}, 'w').close()".encode()
    (tmp_path / ".registry-build.py").write_bytes(changed)  # a saved copy is checked too
    serve(package, monkeypatch, changed)
    monkeypatch.setattr(sys, "argv", ["package.py", "--registry-check"])
    assert package.main() == 1
    assert not ran.exists()
    assert not list(tmp_path.glob("*.rgplugin"))
