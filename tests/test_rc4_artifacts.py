"""Offline contract tests for rc-4 evidence regenerators (--check mode, zero LLM calls)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def _run_check(script_rel: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, str(ROOT / script_rel), "--check"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_cross_tool_mcp_check_passes() -> None:
    res = _run_check("scripts/app/verify_cross_tool_mcp.py")
    assert res.returncode == 0, res.stderr or res.stdout
    assert "PASSED" in res.stdout


def test_heldout_redteam_check_passes() -> None:
    res = _run_check("scripts/app/verify_heldout_redteam.py")
    assert res.returncode == 0, res.stderr or res.stdout
    assert "PASSED" in res.stdout


def test_token_benchmark_check_passes() -> None:
    artifact = ROOT / "docs" / "evidence" / "rc4-token-benchmark.json"
    if not artifact.is_file():
        import pytest

        pytest.skip("rc4-token-benchmark.json not yet generated")
    res = _run_check("scripts/app/run_token_benchmark.py")
    assert res.returncode == 0, res.stderr or res.stdout
    assert "PASSED" in res.stdout
