---
id: CHK-CHANGE-CORRELATION
name: Did a change trigger it?
inputs: [PARAM_CHANGE, NEIGHBOUR_CHANGE, SW_UPGRADE, FEATURE_ACTIVATION, LICENSE_CHANGE, RET_TILT_CHANGE, HW_REPLACEMENT, SITE_INTEGRATION, SON_ACTION, TRANSPORT_CHANGE, K8S_DEPLOYMENT, K8S_POLICY_CHANGE, SLICE_POLICY_CHANGE, MAINTENANCE_WINDOW]
used_by: [RAN-013, RAN-014, RNX-001, RAN-009, RNX-011, RNX-012, RNX-013, RNX-031, RNX-032, RNX-027, CMP-010, CMP-011, RAN-003]
---

# CHK-CHANGE-CORRELATION Did a change trigger it?

## Question
Is there a change on our side that explains the onset of this anomaly?

## Method
1. Take the onset ROP of the anomaly (the first ROP outside the baseline).
2. List change events on the same object, its parents (DU, site, CU, hub, cluster) and its first-tier neighbours from 24 h
   before onset to the onset.
3. Keep the events whose `typical_effect` window (change_events.yaml) covers the onset. Typical: a parameter change acts
   in the next 1-2 ROPs; a software upgrade acts immediately (restart) and can show behaviour changes over days.
4. Check plausibility: can this kind of change move this KPI? The incident card's probable causes say which changes
   matter (e.g. `p0-NominalPUSCH` → UL SINR and PHR; `a3-Offset` → HO KPIs; PRACH root sequence → RACH success).
5. Check the reverse: did a rollback or a later change end the anomaly?

## Reading the result
- One plausible change within its effect window → strong evidence; rank the change-driven cause first.
- Several changes at once (upgrade + parameter batch) → name all; the upgrade is the usual root.
- A plausible change but the anomaly started **before** it → the change is not the root (it may be a failed fix).
- No change → look for hardware, external or traffic causes.
- A `MAINTENANCE_WINDOW` covering the onset → explain the anomaly as planned work (SVC-004) unless it outlasts the window.

## Pitfalls
- SON changes are frequent. A single SON offset change rarely explains a large step; a SON function oscillating
  (repeated opposite changes) does.
- Change logs can miss manual CLI changes. A step in KPIs that look configuration-driven, with no logged change, is still
  worth a configuration audit (RAN-013).
