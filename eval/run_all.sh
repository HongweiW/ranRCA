#!/usr/bin/env bash
# Full evaluation queue: M2 ablation on the vertical slice, M3 on the wide network, M4 robustness variants.
# Usage: nohup eval/run_all.sh > eval/results/run-all.log 2>&1 &
# (net1 rules/bare/tools/board ran first, tag m2; full was redefined after that run and the detector got the
# transient rule, tag m2-full.)
set -u
cd "$(dirname "$0")/.."
export PYTHONPATH=.
PY=.venv/bin/python
J=${JOBS:-8}
$PY eval/run_eval.py --net data/generated/net1 --modes rules,full --jobs $J --tag m2-full
$PY eval/run_eval.py --net data/generated/net2 --modes rules,full --jobs $J --tag m3
$PY eval/run_eval.py --net data/generated/net2-noalarm --modes rules,full --jobs $J --tag m4-noalarm
$PY eval/run_eval.py --net data/generated/net2-lossy --modes rules,full --jobs $J --tag m4-lossy
$PY eval/run_eval.py --net data/generated/net3-quiet --modes rules,full --jobs $J --tag m4-quiet
$PY eval/run_eval.py --net data/generated/net2 --modes bare,tools --jobs $J --tag m3-ablation
