"""Daily-style pipeline. Every task is a command that can be re-run safely (same inputs, same outputs).

Each tool lives in its own virtualenv, so Airflow only launches commands and tracks state.
Test hook: if runtime/fail_<task> exists, that task fails. Used by scripts/airflow_resume_demo.sh.
"""
import os
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

ROOT = os.environ["MUP_ROOT"]
PY = f"PYTHONPATH={ROOT}/src PYTHONWARNINGS=ignore {ROOT}/.venvs/ml/bin/python -m"


def step(task_id, command, **kw):
    guard = f'if [ -e "{ROOT}/runtime/fail_{task_id}" ]; then echo "injected failure"; exit 1; fi'
    return BashOperator(task_id=task_id, bash_command=f"{guard}\ncd {ROOT}\n{command}\n", append_env=True, **kw)


with DAG("marketing_uplift_pipeline", start_date=datetime(2026, 1, 1), schedule=None, catchup=False, max_active_runs=1,
         max_active_tasks=1,   # one at a time: MLflow uses a SQLite file, and the models already use all cores
         default_args={"retries": 1, "retry_delay": timedelta(seconds=5), "execution_timeout": timedelta(minutes=15)},
         tags=["portfolio"]) as dag:
    ingest = step("ingest", f"{PY} mup.ingest")
    dbt_build = step("dbt_build", "./dbt.sh build && ./dbt.sh docs generate")   # models and data tests together
    ab_test = step("ab_test", f"{PY} mup.ab_test")
    propensity = step("propensity", f"{PY} mup.propensity")
    uplift = step("uplift", f"{PY} mup.uplift")
    stream = step("stream", f"{PY} mup.stream.experiment", retries=0)
    drift = step("drift", f"{PY} mup.drift")
    report = step("report", f"{PY} mup.report")

    ingest >> dbt_build >> [ab_test, propensity, uplift]
    uplift >> stream
    [propensity, uplift] >> drift
    [ab_test, stream, drift] >> report
