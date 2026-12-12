from dataclasses import asdict, dataclass

from paperreach.values import integer, key, record


@dataclass(frozen=True)
class Edition:
    edition: str
    station: str
    condition: str
    serial: int
    nominal: int
    tolerance: int
    min_pairs: int

    @classmethod
    def from_payload(cls, data):
        record(data, ('edition', 'station', 'condition', 'serial', 'nominal', 'tolerance', 'min_pairs'))
        return cls(
            key(data['edition'], 'edition'), key(data['station'], 'station'),
            key(data['condition'], 'condition'), integer(data['serial'], 'serial', minimum=1),
            integer(data['nominal'], 'nominal', minimum=1, maximum=10**6),
            integer(data['tolerance'], 'tolerance', minimum=0, maximum=10**4),
            integer(data['min_pairs'], 'min_pairs', minimum=1, maximum=20000),
        )

    @property
    def scope(self):
        return self.station, self.condition

    def payload(self):
        return asdict(self)


@dataclass(frozen=True)
class Issue:
    settings: Edition
    seal: str | None
    rows: int

    def payload(self):
        return {**self.settings.payload(), 'seal': self.seal, 'rows': self.rows,
                'sealed': self.seal is not None}
