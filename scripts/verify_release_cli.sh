#!/bin/sh
# Verify the documented public Linux wheel in an isolated CI workspace.
set -eu
cd "$(mktemp -d)"
wheel=pulse_asgi-0.1.0a5-cp312-cp312-manylinux_2_34_x86_64.whl
curl --retry 3 -fsSL "https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a5/$wheel" -o "$wheel"
echo "0add5ee91c2f466c62d269f7fa5fd9c28eec49ffa341cb060698a9e68c0282bc  $wheel" | sha256sum -c -
python -m venv env
. env/bin/activate
python -V
python -m pip install --quiet "./$wheel" starlette==1.11.2
python -m pip check
pulse-asgi --help > flags.txt
grep -e '--workers' -e '--limit' flags.txt
cat > main.py <<'PY'
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

async def hello(request):
    return JSONResponse({"hello": request.path_params["name"]})

app = Starlette(routes=[Route("/hello/{name}", hello)])
PY
probe() {
  pulse-asgi main:app --host 127.0.0.1 --port 8000 "$@" &
  pid=$!
  trap 'kill -INT "$pid" 2>/dev/null || true' EXIT
  curl -fsS --max-time 5 --retry 10 --retry-delay 1 --retry-connrefused http://127.0.0.1:8000/hello/world -o response.json
  test "$(cat response.json)" = '{"hello":"world"}'
  printf 'Verified %s response %s\n' "$*" "$(cat response.json)"
  kill -INT "$pid"
  wait "$pid"
  trap - EXIT
}
probe
probe --workers 2 --limit 128
