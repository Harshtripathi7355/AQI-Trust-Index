#!/usr/bin/env bash
# Everything downstream of gold/quality_flags, in dependency order, one job at a time.
# Spark jobs must not overlap: a second Spark process makes the first fail to spawn its
# Python worker. Usage: bash scripts/refresh_all.sh
set -u
cd "$(dirname "$0")/.."
export AIRTRUST_SPARK_MASTER="local[4]" AIRTRUST_DRIVER_MEMORY=6g
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1
PY=.venv/Scripts/python

step () {                      # step <name> <command...>
  local name="$1"; shift
  echo "=== $name ==="
  rm -rf /d/tmp/airtrust/blockmgr-* 2>/dev/null
  if timeout 10800 "$@" > "data/refresh_${name}.log" 2>&1; then
    tail -n 14 "data/refresh_${name}.log" | grep -vE "WARN|log level|cannot find the path"
    echo "$name ok"
  else
    echo "$name FAILED (exit $?) - see data/refresh_${name}.log"
    tail -n 20 "data/refresh_${name}.log"
    return 1
  fi
  sleep 15
}

step trust       $PY -m jobs.build_trust      || exit 1
step aqi_compare $PY -m jobs.aqi_compare      || exit 1
step maintain    $PY -m jobs.maintain_lake    || exit 1
step export      $PY -m jobs.export_serve     || exit 1
step aqi_sanity  $PY scripts/aqi_sanity.py    || exit 1
step key_numbers $PY scripts/key_numbers.py   || exit 1
step figures     $PY scripts/make_readme_figure.py || exit 1
step findings_fig $PY scripts/findings_figures.py  || exit 1
step event_check $PY scripts/event_check.py   || exit 1
echo "REFRESH COMPLETE"
