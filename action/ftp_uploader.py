"""Anonymous FTP upload via lftp.

Procedure: https://wiki.aminet.net/Uploading_instructions
"""

from __future__ import annotations

import subprocess
from pathlib import Path

DEFAULT_HOST = "main.aminet.net"
UPLOAD_DIR = "/new"


class UploadError(RuntimeError):
    pass


def _quote(value: str, what: str) -> str:
    """Quote `value` as one word of an lftp script.

    Unquoted, `;`, `|` and newlines would end the command, and `!` after that
    would start a shell. Inside double quotes only `"` and `\\` are special.
    Control characters are refused: a newline would still split the script.
    """
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise UploadError(f"{what} contains a control character")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _build_script(upload_file: Path, readme: Path, email: str, host: str) -> str:
    if not host or host.startswith("-"):
        raise UploadError(f"not a valid FTP host: {host!r}")
    return (
        "\n".join(
            [
                # Without this lftp goes on after an error and returns the status of
                # the last command, so a refused archive would look like a success.
                "set cmd:fail-exit true",
                "set ftp:passive-mode true",
                "set net:max-retries 3",
                "set net:reconnect-interval-base 5",
                "set net:timeout 30",
                f"open --user anonymous --password {_quote(email, 'uploader email')}"
                f" {_quote(host, 'ftp-host')}",
                f"cd {UPLOAD_DIR}",
                # Absolute, so that a path cannot look like an option or a URL.
                f"put {_quote(str(upload_file.absolute()), 'filename')}",
                f"put {_quote(str(readme.absolute()), 'readme')}",
                "bye",
            ]
        )
        + "\n"
    )


def upload(
    upload_file: Path,
    readme: Path,
    email: str,
    host: str = DEFAULT_HOST,
) -> None:
    """Upload `upload_file` and `readme` via anonymous FTP.

    The password (email address) is piped through stdin rather than placed on
    the command line so it doesn't appear in process listings.
    """
    for p in (upload_file, readme):
        if not p.is_file():
            raise UploadError(f"file does not exist: {p}")

    script = _build_script(upload_file, readme, email, host)

    try:
        result = subprocess.run(
            ["lftp"],
            input=script,
            capture_output=True,
            text=True,
            timeout=600,
        )
    except FileNotFoundError as e:
        raise UploadError("lftp is not installed in the container") from e
    except subprocess.TimeoutExpired as e:
        raise UploadError("lftp timed out after 600 seconds") from e

    if result.returncode != 0:
        # lftp tends to write errors to stderr; fall back to stdout.
        detail = (result.stderr or result.stdout or "").strip()
        raise UploadError(f"lftp exited with code {result.returncode}: {detail}")
