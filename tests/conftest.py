"""Every pytest session ends by saying which Tesseract it ran on (D376).

`make validate` passes on any Tesseract with `por`; only the build pinned in
tools/tesseract5-linux-64.lock is the one the hosted workflow and the registered
pools use. The line and the gitignored receipt written here keep a local run on
another build from being read as a run on the pinned one. Nothing here changes
what a test does, selects or reports; a failure to write is printed, not raised.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pytest_terminal_summary(terminalreporter):
    try:
        spec = importlib.util.spec_from_file_location(
            "validation_environment_conftest", ROOT / "scripts" / "validation_environment.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        receipt = mod.write_receipt(mod.DEFAULT_OUT, context="pytest_session")
        terminalreporter.write_line(mod.one_line(receipt))
        terminalreporter.write_line(
            f"environment receipt: {mod.DEFAULT_OUT.relative_to(ROOT)} "
            "(gitignored; not validation evidence)")
    except Exception as e:  # noqa: BLE001 - reporting must never fail a session
        terminalreporter.write_line(f"tesseract environment: not recorded ({type(e).__name__}: {e})")
