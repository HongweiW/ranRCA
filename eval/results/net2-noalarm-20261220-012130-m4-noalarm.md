# Evaluation: data/generated/net2-noalarm

| mode | fault top-1 | fault top-3 | detected faults | benign/process top-1 | top-3 | grouping P / R / F1 | false alarms called fault | evidence grounded | LLM calls / case | tokens / case | s / case |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rules | 0.362 | 0.66 | 47/58 | 0.25 | 0.667 | 0.457 / 0.541 / 0.495 | 3/3 | None | 0.0 | 0 | 1.7 |
| full | 0.596 | 0.702 | 47/58 | 0.5 | 0.75 | 0.697 / 0.776 / 0.734 | 2/2 | 1.0 | 2.4 | 44311 | 394.0 |

Top-1 / top-3 over detected instances; the `_all` variants in the JSON count undetected faults as misses.

## Fault top-1 / top-3 by incident type (detected instances)

| incident | n | rules | full |
|---|---|---|---|
| CMP-008 | 1 | 0/1 of 1 | 1/1 of 1 |
| ENV-002 | 3 | – | – |
| PWR-001 | 3 | – | – |
| PWR-002 | 3 | 0/1 of 2 | 0/1 of 2 |
| RAN-002 | 3 | 0/2 of 3 | 1/3 of 3 |
| RAN-003 | 3 | 3/3 of 3 | 3/3 of 3 |
| RAN-004 | 3 | 1/3 of 3 | 3/3 of 3 |
| RAN-005 | 2 | 1/2 of 2 | 0/0 of 2 |
| RAN-007 | 3 | 0/0 of 2 | 0/0 of 2 |
| RAN-010 | 3 | 1/2 of 2 | 2/2 of 2 |
| RAN-012 | 3 | 0/0 of 3 | 0/0 of 3 |
| RAN-016 | 3 | 2/2 of 3 | 2/2 of 3 |
| RNX-001 | 3 | 3/3 of 3 | 3/3 of 3 |
| RNX-002 | 2 | 2/2 of 2 | 2/2 of 2 |
| RNX-007 | 3 | 0/0 of 1 | 0/0 of 1 |
| RNX-008 | 3 | 0/1 of 3 | 1/2 of 3 |
| RNX-018 | 2 | 1/2 of 2 | 2/2 of 2 |
| RNX-027 | 3 | 0/2 of 3 | 2/2 of 3 |
| RNX-031 | 3 | 2/3 of 3 | 2/3 of 3 |
| TRN-001 | 3 | 0/0 of 3 | 1/1 of 3 |
| TRN-002 | 3 | 1/2 of 3 | 3/3 of 3 |

## rules

| truth | incident | case | top-3 answer | top-1 | top-3 |
|---|---|---|---|---|---|
| SVC-004-074 | SVC-004 | C000 | RNX-001, RAN-002, CMP-006 |  |  |
| RNX-007-036 | RNX-007 | None |  |  |  |
| TRN-001-050 | TRN-001 | C001 | RAN-005, RAN-017, RNX-016 |  |  |
| RNX-008-038 | RNX-008 | C001 | RAN-005, RAN-017, RNX-016 |  |  |
| RAN-007-025 | RAN-007 | C001 | RAN-005, RAN-017, RNX-016 |  |  |
| SVC-004-068 | SVC-004 | None |  |  |  |
| RAN-002-016 | RAN-002 | C002 | RNX-001, RAN-002, CMP-006 |  | ✓ |
| TRN-002-054 | TRN-002 | C003 | RAN-017, TRN-002, SVC-002 |  | ✓ |
| RAN-010-027 | RAN-010 | None |  |  |  |
| SVC-004-069 | SVC-004 | None |  |  |  |
| PWR-002-061 | PWR-002 | C006 | RAN-005, RAN-010, RAN-015 |  |  |
| RAN-010-029 | RAN-010 | C006 | RAN-005, RAN-010, RAN-015 |  | ✓ |
| PWR-002-060 | PWR-002 | None |  |  |  |
| PWR-002-059 | PWR-002 | C010 | RNX-029, RAN-001, PWR-002 |  | ✓ |
| RNX-002-033 | RNX-002 | C007 | RNX-002, RAN-016, RNX-003 | ✓ | ✓ |
| SVC-004-071 | SVC-004 | C007 | RNX-002, RAN-016, RNX-003 |  |  |
| RNX-031-048 | RNX-031 | C008 | RNX-031, RNX-009, SVC-005 | ✓ | ✓ |
| RAN-004-019 | RAN-004 | C009 | RNX-016, RAN-004, SVC-005 |  | ✓ |
| RAN-016-006 | RAN-016 | C014 | RAN-005, RNX-016, RAN-015 |  |  |
| RNX-029-013 | RNX-029 | C010 | RNX-029, RAN-001, PWR-002 | ✓ | ✓ |
| CMP-008-042 | CMP-008 | C011 | RNX-004, CMP-008, RNX-018 |  | ✓ |
| PWR-001-010 | PWR-001 | None |  |  |  |
| SVC-004-075 | SVC-004 | None |  |  |  |
| RAN-010-028 | RAN-010 | C012 | RAN-010, RNX-001, RAN-002 | ✓ | ✓ |
| RNX-031-049 | RNX-031 | C013 | RNX-031, SVC-005, RNX-010 | ✓ | ✓ |
| PWR-001-012 | PWR-001 | None |  |  |  |
| RAN-012-030 | RAN-012 | C014 | RAN-005, RNX-016, RAN-015 |  |  |
| RNX-001-007 | RNX-001 | C015 | RNX-001, RNX-008, RAN-017 | ✓ | ✓ |
| RNX-018-043 | RNX-018 | C016 | CMP-008, RNX-018, SVC-002 |  | ✓ |
| RAN-016-004 | RAN-016 | C020 | RAN-016, RNX-003, RNX-009 | ✓ | ✓ |
| TRN-001-052 | TRN-001 | C018 | RNX-030, RAN-015, RNX-001 |  |  |
| SVC-004-073 | SVC-004 | C018 | RNX-030, RAN-015, RNX-001 |  |  |
| RNX-018-041 | RNX-018 | C019 | RNX-018, RAN-017, SVC-002 | ✓ | ✓ |
| RNX-029-015 | RNX-029 | C022 | RNX-029, RAN-001, RAN-013 | ✓ | ✓ |
| SVC-004-072 | SVC-004 | None |  |  |  |
| RNX-025-063 | RNX-025 | C024 | RAN-005, RNX-027, RNX-001 |  |  |
| RNX-027-044 | RNX-027 | C024 | RAN-005, RNX-027, RNX-001 |  | ✓ |
| ENV-002-057 | ENV-002 | None |  |  |  |
| RNX-008-039 | RNX-008 | C025 | RNX-001, RNX-008, RNX-030 |  | ✓ |
| RAN-003-001 | RAN-003 | C026 | RAN-003, SVC-003, RNX-016 | ✓ | ✓ |
| TRN-002-053 | TRN-002 | C027 | TRN-002, RAN-017, SVC-002 | ✓ | ✓ |
| RNX-027-045 | RNX-027 | C029 | RNX-031, RNX-027, RAN-018 |  | ✓ |
| RNX-027-046 | RNX-027 | C028 | RAN-003, RNX-009, RNX-017 |  |  |
| RAN-003-003 | RAN-003 | C028 | RAN-003, RNX-009, RNX-017 | ✓ | ✓ |
| SVC-004-070 | SVC-004 | None |  |  |  |
| RAN-007-026 | RAN-007 | C041 | RAN-005, RNX-025, RNX-001 |  |  |
| RAN-002-018 | RAN-002 | C030 | RNX-001, RAN-002, CMP-006 |  | ✓ |
| RNX-002-034 | RNX-002 | C031 | RNX-002, RAN-005, RAN-016 | ✓ | ✓ |
| RNX-008-040 | RNX-008 | C032 | RAN-017, SVC-002, RNX-001 |  |  |
| RAN-004-021 | RAN-004 | C033 | RAN-004, SVC-005, RAN-016 | ✓ | ✓ |
| RAN-002-017 | RAN-002 | C034 | RAN-016, RAN-003, RNX-001 |  |  |
| RNX-031-047 | RNX-031 | C035 | RNX-025, RNX-031, RNX-009 |  | ✓ |
| RAN-012-031 | RAN-012 | C034 | RAN-016, RAN-003, RNX-001 |  |  |
| RNX-025-064 | RNX-025 | C036 | RAN-005, RNX-025, RNX-019 |  | ✓ |
| RAN-003-002 | RAN-003 | C038 | RAN-003, SVC-005, RAN-016 | ✓ | ✓ |
| RNX-001-009 | RNX-001 | C039 | RNX-001, RAN-006, RNX-016 | ✓ | ✓ |
| RNX-025-066 | RNX-025 | C040 | RAN-005, RNX-025, RAN-017 |  | ✓ |
| RNX-007-037 | RNX-007 | None |  |  |  |
| RAN-012-032 | RAN-012 | C041 | RAN-005, RNX-025, RNX-001 |  |  |
| RNX-025-067 | RNX-025 | C041 | RAN-005, RNX-025, RNX-001 |  | ✓ |
| RNX-025-065 | RNX-025 | C041 | RAN-005, RNX-025, RNX-001 |  | ✓ |
| TRN-002-055 | TRN-002 | C042 | RAN-017, RNX-016, RNX-009 |  |  |
| TRN-001-051 | TRN-001 | C042 | RAN-017, RNX-016, RNX-009 |  |  |
| RAN-007-024 | RAN-007 | None |  |  |  |
| RAN-005-022 | RAN-005 | C043 | RNX-017, RAN-005, RNX-016 |  | ✓ |
| RAN-016-005 | RAN-016 | C044 | RAN-016, RNX-003, RAN-003 | ✓ | ✓ |
| ENV-002-056 | ENV-002 | None |  |  |  |
| RAN-004-020 | RAN-004 | C045 | SVC-003, RAN-004, SVC-005 |  | ✓ |
| PWR-001-011 | PWR-001 | None |  |  |  |
| RNX-007-035 | RNX-007 | C047 | RNX-029, RAN-001, RAN-013 |  |  |
| RAN-005-023 | RAN-005 | C046 | RAN-005, RNX-017, SVC-002 | ✓ | ✓ |
| ENV-002-058 | ENV-002 | None |  |  |  |
| RNX-029-014 | RNX-029 | C047 | RNX-029, RAN-001, RAN-013 | ✓ | ✓ |
| RNX-001-008 | RNX-001 | C048 | RNX-001, RNX-010, RNX-024 | ✓ | ✓ |
| RNX-025-062 | RNX-025 | C049 | RAN-005, RNX-025, RAN-017 |  | ✓ |

False-alarm cases (no truth instance): C004→TRN-002, C005→TRN-002, C017→RAN-003, C021→RAN-003, C023→RAN-003, C037→RNX-002

## full

| truth | incident | case | top-3 answer | top-1 | top-3 |
|---|---|---|---|---|---|
| SVC-004-074 | SVC-004 | C000 | RAN-020, RAN-002, RNX-001 |  |  |
| RNX-007-036 | RNX-007 | None |  |  |  |
| TRN-001-050 | TRN-001 | C001 | RNX-001, RAN-015, RAN-005 |  |  |
| RNX-008-038 | RNX-008 | C001 | RNX-001, RAN-015, RAN-005 |  |  |
| RAN-007-025 | RAN-007 | C001 | RNX-001, RAN-015, RAN-005 |  |  |
| SVC-004-068 | SVC-004 | None |  |  |  |
| RAN-002-016 | RAN-002 | C002 | RNX-001, RNX-024, RAN-002 |  | ✓ |
| TRN-002-054 | TRN-002 | C003 | TRN-002, RAN-017, RNX-020 | ✓ | ✓ |
| RAN-010-027 | RAN-010 | None |  |  |  |
| SVC-004-069 | SVC-004 | None |  |  |  |
| PWR-002-061 | PWR-002 | C006 | RAN-010, RAN-002, RAN-015 |  |  |
| RAN-010-029 | RAN-010 | C006 | RAN-010, RAN-002, RAN-015 | ✓ | ✓ |
| PWR-002-060 | PWR-002 | None |  |  |  |
| PWR-002-059 | PWR-002 | C010 | RNX-029, PWR-002, RAN-014 |  | ✓ |
| RNX-002-033 | RNX-002 | C007 | RNX-002, RAN-004, SVC-001 | ✓ | ✓ |
| SVC-004-071 | SVC-004 | C007 | RNX-002, RAN-004, SVC-001 |  |  |
| RNX-031-048 | RNX-031 | C008 | RNX-031, RNX-010, RNX-009 | ✓ | ✓ |
| RAN-004-019 | RAN-004 | C009 | RAN-004, RNX-024, RAN-013 | ✓ | ✓ |
| RAN-016-006 | RAN-016 | C014 | RNX-001, RAN-018, RAN-005 |  |  |
| RNX-029-013 | RNX-029 | C010 | RNX-029, PWR-002, RAN-014 | ✓ | ✓ |
| CMP-008-042 | CMP-008 | C011 | CMP-008, RNX-004, RAN-015 | ✓ | ✓ |
| PWR-001-010 | PWR-001 | None |  |  |  |
| SVC-004-075 | SVC-004 | None |  |  |  |
| RAN-010-028 | RAN-010 | C012 | RAN-010, RAN-002, RNX-001 | ✓ | ✓ |
| RNX-031-049 | RNX-031 | C013 | RNX-031, RNX-010, RAN-013 | ✓ | ✓ |
| PWR-001-012 | PWR-001 | None |  |  |  |
| RAN-012-030 | RAN-012 | C014 | RNX-001, RAN-018, RAN-005 |  |  |
| RNX-001-007 | RNX-001 | C015 | RNX-001, RNX-008, RNX-004 | ✓ | ✓ |
| RNX-018-043 | RNX-018 | C016 | RNX-018, CMP-008, RNX-032 | ✓ | ✓ |
| RAN-016-004 | RAN-016 | C020 | RAN-016, RNX-013, RNX-009 | ✓ | ✓ |
| TRN-001-052 | TRN-001 | C018 | TRN-001, RAN-015, RNX-001 | ✓ | ✓ |
| SVC-004-073 | SVC-004 | C018 | TRN-001, RAN-015, RNX-001 |  |  |
| RNX-018-041 | RNX-018 | C019 | RNX-018, RNX-028, RAN-003 | ✓ | ✓ |
| RNX-029-015 | RNX-029 | C022 | RNX-029, RAN-001, RNX-009 | ✓ | ✓ |
| SVC-004-072 | SVC-004 | None |  |  |  |
| RNX-025-063 | RNX-025 | C024 | RNX-027, RNX-001, RNX-025 |  | ✓ |
| RNX-027-044 | RNX-027 | C024 | RNX-027, RNX-001, RNX-025 | ✓ | ✓ |
| ENV-002-057 | ENV-002 | None |  |  |  |
| RNX-008-039 | RNX-008 | C025 | RNX-001, RNX-008, RNX-030 |  | ✓ |
| RAN-003-001 | RAN-003 | C026 | RAN-003, RNX-016, RNX-004 | ✓ | ✓ |
| TRN-002-053 | TRN-002 | C027 | TRN-002, RAN-011, SVC-002 | ✓ | ✓ |
| RNX-027-045 | RNX-027 | C029 | RNX-027, RNX-010, RNX-013 | ✓ | ✓ |
| RNX-027-046 | RNX-027 | C028 | RAN-003, RNX-004, RNX-009 |  |  |
| RAN-003-003 | RAN-003 | C028 | RAN-003, RNX-004, RNX-009 | ✓ | ✓ |
| SVC-004-070 | SVC-004 | None |  |  |  |
| RAN-007-026 | RAN-007 | C041 | RNX-001, RNX-025, RAN-005 |  |  |
| RAN-002-018 | RAN-002 | C030 | RAN-002, RNX-001, RNX-010 | ✓ | ✓ |
| RNX-002-034 | RNX-002 | C031 | RNX-002, RNX-015, RNX-004 | ✓ | ✓ |
| RNX-008-040 | RNX-008 | C032 | RNX-008, RNX-005, RNX-001 | ✓ | ✓ |
| RAN-004-021 | RAN-004 | C033 | RAN-004, RNX-025, RAN-016 | ✓ | ✓ |
| RAN-002-017 | RAN-002 | C034 | RAN-016, RAN-002, RNX-001 |  | ✓ |
| RNX-031-047 | RNX-031 | C035 | RNX-025, RNX-031, RNX-010 |  | ✓ |
| RAN-012-031 | RAN-012 | C034 | RAN-016, RAN-002, RNX-001 |  |  |
| RNX-025-064 | RNX-025 | C036 | RNX-025, RAN-005, RNX-016 | ✓ | ✓ |
| RAN-003-002 | RAN-003 | C038 | RAN-003, RNX-004, RAN-016 | ✓ | ✓ |
| RNX-001-009 | RNX-001 | C039 | RNX-001, RNX-013, RNX-010 | ✓ | ✓ |
| RNX-025-066 | RNX-025 | C040 | RNX-025, RAN-005, RAN-013 | ✓ | ✓ |
| RNX-007-037 | RNX-007 | None |  |  |  |
| RAN-012-032 | RAN-012 | C041 | RNX-001, RNX-025, RAN-005 |  |  |
| RNX-025-067 | RNX-025 | C041 | RNX-001, RNX-025, RAN-005 |  | ✓ |
| RNX-025-065 | RNX-025 | C041 | RNX-001, RNX-025, RAN-005 |  | ✓ |
| TRN-002-055 | TRN-002 | C042 | TRN-002, RNX-009, RAN-015 | ✓ | ✓ |
| TRN-001-051 | TRN-001 | C042 | TRN-002, RNX-009, RAN-015 |  |  |
| RAN-007-024 | RAN-007 | None |  |  |  |
| RAN-005-022 | RAN-005 | C043 | RNX-025, RNX-016, RNX-017 |  |  |
| RAN-016-005 | RAN-016 | C044 | RAN-016, RNX-024, RAN-013 | ✓ | ✓ |
| ENV-002-056 | ENV-002 | None |  |  |  |
| RAN-004-020 | RAN-004 | C045 | RAN-004, RNX-024, RAN-003 | ✓ | ✓ |
| PWR-001-011 | PWR-001 | None |  |  |  |
| RNX-007-035 | RNX-007 | C047 | RNX-029, RAN-001, RAN-013 |  |  |
| RAN-005-023 | RAN-005 | C046 | RNX-016, RNX-014, RAN-017 |  |  |
| ENV-002-058 | ENV-002 | None |  |  |  |
| RNX-029-014 | RNX-029 | C047 | RNX-029, RAN-001, RAN-013 | ✓ | ✓ |
| RNX-001-008 | RNX-001 | C048 | RNX-001, RNX-010, RNX-024 | ✓ | ✓ |
| RNX-025-062 | RNX-025 | C049 | RNX-025, RAN-005, RNX-016 | ✓ | ✓ |

False-alarm cases (no truth instance): C004→TRN-002, C005→TRN-002, C017→RAN-003, C021→RAN-016, C023→RAN-003, C037→RNX-002
