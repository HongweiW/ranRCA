#!/usr/bin/env bash
# Evaluation queue: M2 ablation on the vertical slice (net1), M3 on the wide network (net2), M4 robustness variants.
# Usage: nohup eval/run_all.sh > eval/results/run-all.log 2>&1 &
# History: net1 rules/bare/tools/board ran first (tag m2); full was then redefined (tag m2-full). net2 rules/full
# (m3) and net2-noalarm (m4-noalarm) ran before the detector's 2-ROP rule for PM gaps, which leaves them unchanged.
set -u
cd "$(dirname "$0")/.."
export PYTHONPATH=.
PY=.venv/bin/python
J=${JOBS:-8}
$PY eval/run_eval.py --net data/generated/net2-lossy --modes rules,full --jobs $J --tag m4-lossy
$PY eval/run_eval.py --net data/generated/net3-quiet --modes rules,full --jobs $J --tag m4-quiet
$PY eval/run_eval.py --net data/generated/net2 --modes bare,tools --jobs $J --tag m3-ablation
$PY eval/run_eval.py --net data/generated/net1 --modes rules,full --jobs $J --tag m2-full
