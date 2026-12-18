---
id: CHK-TRAFFIC-DISPLACEMENT
name: Did a cell's traffic move to its neighbours?
inputs: [RRC.ConnMean, RRU.PrbUsedDl, DRB.PdcpSduVolumeDL, traffic_share_vs_neighbours, far_ue_share, MM.HoPrepInterReq, MM.HoResAlloInterFail]
used_by: [RNX-001, RAN-001, RAN-002, RNX-008, RAN-009, RNX-027, PWR-001, RAN-005, RAN-015]
---

# CHK-TRAFFIC-DISPLACEMENT Did a cell's traffic move to its neighbours?

## Question
One cell lost traffic. Did the demand disappear (benign), or are its first-tier neighbours now carrying it (the cell
stopped serving)? And the reverse: a cell is congested. Is that its own growth, or traffic pushed in by a failing
neighbour?

## Method
1. Compute the cell's loss: `RRC.ConnMean` against the same hour of the previous 3 weeks.
2. Compute each first-tier neighbour's gain against its own same-hour baseline.
3. Compare the sum of gains with the loss. Weight neighbours by their HO share with the cell (the topology gives it).
4. Look at onset: the loss and the gains must start in the **same ROP**.
5. Look at distance: neighbours' `far_ue_share` and `L1M.TAAvg` rise when they serve the lost cell's area from afar.

## Reading the result
- Gains ≈ loss (50-120 %), same ROP → **displacement**: the cell stopped serving. Look for its root (outage, sleeping
  cell, TX or tilt problem).
- Gains ≈ 0 → **demand gone** (end of an event, holiday) or the whole area is affected (site or transport root).
- Congested cell with a neighbour that lost traffic at the onset of the congestion → the congestion is a **symptom**;
  the neighbour's problem is the root. Group them.
- Congested cell with no neighbour loss, gradual growth over weeks → own traffic growth (RAN-005 as root). A sharp
  one-off rise with an `EXTERNAL_EVENT` → RNX-025.

## Pitfalls
- Neighbours on another band may not take all the traffic; part of it is lost or goes to a farther layer.
- When several neighbours fail at once (site down), the second ring of cells absorbs the traffic: widen to the
  neighbours of the neighbours only to confirm, do not search further.
