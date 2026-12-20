# Evaluation: data/generated/net2-noalarm

| mode | fault top-1 | fault top-3 | detected faults | benign/process top-1 | top-3 | grouping P / R / F1 | false alarms called fault | evidence grounded | LLM calls / case | tokens / case | s / case |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 0.511 | 0.702 | 47/58 | 0.5 | 0.75 | 0.769 / 0.811 / 0.789 | 1/1 | 1.0 | 2.5 | 42817 | 642.0 |

Top-1 / top-3 over detected instances; the `_all` variants in the JSON count undetected faults as misses.

## Ranked causes with confidence (harness/explain.py)

| mode | top-1 or linked pair | truth among shown causes | shown causes / case | high | medium | low | unlikely |
|---|---|---|---|---|---|---|---|
| full | 0.532 | 0.596 | 1.32 | 15/17 (88%) | 15/26 (58%) | 5/16 (31%) | 6/73 (8%) |

A band cell is: listed causes in that band that are one of the case's truth incidents / all listed causes in that band. Shown causes are the high, medium and low ones.

## Fault top-1 / top-3 by incident type (detected instances)

| incident | n | full |
|---|---|---|
| CMP-008 | 1 | 1/1 of 1 |
| ENV-002 | 3 | – |
| PWR-001 | 3 | – |
| PWR-002 | 3 | 0/1 of 2 |
| RAN-002 | 3 | 0/2 of 3 |
| RAN-003 | 3 | 3/3 of 3 |
| RAN-004 | 3 | 3/3 of 3 |
| RAN-005 | 2 | 0/1 of 2 |
| RAN-007 | 3 | 0/0 of 2 |
| RAN-010 | 3 | 2/2 of 2 |
| RAN-012 | 3 | 0/0 of 3 |
| RAN-016 | 3 | 2/2 of 3 |
| RNX-001 | 3 | 3/3 of 3 |
| RNX-002 | 2 | 2/2 of 2 |
| RNX-007 | 3 | 0/0 of 1 |
| RNX-008 | 3 | 0/2 of 3 |
| RNX-018 | 2 | 0/2 of 2 |
| RNX-027 | 3 | 1/2 of 3 |
| RNX-031 | 3 | 3/3 of 3 |
| TRN-001 | 3 | 1/1 of 3 |
| TRN-002 | 3 | 3/3 of 3 |

## full

| truth | incident | case | top-3 answer | top-1 | top-3 | band of the truth | assessment |
|---|---|---|---|---|---|---|---|
| SVC-004-074 | SVC-004 | C000 | RNX-001, RNX-027, RNX-010 |  |  |  | clear |
| RNX-007-036 | RNX-007 | None |  |  |  |  |  |
| TRN-001-050 | TRN-001 | C001 | RAN-001, RAN-018, RNX-025 |  |  |  | open |
| RNX-008-038 | RNX-008 | C001 | RAN-001, RAN-018, RNX-025 |  |  |  | open |
| RAN-007-025 | RAN-007 | C001 | RAN-001, RAN-018, RNX-025 |  |  |  | open |
| SVC-004-068 | SVC-004 | None |  |  |  |  |  |
| RAN-002-016 | RAN-002 | C002 |  |  |  |  |  |
| TRN-002-054 | TRN-002 | C003 | TRN-002, RNX-001, RAN-017 | ✓ | ✓ | high | clear |
| RAN-010-027 | RAN-010 | None |  |  |  |  |  |
| SVC-004-069 | SVC-004 | None |  |  |  |  |  |
| PWR-002-061 | PWR-002 | C006 | RAN-010, RAN-002, RAN-005 |  |  |  | open |
| RAN-010-029 | RAN-010 | C006 | RAN-010, RAN-002, RAN-005 | ✓ | ✓ | medium | open |
| PWR-002-060 | PWR-002 | None |  |  |  |  |  |
| PWR-002-059 | PWR-002 | C010 | RNX-029, PWR-002, RNX-024 |  | ✓ | unlikely | benign |
| RNX-002-033 | RNX-002 | C007 | RNX-002, RAN-016, RNX-003 | ✓ | ✓ | high | clear |
| SVC-004-071 | SVC-004 | C007 | RNX-002, RAN-016, RNX-003 |  |  |  | clear |
| RNX-031-048 | RNX-031 | C008 | RNX-031, RAN-013, RNX-010 | ✓ | ✓ | medium | open |
| RAN-004-019 | RAN-004 | C009 | RAN-004, RNX-003, RAN-013 | ✓ | ✓ | high | clear |
| RAN-016-006 | RAN-016 | C014 | RNX-001, RNX-014, RNX-025 |  |  |  | open |
| RNX-029-013 | RNX-029 | C010 | RNX-029, PWR-002, RNX-024 | ✓ | ✓ | medium | benign |
| CMP-008-042 | CMP-008 | C011 | CMP-008, RNX-018, RNX-004 | ✓ | ✓ | medium | open |
| PWR-001-010 | PWR-001 | None |  |  |  |  |  |
| SVC-004-075 | SVC-004 | None |  |  |  |  |  |
| RAN-010-028 | RAN-010 | C012 | RAN-010, RAN-002, RNX-001 | ✓ | ✓ | high | clear |
| RNX-031-049 | RNX-031 | C013 | RNX-031, RNX-010, RNX-024 | ✓ | ✓ | medium | open |
| PWR-001-012 | PWR-001 | None |  |  |  |  |  |
| RAN-012-030 | RAN-012 | C014 | RNX-001, RNX-014, RNX-025 |  |  |  | open |
| RNX-001-007 | RNX-001 | C015 | RNX-001, RNX-008, RNX-010 | ✓ | ✓ | medium | open |
| RNX-018-043 | RNX-018 | C016 | CMP-008, RNX-018, RAN-003 |  | ✓ | low | clear |
| RAN-016-004 | RAN-016 | C020 | RAN-016, RNX-003, RNX-009 | ✓ | ✓ | high | clear |
| TRN-001-052 | TRN-001 | C018 | TRN-001, PWR-001, RNX-001 | ✓ | ✓ | medium | open |
| SVC-004-073 | SVC-004 | C018 | TRN-001, PWR-001, RNX-001 |  |  |  | open |
| RNX-018-041 | RNX-018 | C019 | RNX-028, RNX-018, RNX-004 |  | ✓ | low | open |
| RNX-029-015 | RNX-029 | C022 | RNX-029, RAN-001, RNX-013 | ✓ | ✓ | high | benign |
| SVC-004-072 | SVC-004 | None |  |  |  |  |  |
| RNX-025-063 | RNX-025 | C024 | RNX-027, RNX-025, RNX-001 |  | ✓ | unlikely | open |
| RNX-027-044 | RNX-027 | C024 | RNX-027, RNX-025, RNX-001 | ✓ | ✓ | medium | open |
| ENV-002-057 | ENV-002 | None |  |  |  |  |  |
| RNX-008-039 | RNX-008 | C025 | RNX-001, RNX-008, RNX-030 |  | ✓ | low | open |
| RAN-003-001 | RAN-003 | C026 | RAN-003, RNX-003, RNX-016 | ✓ | ✓ | high | clear |
| TRN-002-053 | TRN-002 | C027 | TRN-002, RNX-024, RAN-011 | ✓ | ✓ | high | clear |
| RNX-027-045 | RNX-027 | C029 | RNX-001, RNX-027, RNX-010 |  | ✓ | low | linked pair |
| RNX-027-046 | RNX-027 | C028 | RAN-003, RNX-009, RNX-004 |  |  |  | open |
| RAN-003-003 | RAN-003 | C028 | RAN-003, RNX-009, RNX-004 | ✓ | ✓ | medium | open |
| SVC-004-070 | SVC-004 | None |  |  |  |  |  |
| RAN-007-026 | RAN-007 | C041 | RNX-001, RNX-025, RAN-005 |  |  |  | open |
| RAN-002-018 | RAN-002 | C030 | RNX-010, RNX-008, RAN-002 |  | ✓ | unlikely | open |
| RNX-002-034 | RNX-002 | C031 | RNX-002, RNX-003, RAN-016 | ✓ | ✓ | high | clear |
| RNX-008-040 | RNX-008 | C032 | RNX-001, RNX-008, RNX-005 |  | ✓ | unlikely | open |
| RAN-004-021 | RAN-004 | C033 | RAN-004, RNX-025, RAN-003 | ✓ | ✓ | medium | open |
| RAN-002-017 | RAN-002 | C034 | RNX-001, RAN-016, RAN-002 |  | ✓ | unlikely | open |
| RNX-031-047 | RNX-031 | C035 | RNX-031, RNX-016, RNX-009 | ✓ | ✓ | medium | open |
| RAN-012-031 | RAN-012 | C034 | RNX-001, RAN-016, RAN-002 |  |  |  | open |
| RNX-025-064 | RNX-025 | C036 | RNX-025, RNX-019, RAN-018 | ✓ | ✓ | medium | benign |
| RAN-003-002 | RAN-003 | C038 | RAN-003, RNX-010, RAN-016 | ✓ | ✓ | high | clear |
| RNX-001-009 | RNX-001 | C039 | RNX-001, RNX-010, RNX-013 | ✓ | ✓ | medium | open |
| RNX-025-066 | RNX-025 | C040 | RNX-025, RAN-005, RAN-013 | ✓ | ✓ | high | benign |
| RNX-007-037 | RNX-007 | None |  |  |  |  |  |
| RAN-012-032 | RAN-012 | C041 | RNX-001, RNX-025, RAN-005 |  |  |  | open |
| RNX-025-067 | RNX-025 | C041 | RNX-001, RNX-025, RAN-005 |  | ✓ | low | open |
| RNX-025-065 | RNX-025 | C041 | RNX-001, RNX-025, RAN-005 |  | ✓ | low | open |
| TRN-002-055 | TRN-002 | C042 | TRN-002, RAN-015, RNX-009 | ✓ | ✓ | medium | open |
| TRN-001-051 | TRN-001 | C042 | TRN-002, RAN-015, RNX-009 |  |  |  | open |
| RAN-007-024 | RAN-007 | None |  |  |  |  |  |
| RAN-005-022 | RAN-005 | C043 | RNX-028, RNX-016, RNX-014 |  |  |  | open |
| RAN-016-005 | RAN-016 | C044 | RAN-016, RNX-024, RAN-003 | ✓ | ✓ | high | clear |
| ENV-002-056 | ENV-002 | None |  |  |  |  |  |
| RAN-004-020 | RAN-004 | C045 | RAN-004, RAN-003, RNX-024 | ✓ | ✓ | high | clear |
| PWR-001-011 | PWR-001 | None |  |  |  |  |  |
| RNX-007-035 | RNX-007 | C047 | RNX-029, RAN-001, RAN-013 |  |  |  | benign |
| RAN-005-023 | RAN-005 | C046 | RNX-016, RNX-017, RAN-005 |  | ✓ | unlikely | open |
| ENV-002-058 | ENV-002 | None |  |  |  |  |  |
| RNX-029-014 | RNX-029 | C047 | RNX-029, RAN-001, RAN-013 | ✓ | ✓ | high | benign |
| RNX-001-008 | RNX-001 | C048 | RNX-001, RNX-010, RNX-024 | ✓ | ✓ | high | clear |
| RNX-025-062 | RNX-025 | C049 | RNX-025, RAN-005, RNX-016 | ✓ | ✓ | medium | benign |

False-alarm cases (no truth instance): C004→TRN-002, C005→TRN-002, C017→RAN-003, C021→RAN-016, C023→RAN-016, C037→RNX-002
