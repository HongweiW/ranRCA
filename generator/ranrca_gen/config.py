"""Generator parameters. Everything that shapes the synthetic network lives here.

Role in ranRCA: the knobs of brief decision 6 (medium network, 4 weeks, 15-min ROPs). The manifest stores the config,
and the harness reads rop_min, start, days, holidays and quiet_days from it.
"""
from dataclasses import dataclass, field, asdict


@dataclass
class Config:
    """All generator parameters; incidents and confounders map a type to how many instances to place."""
    name: str = "net1"
    seed: int = 7
    start: str = "2026-11-02"          # a Monday
    days: int = 28
    rop_min: int = 15
    quiet_days: int = 7                # no injected incident before this day: baseline history
    n_sites: int = 40
    n_hubs: int = 4
    n28_sites: int = 10
    mimo_share: float = 0.3
    vran_sites: int = 10
    chained_share: float = 0.2
    generator_share: float = 0.3
    holidays: list = field(default_factory=lambda: ["2026-11-11"])
    incidents: dict = field(default_factory=lambda: {
        "RAN-003": 4, "RAN-016": 4, "RNX-001": 5, "PWR-001": 5, "RNX-029": 6})
    confounders: dict = field(default_factory=lambda: {
        "RNX-025": 6, "SVC-004": 8, "RNX-030": 5, "benign_change": 60, "alarm_noise": 150, "site_visit": 12})

    @property
    def rops_per_day(self):
        """ROPs per day (96 at 15 min)."""
        return 24 * 60 // self.rop_min

    @property
    def T(self):
        """Number of ROPs in the whole network period."""
        return self.days * self.rops_per_day

    def to_dict(self):
        """The config as a dict for manifest.json."""
        return asdict(self)


# M3: every simulated incident type, 3 instances each (2 for the area-wide and long ones)
WIDE = {"RAN-003": 3, "RAN-016": 3, "RNX-001": 3, "PWR-001": 3, "RNX-029": 3,
        "RAN-002": 3, "RAN-004": 3, "RAN-005": 2, "RAN-007": 3, "RAN-010": 3, "RAN-012": 3, "RNX-002": 2,
        "RNX-007": 3, "RNX-008": 3, "RNX-018": 3, "RNX-027": 3, "RNX-031": 3, "TRN-001": 3, "TRN-002": 3,
        "ENV-002": 3, "PWR-002": 3}
