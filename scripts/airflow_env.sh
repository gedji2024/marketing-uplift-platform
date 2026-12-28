# Sourced by the other scripts. Local Airflow: SQLite metadata, LocalExecutor, loopback only.
export MUP_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export AIRFLOW_HOME="$MUP_ROOT/runtime/airflow"
export AIRFLOW__CORE__DAGS_FOLDER="$MUP_ROOT/dags" AIRFLOW__CORE__LOAD_EXAMPLES=False AIRFLOW__CORE__EXECUTOR=LocalExecutor
export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_ALL_ADMINS=True AIRFLOW__API__HOST=127.0.0.1 AIRFLOW__API__PORT=18080
export AIRFLOW__CORE__EXECUTION_API_SERVER_URL=http://127.0.0.1:18080/execution/ AIRFLOW__API__BASE_URL=http://127.0.0.1:18080
export AIRFLOW__DAG_PROCESSOR__REFRESH_INTERVAL=10 AIRFLOW__SCHEDULER__USE_JOB_SCHEDULE=False
export PATH="$MUP_ROOT/.venvs/airflow/bin:$PATH"
DAG=marketing_uplift_pipeline

airflow_up() {
  mkdir -p "$AIRFLOW_HOME"
  setsid airflow standalone > "$MUP_ROOT/runtime/airflow.log" 2>&1 & AF_PID=$!
  trap 'kill -TERM -$AF_PID 2>/dev/null; wait $AF_PID 2>/dev/null || true' EXIT
  for _ in $(seq 90); do airflow dags details $DAG >/dev/null 2>&1 && break; sleep 2; done
  airflow dags unpause $DAG -y >/dev/null 2>&1 || airflow dags unpause $DAG >/dev/null
}
# wait_run RUN_ID: prints the final state (success or failed)
wait_run() {
  for _ in $(seq 300); do
    s=$(airflow dags list-runs $DAG -o json 2>/dev/null | python3 -c "import json,sys; t=sys.stdin.read(); print(next((r['state'] for r in json.loads(t[t.index('['):]) if r['run_id']=='$1'),'missing'))")
    case "$s" in success|failed) echo "$s"; return;; esac; sleep 3
  done; echo timeout
}
