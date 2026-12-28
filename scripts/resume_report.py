"""Compare task instances before and after the resume, from Airflow's own metadata database."""
import json, os, sqlite3, sys

root = os.environ["MUP_ROOT"]
db = sqlite3.connect(f"{os.environ['AIRFLOW_HOME']}/airflow.db")
def parse(path):
    t = open(path).read(); return {r["task_id"]: r for r in json.loads(t[t.index("["):])}
before, after = parse(f"{root}/runtime/before.txt"), parse(f"{root}/runtime/after.txt")
run = next(iter(after.values())).get("run_id") or db.execute("select run_id from dag_run order by id desc").fetchone()[0]
tries = dict(db.execute("select task_id, try_number from task_instance where run_id=(select run_id from dag_run order by id desc limit 1)"))
rows = {t: {"before": before[t]["state"], "after": after[t]["state"], "tries": tries[t],
            "rerun": before[t]["start_date"] != after[t]["start_date"]} for t in after}
out = {"first_state": sys.argv[1], "state_after_resume": sys.argv[2], "tasks": rows}
json.dump(out, open(f"{root}/artifacts/airflow.json", "w"), indent=2)
print(json.dumps(out, indent=1))
