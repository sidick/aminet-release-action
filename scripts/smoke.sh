#!/usr/bin/env bash
# End-to-end FTP smoke test.
#
# Brings up an anonymous-write pyftpdlib on localhost, runs the action's
# entrypoint against it, and asserts that both files arrived in /new with
# LF-only line endings on the readme. Then makes the server refuse only the
# archive, and asserts that the action reports the failure. Last, uploads with
# values that lftp would run as commands if they were not quoted.
#
# Used by `make smoke` and by the ftp-smoke CI job — identical recipe in
# both places.
set -euo pipefail

PYTHON="${PYTHON:-.venv/bin/python}"
FTPROOT="${FTPROOT:-/tmp/aminet-smoke}"
FTPPORT="${FTPPORT:-2121}"

cleanup() {
  if [[ -n "${FTP_PID:-}" ]]; then
    kill "$FTP_PID" 2>/dev/null || true
    wait "$FTP_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

rm -rf "$FTPROOT"
mkdir -p "$FTPROOT/new"

"$PYTHON" -m pyftpdlib \
  --port "$FTPPORT" \
  --directory "$FTPROOT" \
  --write &
FTP_PID=$!

# Give pyftpdlib a beat to bind. Verified locally as enough.
sleep 1

SRC=tests/fixtures/smoke
EMAIL=ci@example.com

run_action() {
  env \
    "INPUT_FILENAME=${SRC}/test.lha" \
    "INPUT_README=${SRC}/test.readme" \
    "INPUT_CATEGORY=util/misc" \
    "INPUT_UPLOADER-EMAIL=${EMAIL}" \
    "INPUT_FTP-HOST=localhost:${FTPPORT}" \
    "$PYTHON" action/entrypoint.py
}

run_action

test -s "$FTPROOT/new/test.lha"
test -s "$FTPROOT/new/test.readme"

# Readme on the wire must be LF-only — uploader should normalise CRLF input.
if LC_ALL=C grep -lU $'\r' "$FTPROOT/new/test.readme" > /dev/null; then
  echo "uploaded readme contains CR — normalisation failed" >&2
  exit 1
fi

# A directory in the archive's place makes the server refuse just that file. The
# readme after it could still be stored, which must not hide the error.
rm "$FTPROOT/new/test.lha" "$FTPROOT/new/test.readme"
mkdir "$FTPROOT/new/test.lha"
status=0
run_action || status=$?
if [[ "$status" -ne 2 ]]; then
  echo "refused archive: expected exit code 2, got $status" >&2
  exit 1
fi
if [[ -e "$FTPROOT/new/test.readme" ]]; then
  echo "readme was uploaded without its archive" >&2
  exit 1
fi

# Neither the email nor a path may run a command. `!` starts a shell in lftp.
rmdir "$FTPROOT/new/test.lha"
SRC="$FTPROOT/a \"b\\ ;!touch \$FTPROOT_MARK; c"
EMAIL='ci@example.com;!touch $FTPROOT_MARK;"\'
export FTPROOT_MARK="$FTPROOT/ran-a-command"
mkdir "$SRC"
cp tests/fixtures/smoke/test.lha tests/fixtures/smoke/test.readme "$SRC/"
run_action
test -s "$FTPROOT/new/test.lha"
test -s "$FTPROOT/new/test.readme"
if [[ -e "$FTPROOT_MARK" ]]; then
  echo "lftp ran a command that was part of an input" >&2
  exit 1
fi

echo "smoke test OK"
