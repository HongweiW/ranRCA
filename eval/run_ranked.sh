#!/usr/bin/env bash
# Evaluation queue for the ranked-causes output (A) and the B changes, 2026-12-20. Two queues share the vLLM server.
# Usage: nohup eval/run_ranked.sh > eval/results/run-ranked.log 2>&1 &
set -u
cd "$(dirname "$0")/.."
export PYTHONPATH=.
PY=.venv/bin/python
J=${JOBS:-8}
( $PY eval/run_eval.py --net data/generated/net2 --modes full --jobs $J --tag ranked
  $PY eval/run_eval.py --net data/generated/net2-noalarm --modes full --jobs $J --tag ranked-noalarm ) &
( $PY eval/run_eval.py --net data/generated/net1 --modes rules,full --jobs $J --tag ranked
  $PY eval/run_eval.py --net data/generated/net3-quiet --modes full --jobs $J --tag ranked-quiet
  $PY eval/run_eval.py --net data/generated/net2-lossy --modes full --jobs $J --tag ranked-lossy ) &
wait
