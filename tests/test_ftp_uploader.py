"""Tests for the lftp script: no value may end its command or start another.

scripts/smoke.sh runs a script with such values through a real lftp.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import ftp_uploader
from ftp_uploader import UploadError, _build_script, _quote


def _line(script: str, command: str) -> list[str]:
    return [line for line in script.splitlines() if line.startswith(command + " ")]


@pytest.mark.parametrize(
    ("value", "quoted"),
    [
        ("me@example.com", '"me@example.com"'),
        ("a b;!id|x&y#z", '"a b;!id|x&y#z"'),
        ('a"b', '"a\\"b"'),
        ("a\\b", '"a\\\\b"'),
        ('a\\"b', '"a\\\\\\"b"'),
    ],
)
def test_quote(value, quoted):
    assert _quote(value, "value") == quoted


@pytest.mark.parametrize("char", ["\n", "\r", "\0", "\t", "\x7f"])
def test_control_characters_are_refused(char):
    with pytest.raises(UploadError, match="uploader email contains a control character"):
        _build_script(Path("a.lha"), Path("a.readme"), f"me{char}!id", "localhost")


@pytest.mark.parametrize("host", ["", "-e", "--help"])
def test_bad_hosts_are_refused(host):
    with pytest.raises(UploadError, match="not a valid FTP host"):
        _build_script(Path("a.lha"), Path("a.readme"), "me@example.com", host)


def test_script_quotes_every_value():
    script = _build_script(Path("/d;1/a.lha"), Path('/d"2/a.readme'), "me;!id", "localhost:2121")
    assert _line(script, "open") == [
        'open --user anonymous --password "me;!id" "localhost:2121"',
    ]
    assert _line(script, "put") == ['put "/d;1/a.lha"', 'put "/d\\"2/a.readme"']


def test_relative_paths_become_absolute():
    """`-x.lha` must not be read as an option."""
    script = _build_script(Path("-x.lha"), Path("x.readme"), "me@example.com", "localhost")
    assert _line(script, "put")[0] == f'put "{Path.cwd() / "-x.lha"}"'


def test_refused_value_never_reaches_lftp(tmp_path, monkeypatch):
    upload = tmp_path / "a.lha"
    readme = tmp_path / "a.readme"
    upload.touch()
    readme.touch()
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("lftp was started"))
    with pytest.raises(UploadError):
        ftp_uploader.upload(upload, readme, "me@example.com\n!id")
