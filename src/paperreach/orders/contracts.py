from dataclasses import asdict, dataclass

from paperreach.values import integer, key, label, record


@dataclass(frozen=True)
class WorkOrder:
    order: str
    station: str
    condition: str
    grade: str
    length: int
    trim_limit: int
    purpose: str

    @classmethod
    def from_payload(cls, data):
        record(data, ('order', 'station', 'condition', 'grade', 'length', 'trim_limit', 'purpose'))
        return cls(
            key(data['order'], 'order'), key(data['station'], 'station'),
            key(data['condition'], 'condition'), key(data['grade'], 'grade'),
            integer(data['length'], 'length', minimum=1, maximum=10**9),
            integer(data['trim_limit'], 'trim_limit', minimum=0, maximum=10**6),
            label(data['purpose'], 'purpose'),
        )

    def payload(self):
        return asdict(self)


@dataclass(frozen=True)
class Ticket:
    order: str
    plan: int
    roll: str
    start: int
    end: int
    edition: str
    seal: str
    feed_reserve: int = 0

    def payload(self):
        return asdict(self)


@dataclass(frozen=True)
class PlanRequest:
    order: str
    roll: str

    @classmethod
    def from_payload(cls, data):
        record(data, ('order', 'roll'))
        return cls(key(data['order'], 'order'), key(data['roll'], 'roll'))
