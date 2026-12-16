#!/bin/bash
set -eu
source ops/local.sh
python -m kk >"$KK_DB.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for i in {1..30}; do
  kill -0 "$pid"
  if curl -fs "http://127.0.0.1:$PORT/health"; then break; fi
  sleep 1
done
kill -0 "$pid"
python -m kk.admin enable-local
python -m kk.simulator
python - <<'PY'
import os,sqlite3,time
with sqlite3.connect(os.environ['KK_DB']) as db:
 for i in range(60):
  row=db.execute('SELECT status,file_id FROM latest').fetchone()
  if row==('sent','local-1'):print(row);break
  time.sleep(0.5)
 else:raise SystemExit('No delivery')
PY
