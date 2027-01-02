import json
import subprocess

import pytest

from mosaic.coaching.llm import LLMClient
from mosaic.config import ProviderProfile


def _client():
    return LLMClient(ProviderProfile(name="claude_code", model="sonnet"))


def _fake_run(stdout, stderr, rc=1):
    def run(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], rc, stdout=stdout, stderr=stderr)

    return run


def test_error_from_json_envelope_when_stderr_empty(monkeypatch):
    # What claude 2.1 prints when not logged in: rc 1, empty stderr.
    envelope = {"is_error": True, "result": "Not logged in · Please run /login"}
    monkeypatch.setattr(subprocess, "run", _fake_run(json.dumps(envelope), ""))
    with pytest.raises(RuntimeError, match="exited 1: Not logged in"):
        _client()._call_claude_code("sys", "prompt")


def test_stderr_still_wins(monkeypatch):
    monkeypatch.setattr(subprocess, "run", _fake_run("{}", "boom on stderr"))
    with pytest.raises(RuntimeError, match="exited 1: boom on stderr"):
        _client()._call_claude_code("sys", "prompt")


def test_non_json_stdout_is_shown(monkeypatch):
    monkeypatch.setattr(subprocess, "run", _fake_run("plain failure", ""))
    with pytest.raises(RuntimeError, match="exited 1: plain failure"):
        _client()._call_claude_code("sys", "prompt")


def test_no_output_at_all(monkeypatch):
    monkeypatch.setattr(subprocess, "run", _fake_run("", ""))
    with pytest.raises(RuntimeError, match=r"exited 1: \(no output\)"):
        _client()._call_claude_code("sys", "prompt")
