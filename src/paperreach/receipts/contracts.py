from dataclasses import asdict, dataclass

from paperreach.values import key, record


@dataclass(frozen=True)
class CutReceipt:
    request: str
    order: str
    plan: int
    roll: str
    lot: str
    prior_edge: int
    start: int
    end: int
    edition: str
    seal: str
    operator: str
    leader_reserve: int = 0

    @property
    def trimmed(self):
        return self.start - self.prior_edge

    @property
    def delivered(self):
        return self.end - self.start

    def payload(self):
        return {**asdict(self), 'trimmed': self.trimmed, 'delivered': self.delivered}


@dataclass(frozen=True)
class Search:
    roll: str | None
    order: str | None

    @classmethod
    def from_payload(cls, data):
        record(data, (), ('roll', 'order'))
        return cls(key(data['roll'], 'roll') if 'roll' in data else None,
                   key(data['order'], 'order') if 'order' in data else None)
