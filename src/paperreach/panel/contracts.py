from dataclasses import dataclass
from fractions import Fraction

from paperreach.values import key, record


@dataclass(frozen=True)
class Selection:
    edition: str

    @classmethod
    def from_payload(cls, data):
        record(data, ('edition',))
        return cls(key(data['edition'], 'edition'))


@dataclass(frozen=True)
class Distribution:
    count: int
    location: Fraction | None
    variance: Fraction | None
    low: int | None
    high: int | None

    def payload(self):
        return {
            'count': self.count,
            'mean': str(self.location) if self.location is not None else None,
            'population_variance': str(self.variance) if self.variance is not None else None,
            'low': self.low, 'high': self.high,
        }


@dataclass(frozen=True)
class Inspection:
    left: Distribution
    right: Distribution
    discarded: int
    nominal: int
    tolerance: int
    min_pairs: int

    @property
    def residual(self):
        if self.left.location is None or self.right.location is None:
            return None
        return self.right.location - self.left.location - self.nominal

    @property
    def status(self):
        if min(self.left.count, self.right.count) < self.min_pairs:
            return 'insufficient'
        if abs(self.residual) > self.tolerance:
            return 'review'
        return 'qualified'

    def payload(self):
        return {'left': self.left.payload(), 'right': self.right.payload(),
                'discarded': self.discarded, 'nominal': self.nominal,
                'tolerance': self.tolerance, 'support_floor': self.min_pairs,
                'mean_span_error': None if self.residual is None else str(self.residual),
                'status': self.status}
