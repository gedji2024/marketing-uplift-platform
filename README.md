# Marketing propensity and uplift platform

Who should receive a marketing contact? Two public datasets, from raw files to tracked models:
a randomised e-mail test (64,000 customers) for **incremental effect**, and 41,188 bank calls for **propensity**.

> Personal project, built with AI assistance. Not production work and not done for an employer.
> Costs and values are assumed. Everything runs on one CPU machine, with no cloud service and no Docker.

## What it found

| Result (A/B on all customers, the rest on test data) | Value | 95 % CI or note |
|---|---|---|
| A/B: women's e-mail, extra visits (points) | +4.52 | [3.89, 5.16] |
| A/B: men's e-mail, extra visits (points) | +7.66 | [7.00, 8.32] |
| Propensity, future months: logistic AUC | 0.667 | [0.652, 0.681] |
| Propensity, future months: XGBoost AUC | 0.644 | [0.629, 0.658] |
| XGBoost minus logistic, future months | -0.023 | [-0.031, -0.013] |
| XGBoost minus logistic, random split | +0.013 | [0.003, 0.021] |
| Calibration error, future months (limit 0.05) | 0.288 | promotion refused |
| Women's e-mail Qini, T-logistic (alpha=100) | 0.0067 | [0.0037, 0.0097] |
| Same, minus propensity targeting | 0.0000 | [-0.0030, 0.0033] |
| Men's e-mail Qini, S-XGB (light-reg) | 0.0024 | [-0.0005, 0.0057], promotion refused |
| Assumed cost 0.10: net value per customer, contacting 50 % | 0.022 | [0.007, 0.037] |
| ... minus contacting everyone | +0.026 | [0.012, 0.040] |
| ... minus random at the same rate | +0.024 | [0.013, 0.035] |
| ... minus propensity at the same rate | +0.007 | [-0.005, 0.017] |
| Kafka, 3 consumer kills + 1 broker kill | 0 lost, 0 duplicated | 300 redelivered out of 6,000 |
| Kafka latency p50 / p95, 300 events/s | 36 / 62 ms | single machine |

Qini and value units: extra visits, and assumed currency, per customer. Protocol written before evaluation: [PROTOCOL.md](PROTOCOL.md).

![Results](docs/results.png)

1. **The uplift model beats random targeting but not plain propensity targeting.** A likely reason: customers likely to visit are often also
   the ones the women's e-mail moves. At the assumed 0.10 cost, contacting half the customers is worth more than contacting all of them.
   When the contact costs almost nothing (0.002), no gain over contacting everyone was shown. Among six costs tried, uplift beat
   propensity at one (0.06), which is weak evidence without correction for multiple tests.
2. **XGBoost lost to logistic regression on future months**, and won on a random split. The random split would have picked the wrong model.
3. **The registry gate refused the propensity model.** The subscription rate went from 6 % in training to 44 % in the test months, so its
   probabilities are far too low even though its ranking holds. See [MODEL_VALIDATION.md](MODEL_VALIDATION.md).

## How it works

```
public files -> dbt + DuckDB -> A/B analysis
                             -> propensity (logistic, XGBoost) -> MLflow registry + gate -> drift checks
                             -> uplift (S-, T-, X-learners)    -> MLflow registry + gate -> Kafka scoring
                Airflow runs all of it and resumes after a failure
```

| Tool | Role here |
|---|---|
| dbt, DuckDB | Staging, intermediate and mart layers; 19 data tests and 1 unit test, including one that blocks call duration |
| Airflow | Runs the 8 steps; after an injected failure, only the failed and blocked tasks run again ([screenshot](docs/airflow_run.png)) |
| XGBoost, scikit-learn | Propensity and uplift models. The uplift learners are written out in `src/mup/uplift.py` |
| MLflow | Tracks each candidate; `champion` alias only if the written gate passes |
| Kafka | Replays customers as events. The consumer writes to SQLite, then commits its offset, so a crash repeats work but does not lose it |

## Run it

Needs Linux x86-64, [uv](https://docs.astral.sh/uv/), about 2 GB of disk (more with package caches) and 4 GB of memory.

```bash
./run_all.sh                # tools, data, Airflow run with failure and resume, tests, comparison with reference numbers
./run_all.sh --no-airflow   # same steps without Airflow
```

`setup.sh` installs one virtual environment per tool because their dependencies conflict, plus native Kafka and a Java runtime.
To browse: `./dbt.sh docs serve`, or `.venvs/ml/bin/mlflow ui --backend-store-uri sqlite:///artifacts/mlflow.db`.

## Limits

- One 2008 retail e-mail test with two weeks of follow-up. The outcome is a site visit; purchases (0.9 %) were too rare to model per customer.
- Intervals resample test customers with the model held fixed, so they leave out training variability.
- Bank calls were not randomised. That model predicts who subscribes, not whom a call persuades.
- The Kafka test uses one broker on one machine. SIGKILL does not simulate a power cut or a lost disk. Exactly one decision per event comes from
  the primary key in the database, not from Kafka alone.
- Airflow uses SQLite and one machine, with one task at a time. It shows orchestration and resume, not scale.
- Feast was left out. With one snapshot of data it would add a service without solving a problem; a test checks instead that streaming
  and dbt features are equal for all 64,000 customers.
- Customer attrition (churn) is not covered.

## Data

UCI Bank Marketing (CC BY 4.0) and Kevin Hillstrom's MineThatData e-mail challenge (public, no formal licence stated). Neither is included;
both are downloaded and checked by SHA-256. Details in [DATA_LICENSES.md](DATA_LICENSES.md).
