# Evaluation: data/generated/net2-lossy

| mode | fault top-1 | fault top-3 | detected faults | benign/process top-1 | top-3 | grouping P / R / F1 | false alarms called fault | evidence grounded | LLM calls / case | tokens / case | s / case |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 0.741 | 0.833 | 54/58 | 0.462 | 0.769 | 0.796 / 0.769 / 0.783 | 1/6 | 0.997 | 2.3 | 36762 | 654.5 |

Top-1 / top-3 over detected instances; the `_all` variants in the JSON count undetected faults as misses.

## Ranked causes with confidence (harness/explain.py)

| mode | top-1 or linked pair | truth among shown causes | shown causes / case | high | medium | low | unlikely |
|---|---|---|---|---|---|---|---|
| full | 0.741 | 0.796 | 1.43 | 23/26 (88%) | 23/28 (82%) | 3/23 (13%) | 5/92 (5%) |

A band cell is: listed causes in that band that are one of the case's truth incidents / all listed causes in that band. Shown causes are the high, medium and low ones.

## Fault top-1 / top-3 by incident type (detected instances)

| incident | n | full |
|---|---|---|
| CMP-008 | 1 | 1/1 of 1 |
| ENV-002 | 3 | 3/3 of 3 |
| PWR-001 | 3 | 3/3 of 3 |
| PWR-002 | 3 | 0/1 of 2 |
| RAN-002 | 3 | 2/2 of 3 |
| RAN-003 | 3 | 3/3 of 3 |
| RAN-004 | 3 | 3/3 of 3 |
| RAN-005 | 2 | 1/2 of 2 |
| RAN-007 | 3 | 2/2 of 2 |
| RAN-010 | 3 | 3/3 of 3 |
| RAN-012 | 3 | 1/1 of 3 |
| RAN-016 | 3 | 2/2 of 3 |
| RNX-001 | 3 | 3/3 of 3 |
| RNX-002 | 2 | 2/2 of 2 |
| RNX-007 | 3 | 0/0 of 1 |
| RNX-008 | 3 | 2/2 of 3 |
| RNX-018 | 2 | 1/2 of 2 |
| RNX-027 | 3 | 2/2 of 3 |
| RNX-031 | 3 | 2/3 of 3 |
| TRN-001 | 3 | 1/2 of 3 |
| TRN-002 | 3 | 3/3 of 3 |

## full

| truth | incident | case | top-3 answer | top-1 | top-3 | band of the truth | assessment |
|---|---|---|---|---|---|---|---|
| SVC-004-074 | SVC-004 | C000 | RNX-001, RAN-020, RNX-010 |  |  |  | clear |
| RNX-007-036 | RNX-007 | None |  |  |  |  |  |
| TRN-001-050 | TRN-001 | C001 | TRN-002, RAN-015, RNX-016 |  |  |  | open |
| RNX-008-038 | RNX-008 | C001 | TRN-002, RAN-015, RNX-016 |  |  |  | open |
| RAN-007-025 | RAN-007 | C003 | RAN-007, RNX-007, RNX-005 | ✓ | ✓ | high | clear |
| SVC-004-068 | SVC-004 | None |  |  |  |  |  |
| RAN-002-016 | RAN-002 | C004 | RAN-002, RNX-024, RNX-010 | ✓ | ✓ | high | clear |
| TRN-002-054 | TRN-002 | C005 | TRN-002, RAN-017, RNX-001 | ✓ | ✓ | medium | open |
| RAN-010-027 | RAN-010 | C007 | RAN-010, RNX-024, RAN-001 | ✓ | ✓ | high | clear |
| SVC-004-069 | SVC-004 | C008 | RNX-001, RNX-010, SVC-004 |  | ✓ | unlikely | open |
| PWR-002-061 | PWR-002 | C011 | RAN-010, RAN-002, RAN-015 |  |  |  | cause with consequence |
| RAN-010-029 | RAN-010 | C011 | RAN-010, RAN-002, RAN-015 | ✓ | ✓ | medium | cause with consequence |
| PWR-002-060 | PWR-002 | None |  |  |  |  |  |
| PWR-002-059 | PWR-002 | C017 | RNX-029, RAN-014, PWR-002 |  | ✓ | unlikely | benign |
| RNX-002-033 | RNX-002 | C013 | RNX-002, RAN-013, RNX-003 | ✓ | ✓ | high | clear |
| SVC-004-071 | SVC-004 | C013 | RNX-002, RAN-013, RNX-003 |  |  |  | clear |
| RNX-031-048 | RNX-031 | C015 | RNX-031, RNX-024, RNX-010 | ✓ | ✓ | medium | open |
| RAN-004-019 | RAN-004 | C016 | RAN-004, RAN-016, RAN-013 | ✓ | ✓ | high | clear |
| RAN-016-006 | RAN-016 | C025 | RAN-002, RAN-008, CMP-006 |  |  |  | open |
| RNX-029-013 | RNX-029 | C017 | RNX-029, RAN-014, PWR-002 | ✓ | ✓ | medium | benign |
| CMP-008-042 | CMP-008 | C019 | CMP-008, RNX-004, RNX-018 | ✓ | ✓ | medium | open |
| PWR-001-010 | PWR-001 | C020 | PWR-001, RNX-025, RNX-017 | ✓ | ✓ | medium | open |
| SVC-004-075 | SVC-004 | None |  |  |  |  |  |
| RAN-010-028 | RAN-010 | C022 | RAN-010, RAN-002, RNX-024 | ✓ | ✓ | medium | open |
| RNX-031-049 | RNX-031 | C023 | RNX-010, RNX-031, RNX-028 |  | ✓ | low | open |
| PWR-001-012 | PWR-001 | C024 | PWR-001, PWR-002, PWR-003 | ✓ | ✓ | high | clear |
| RAN-012-030 | RAN-012 | C025 | RAN-002, RAN-008, CMP-006 |  |  |  | open |
| RNX-001-007 | RNX-001 | C026 | RNX-001, RNX-008, RNX-010 | ✓ | ✓ | high | clear |
| RNX-018-043 | RNX-018 | C027 | CMP-008, RNX-018, RNX-032 |  | ✓ | low | clear |
| RAN-016-004 | RAN-016 | C032 | RAN-016, RAN-013, RNX-009 | ✓ | ✓ | medium | open |
| TRN-001-052 | TRN-001 | C030 | TRN-001, RNX-001, RNX-030 | ✓ | ✓ | medium | open |
| SVC-004-073 | SVC-004 | C030 | TRN-001, RNX-001, RNX-030 |  |  |  | open |
| RNX-018-041 | RNX-018 | C031 | RNX-018, RNX-028, RAN-017 | ✓ | ✓ | high | clear |
| RNX-029-015 | RNX-029 | C033 | RNX-029, RAN-001, RNX-013 | ✓ | ✓ | high | benign |
| SVC-004-072 | SVC-004 | None |  |  |  |  |  |
| RNX-025-063 | RNX-025 | C034 | RNX-027, RNX-001, RNX-025 |  | ✓ | unlikely | open |
| RNX-027-044 | RNX-027 | C034 | RNX-027, RNX-001, RNX-025 | ✓ | ✓ | medium | open |
| ENV-002-057 | ENV-002 | C036 | ENV-002, ENV-001, RAN-007 | ✓ | ✓ | high | clear |
| RNX-008-039 | RNX-008 | C035 | RNX-008, RNX-001, RNX-024 | ✓ | ✓ | medium | open |
| RAN-003-001 | RAN-003 | C037 | RAN-003, RNX-016, RNX-004 | ✓ | ✓ | high | clear |
| TRN-002-053 | TRN-002 | C038 | TRN-002, RAN-011, RNX-009 | ✓ | ✓ | medium | open |
| RNX-027-045 | RNX-027 | C040 | RNX-027, RNX-001, RNX-010 | ✓ | ✓ | medium | open |
| RNX-027-046 | RNX-027 | C039 | RAN-003, RNX-009, RNX-016 |  |  |  | clear |
| RAN-003-003 | RAN-003 | C039 | RAN-003, RNX-009, RNX-016 | ✓ | ✓ | high | clear |
| SVC-004-070 | SVC-004 | None |  |  |  |  |  |
| RAN-007-026 | RAN-007 | C041 | RAN-007, RNX-007, RNX-009 | ✓ | ✓ | medium | open |
| RAN-002-018 | RAN-002 | C042 | RNX-001, RNX-008, RNX-010 |  |  |  | clear |
| RNX-002-034 | RNX-002 | C043 | RNX-002, RAN-016, RAN-015 | ✓ | ✓ | medium | open |
| RNX-008-040 | RNX-008 | C045 | RNX-008, RNX-001, RNX-005 | ✓ | ✓ | high | clear |
| RAN-004-021 | RAN-004 | C046 | RAN-004, RAN-003, RNX-004 | ✓ | ✓ | high | clear |
| RAN-002-017 | RAN-002 | C047 | RAN-002, RAN-016, RAN-003 | ✓ | ✓ | medium | open |
| RNX-031-047 | RNX-031 | C048 | RNX-031, RNX-025, RAN-016 | ✓ | ✓ | medium | open |
| RAN-012-031 | RAN-012 | C047 | RAN-002, RAN-016, RAN-003 |  |  |  | open |
| RNX-025-064 | RNX-025 | C049 | RNX-025, RAN-005, RNX-019 | ✓ | ✓ | medium | benign |
| RAN-003-002 | RAN-003 | C051 | RAN-003, RNX-003, RAN-016 | ✓ | ✓ | high | clear |
| RNX-001-009 | RNX-001 | C052 | RNX-001, RNX-013, RNX-016 | ✓ | ✓ | high | clear |
| RNX-025-066 | RNX-025 | C053 | RNX-025, RAN-013, RAN-018 | ✓ | ✓ | medium | benign |
| RNX-007-037 | RNX-007 | None |  |  |  |  |  |
| RAN-012-032 | RAN-012 | C054 | RAN-012, RAN-002, RNX-025 | ✓ | ✓ | medium | cause with consequence |
| RNX-025-067 | RNX-025 | C054 | RAN-012, RAN-002, RNX-025 |  | ✓ | unlikely | cause with consequence |
| RNX-025-065 | RNX-025 | C054 | RAN-012, RAN-002, RNX-025 |  | ✓ | unlikely | cause with consequence |
| TRN-002-055 | TRN-002 | C055 | TRN-002, TRN-001, RAN-015 | ✓ | ✓ | medium | open |
| TRN-001-051 | TRN-001 | C055 | TRN-002, TRN-001, RAN-015 |  | ✓ | unlikely | open |
| RAN-007-024 | RAN-007 | None |  |  |  |  |  |
| RAN-005-022 | RAN-005 | C056 | RNX-025, RAN-005, RNX-014 |  | ✓ | low | benign |
| RAN-016-005 | RAN-016 | C057 | RAN-016, RNX-003, RAN-013 | ✓ | ✓ | high | clear |
| ENV-002-056 | ENV-002 | C058 | ENV-002, ENV-001, RAN-007 | ✓ | ✓ | medium | cause with consequence |
| RAN-004-020 | RAN-004 | C059 | RAN-004, RNX-024, RAN-003 | ✓ | ✓ | high | clear |
| PWR-001-011 | PWR-001 | C060 | PWR-001, PWR-004, PWR-002 | ✓ | ✓ | high | clear |
| RNX-007-035 | RNX-007 | C064 | RNX-029, RAN-001, RAN-014 |  |  |  | benign |
| RAN-005-023 | RAN-005 | C062 | RAN-005, RNX-016, RNX-025 | ✓ | ✓ | medium | open |
| ENV-002-058 | ENV-002 | C063 | ENV-002, ENV-001, RNX-024 | ✓ | ✓ | high | clear |
| RNX-029-014 | RNX-029 | C064 | RNX-029, RAN-001, RAN-014 | ✓ | ✓ | high | benign |
| RNX-001-008 | RNX-001 | C065 | RNX-001, RNX-010, RNX-031 | ✓ | ✓ | high | clear |
| RNX-025-062 | RNX-025 | C066 | RNX-025, RAN-005, RAN-018 | ✓ | ✓ | high | benign |

False-alarm cases (no truth instance): C002→RNX-029, C006→TRN-002, C009→TRN-002, C010→RNX-029, C012→SVC-004, C014→RNX-002, C018→RNX-002, C021→RNX-029, C028→RAN-016, C029→RNX-029, C044→RNX-002, C050→RNX-002, C061→RAN-003
