from dataclasses import asdict, dataclass

from paperreach.values import Rejected, integer, key, record


@dataclass(frozen=True)
class Roll:
    roll: str
    grade: str
    lot: str
    length: int
    leader: int
    kind: str

    @classmethod
    def from_payload(cls, data):
        record(data, ('roll', 'grade', 'lot', 'length', 'leader', 'kind'))
        kind = data['kind']
        if kind not in ('working', 'reserve'):
            raise Rejected('kind must be working or reserve')
        return cls(
            key(data['roll'], 'roll'), key(data['grade'], 'grade'), key(data['lot'], 'lot'),
            integer(data['length'], 'length', minimum=1, maximum=10**9),
            integer(data['leader'], 'leader', minimum=0, maximum=10**6), kind,
        )


@dataclass(frozen=True)
class Balance:
    material: Roll
    used: int
    retired: bool

    @property
    def remaining(self):
        return self.material.length - self.used

    def payload(self):
        return {**asdict(self.material), 'used': self.used,
                'remaining': self.remaining, 'retired': self.retired}


@dataclass(frozen=True)
class Span:
    start: int
    end: int

    @classmethod
    def from_payload(cls, start, end):
        start = integer(start, 'start', minimum=0, maximum=10**9)
        end = integer(end, 'end', minimum=1, maximum=10**9)
        if start >= end:
            raise Rejected('end must lie after start')
        return cls(start, end)

    @property
    def length(self):
        return self.end - self.start


@dataclass(frozen=True)
class FitRequest:
    grade: str
    piece: int
    kind: str | None

    @classmethod
    def from_payload(cls, data):
        record(data, ('grade', 'piece'), ('kind',))
        kind = data.get('kind')
        if kind is not None and kind not in ('working', 'reserve'):
            raise Rejected('kind must be working or reserve')
        raw_piece = data['piece']
        if isinstance(raw_piece, str) and raw_piece.isascii() and raw_piece.isdigit() and len(raw_piece) <= 10:
            raw_piece = int(raw_piece)
        return cls(key(data['grade'], 'grade'),
                   integer(raw_piece, 'piece', minimum=1, maximum=10**9), kind)
