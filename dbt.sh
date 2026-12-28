#!/usr/bin/env bash
# dbt from its own virtualenv; call from anywhere, e.g. ./dbt.sh build
cd "$(dirname "$0")/dbt" && DBT_SEND_ANONYMOUS_USAGE_STATS=false exec ../.venvs/dbt/bin/dbt "$@" --profiles-dir .
