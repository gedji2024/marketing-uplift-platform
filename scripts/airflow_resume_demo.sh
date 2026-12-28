#!/usr/bin/env bash
# Full orchestrated run with one injected failure:
# `uplift` fails (both tries) -> run fails -> cause removed -> only failed/blocked tasks are cleared -> run finishes.
set -euo pipefail
source "$(dirname "$0")/airflow_env.sh"
cd "$MUP_ROOT"; mkdir -p runtime artifacts
RUN=resume_$(date +%s); WHEN=$(date -u +%Y-%m-%dT%H:%M:%S+00:00)
touch runtime/fail_uplift
airflow_up
airflow dags trigger $DAG -r $RUN -l "$WHEN" >/dev/null
FIRST=$(wait_run $RUN); airflow tasks states-for-dag-run $DAG $RUN -o json 2>/dev/null > runtime/before.txt
rm runtime/fail_uplift
airflow tasks clear $DAG -s "$WHEN" -e "$WHEN" --only-failed -y > runtime/clear.log 2>&1
SECOND=$(wait_run $RUN); airflow tasks states-for-dag-run $DAG $RUN -o json 2>/dev/null > runtime/after.txt
python3 scripts/resume_report.py "$FIRST" "$SECOND"
[ "$SECOND" = success ]
[ -z "${SCREENSHOT:-}" ] || .venvs/ml/bin/python scripts/screenshot.py $RUN || true
