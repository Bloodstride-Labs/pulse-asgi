#!/bin/sh
set -eu
artifact="$(realpath "$1")"
tmp="$(mktemp -d "$PWD/.clean.XXXXXX")"
trap 'rm -rf -- "$tmp"' EXIT
python -m venv "$tmp/env"
"$tmp/env/bin/python" -m pip install "$artifact" fastapi==0.168.5
mkdir "$tmp/test"
cp bench/apps.py "$tmp/test/fixture.py"
(
cd "$tmp/test"
"$tmp/env/bin/python" -m pip check
"$tmp/env/bin/pulse-asgi" fixture:fast --port 18427 &
worker=$!
trap 'kill "$worker" 2>/dev/null || true' EXIT
for attempt in $(seq 1 100); do
  kill -0 "$worker"
  if result=$(curl -fs --max-time 2 http://127.0.0.1:18427/json); then
    test "$result" = '{"service":"pulse","ok":true}'
    kill -TERM "$worker"
    wait "$worker"
    trap - EXIT
    echo "Clean install and request passed for $artifact"
    exit 0
  fi
  sleep .1
done
exit 1
)
