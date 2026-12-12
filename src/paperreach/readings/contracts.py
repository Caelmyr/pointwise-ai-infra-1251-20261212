from dataclasses import asdict, dataclass

from paperreach.values import Rejected, boolean, integer, key, record


@dataclass(frozen=True)
class Reading:
    coupon: str
    condition: str
    edge: str
    mark: int | None
    usable: bool

    @classmethod
    def from_payload(cls, data):
        record(data, ('coupon', 'condition', 'edge', 'mark'), ('usable',))
        edge = data['edge']
        if edge not in ('left', 'right'):
            raise Rejected('edge must be left or right')
        usable = boolean(data.get('usable', True), 'usable')
        mark = data['mark']
        if usable or mark is not None:
            mark = integer(mark, 'mark')
        return cls(key(data['coupon'], 'coupon'), key(data['condition'], 'condition'), edge, mark, usable)

    @property
    def identity(self):
        return self.condition, self.coupon, self.edge

    def payload(self):
        return asdict(self)


@dataclass(frozen=True)
class Upload:
    edition: str
    readings: tuple[Reading, ...]

    @classmethod
    def from_payload(cls, data):
        record(data, ('edition', 'readings'))
        raw = data['readings']
        if not isinstance(raw, list) or not 1 <= len(raw) <= 20000:
            raise Rejected('readings must be a list of 1–20000 marks')
        readings = tuple(Reading.from_payload(item) for item in raw)
        return cls(key(data['edition'], 'edition'), readings)
