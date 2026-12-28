#!/usr/bin/env bash
# One isolated virtualenv per tool (their pins conflict), plus native Kafka + JRE. No Docker needed.
set -euo pipefail
cd "$(dirname "$0")"
PY=3.12
mkdir -p .tools .venvs
command -v uv >/dev/null || { echo "install uv first: https://docs.astral.sh/uv/"; exit 1; }
[ -x .venvs/ml/bin/python ]  || { uv venv -q -p $PY .venvs/ml;  uv pip install -q -p .venvs/ml/bin/python  -r requirements/ml.lock.txt; }
[ -x .venvs/dbt/bin/dbt ]    || { uv venv -q -p $PY .venvs/dbt; uv pip install -q -p .venvs/dbt/bin/python -r requirements/dbt.txt; }
AF=$(cat requirements/airflow_version.txt)
[ -x .venvs/airflow/bin/airflow ] || { uv venv -q -p $PY .venvs/airflow; uv pip install -q -p .venvs/airflow/bin/python "apache-airflow==$AF" \
  -c "https://raw.githubusercontent.com/apache/airflow/constraints-$AF/constraints-$PY.txt"; }
[ -d .tools/jre ] || { curl -fsSL "https://api.adoptium.net/v3/binary/latest/21/ga/linux/x64/jre/hotspot/normal/eclipse" -o .tools/jre.tgz
  mkdir -p .tools/jre && tar xzf .tools/jre.tgz -C .tools/jre --strip-components=1 && rm .tools/jre.tgz; }
K=4.2.2
[ -d .tools/kafka ] || { curl -fsSL "https://downloads.apache.org/kafka/$K/kafka_2.13-$K.tgz" -o .tools/kafka.tgz || curl -fsSL "https://archive.apache.org/dist/kafka/$K/kafka_2.13-$K.tgz" -o .tools/kafka.tgz
  curl -fsSL "https://downloads.apache.org/kafka/$K/kafka_2.13-$K.tgz.sha512" -o .tools/kafka.sha512 || curl -fsSL "https://archive.apache.org/dist/kafka/$K/kafka_2.13-$K.tgz.sha512" -o .tools/kafka.sha512
  want=$(cut -d: -f2 .tools/kafka.sha512 | tr -d ' \n' | tr A-F a-f); got=$(sha512sum .tools/kafka.tgz | cut -d' ' -f1)
  [ "$want" = "$got" ] || { echo "Kafka checksum mismatch"; exit 1; }
  mkdir -p .tools/kafka && tar xzf .tools/kafka.tgz -C .tools/kafka --strip-components=1 && rm .tools/kafka.tgz; }
echo "setup OK"
