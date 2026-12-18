---
id: CORE-001
name: AMF overload
role: root
domain: CORE
source: "NeMo core_mme_amf_overload_mitigation"
scope: region
sla_minutes: 15
thin: true
evidence:
  kpis: [rrc_setup_sr, drb_accessibility, ng_setup_sr, paging_discard_rate]
  counters: [UECNTX.ConnEstabAtt, UECNTX.ConnEstabSucc, RRC.ConnEstabAtt, RRC.ConnEstabFailCause, PAG.ReceivedNbrCnInitiated]
  alarms: [AMF_OVERLOAD, NG_LINK_DOWN]
  changes: [EXTERNAL_EVENT]
  telemetry: []
signature:
  - {name: AMF_OVERLOAD, expect: present}
  - {name: UECNTX.ConnEstabSucc, expect: drop}
causes: [RNX-028]
effects: [SVC-001, SVC-003, SIG-001, RNX-015]
confused_with: [RNX-019, RNX-028, SIG-001, RNX-015]
checks: [CHK-SITE-COMMON-MODE]
---

# CORE-001 AMF overload

*Boundary card (thin).*

## What it is
The AMF serving the region is overloaded (signalling storm, mass re-registration after an outage, a single misbehaving
gNB or UE population). It sends overload start to gNBs, which then reject or deprioritise new access. From the RAN side:
access failures on **many gNBs at once** with healthy radio.

## Fingerprint
- **Decisive:** `AMF_OVERLOAD` received by many gNBs, and context setup success (`UECNTX.ConnEstabSucc` / `UECNTX.ConnEstabAtt`)
  falling on all of them at the same time, while radio KPIs are normal.
- Typical trigger: a large outage recovering (mass re-registration), a special event, or RNX-028 (a signalling storm).

## Reading guide (reversed SOP)
**Step 1. Verify MME/AMF alarm** (SOP: query_alarm) — outcomes: *CPU overload*; *Memory high*; *Session capacity exceeded*; *Signaling storm*.
**Step 2. Check node status** (SOP: query_resource_health) — outcomes: *CPU > 80 %*; *Sessions near limit*; *Message queue building*.
**Step 3. Analyze traffic pattern** (SOP: query_performance) — outcomes: *Attach storm detected* (after an outage: rank the
outage too); *Paging flood*; *Normal peak traffic*; *Single eNB causing load* (RNX-028 at that gNB).
**Step 4. Enable overload controls** (SOP: apply_configuration).
**Step 5. Redistribute load** (SOP: execute_remote_action).
**Step 6. Scale out MME/AMF** (SOP: orchestrate_workload).
**Step 7. Escalate to core team** (SOP: create_trouble_ticket).
**Step 8. Verify load status** (SOP: verify_recovery) — outcomes: *Load normalized*; *Overload controlled*; *Capacity added*.

## Telling it apart
- RNX-019 CU-CP overload: one CU, its own CPU high. CORE-001: many gNBs, AMF alarm.

## Cascade
- SVC-001/SVC-003 region-wide; extreme cases NG drops (SIG-001).

## Evidence to cite
- Overload indication; how many gNBs; access failures with normal radio; the trigger.
