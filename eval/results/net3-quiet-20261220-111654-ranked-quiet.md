# Evaluation: data/generated/net3-quiet

| mode | fault top-1 | fault top-3 | detected faults | benign/process top-1 | top-3 | grouping P / R / F1 | false alarms called fault | evidence grounded | LLM calls / case | tokens / case | s / case |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | None | None | 0/0 | 1.0 | 1.0 | 0.957 / 0.957 / 0.957 | 0/0 | 1.0 | 2.6 | 39936 | 684.1 |

Top-1 / top-3 over detected instances; the `_all` variants in the JSON count undetected faults as misses.

## Ranked causes with confidence (harness/explain.py)

| mode | top-1 or linked pair | truth among shown causes | shown causes / case | high | medium | low | unlikely |
|---|---|---|---|---|---|---|---|
| full | None | None | None | 2/2 (100%) | 5/5 (100%) | 0/5 (0%) | 0/10 (0%) |

A band cell is: listed causes in that band that are one of the case's truth incidents / all listed causes in that band. Shown causes are the high, medium and low ones.

## full

| truth | incident | case | top-3 answer | top-1 | top-3 | band of the truth | assessment |
|---|---|---|---|---|---|---|---|
| SVC-004-012 | SVC-004 | None |  |  |  |  |  |
| SVC-004-007 | SVC-004 | C000 | SVC-004, RAN-014, CMP-006 | ✓ | ✓ | high | benign |
| SVC-004-008 | SVC-004 | None |  |  |  |  |  |
| SVC-004-013 | SVC-004 | None |  |  |  |  |  |
| RNX-025-001 | RNX-025 | C001 | RNX-025, RAN-013, RAN-005 | ✓ | ✓ | medium | benign |
| SVC-004-010 | SVC-004 | None |  |  |  |  |  |
| SVC-004-014 | SVC-004 | None |  |  |  |  |  |
| RNX-025-005 | RNX-025 | C002 | RNX-025, RAN-005, RNX-016 | ✓ | ✓ | high | benign |
| SVC-004-011 | SVC-004 | None |  |  |  |  |  |
| RNX-025-002 | RNX-025 | C003 | RNX-025, RAN-005, RNX-016 | ✓ | ✓ | medium | benign |
| RNX-025-003 | RNX-025 | C004 | RNX-025, RAN-005, RNX-026 | ✓ | ✓ | medium | benign |
| RNX-025-004 | RNX-025 | C005 | RNX-025, RAN-005, CMP-008 | ✓ | ✓ | medium | benign |
| RNX-025-006 | RNX-025 | C006 | RNX-025, RAN-005, RNX-016 | ✓ | ✓ | medium | benign |
| SVC-004-009 | SVC-004 | None |  |  |  |  |  |
