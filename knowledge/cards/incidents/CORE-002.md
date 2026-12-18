---
id: CORE-002
name: UPF / gateway failure
role: root
domain: CORE
source: "NeMo core_gateway_failure_recovery"
scope: region
sla_minutes: 15
thin: true
evidence:
  kpis: [n3_loss_rate, dl_ue_thp]
  counters: [DRB.GTPUPathFailure, GTP.InDataOctNgUgNB, GTP.InDataPktPacketLossN3gNB]
  alarms: [UPF_UNREACHABLE, NGU_PATH_FAILURE]
  changes: []
  telemetry: []
signature:
  - {name: UPF_UNREACHABLE, expect: present}
  - {name: GTP.InDataOctNgUgNB, expect: drop}
causes: []
effects: [SIG-004, SVC-002, SVC-003, RAN-019]
confused_with: [SIG-004, RNX-020]
checks: [CHK-SITE-COMMON-MODE]
---

# CORE-002 UPF / gateway failure

*Boundary card (thin).*

## What it is
A UPF fails or becomes unreachable. Every gNB that uses it loses the user plane for those sessions (SIG-004 on each of
them) until sessions move to another UPF.

## Fingerprint
- **Decisive:** `UPF_UNREACHABLE` / `NGU_PATH_FAILURE` on **many gNBs toward the same UPF** at the same time; N3 volume
  collapses; signalling up.

## Reading guide (reversed SOP)
**Step 1. Verify gateway alarm** (SOP: query_alarm) — outcomes: *Gateway unreachable*; *GTP path failure*; *User plane down*.
**Step 2. Check gateway status** (SOP: query_resource_health) — outcomes: *Gateway fault*; *Processing overload*; *Interface down*.
**Step 3. Check GTP paths** (SOP: verify_signaling_path) — outcomes: *GTP-C path down*; *GTP-U path down*; *Echo timeout*.
**Step 4. Attempt gateway restart** (SOP: execute_remote_action).
**Step 5. Trigger gateway failover** (SOP: execute_remote_action).
**Step 6. Redirect traffic** (SOP: apply_configuration).
**Step 7. Notify affected services** (SOP: query_external_factors).
**Step 8. Escalate to core team** (SOP: create_trouble_ticket).
**Step 9. Verify gateway recovery** (SOP: verify_recovery) — outcomes: *Gateway recovered*; *Running on standby*; *Recovery in progress*.

## Telling it apart
- SIG-004 at one gNB: its transport or CU-UP. CORE-002: many gNBs toward one UPF.

## Cascade
- SIG-004 on every gNB → SVC-002, SVC-003, RAN-019.

## Evidence to cite
- The UPF and the gNBs that lost N3 together.
