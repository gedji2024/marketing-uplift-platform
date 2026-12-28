#!/usr/bin/env bash
# Everything from an empty folder: tools, data, models, tests, comparison with the reference numbers.
#   ./run_all.sh               orchestrated by Airflow, with one injected failure and a resume
#   ./run_all.sh --no-airflow  same steps, plain shell
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=src PYTHONWARNINGS=ignore
PY=.venvs/ml/bin/python
./setup.sh
if [ "${1:-}" = "--no-airflow" ]; then
  $PY -m mup.ingest; ./dbt.sh build; ./dbt.sh docs generate
  for m in ab_test propensity uplift stream.experiment drift report; do echo "== $m"; $PY -m mup.$m; done
else
  scripts/airflow_resume_demo.sh
fi
$PY -m pytest -q
$PY scripts/compare_runs.py reference/headline.json artifacts/headline.json
