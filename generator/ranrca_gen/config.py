"""Generator parameters. Everything that shapes the synthetic network lives here."""
from dataclasses import dataclass, field, asdict


@dataclass
class Config:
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
        return 24 * 60 // self.rop_min

    @property
    def T(self):
        return self.days * self.rops_per_day

    def to_dict(self):
        return asdict(self)
