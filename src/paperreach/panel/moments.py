from dataclasses import dataclass
from fractions import Fraction

from .contracts import Distribution, Inspection


@dataclass
class Moments:
    anchor: int = 0
    count: int = 0
    centered_sum: int = 0
    centered_square_sum: int = 0
    low: int | None = None
    high: int | None = None

    def push(self, value):
        if self.count == 0:
            self.anchor = value
            self.low = value
            self.high = value
        shift = value - self.anchor
        self.centered_sum += shift
        self.centered_square_sum += shift * shift
        self.count += 1
        self.low = min(self.low, value)
        self.high = max(self.high, value)

    def merge(self, other):
        if other.count == 0:
            return
        if self.count == 0:
            self.anchor = other.anchor
            self.low = other.low
            self.high = other.high
        delta = other.anchor - self.anchor
        self.centered_square_sum += (other.centered_square_sum + 2 * delta * other.centered_sum
                                     + other.count * delta * delta)
        self.centered_sum += other.centered_sum + other.count * delta
        self.count += other.count
        self.low = min(self.low, other.low)
        self.high = max(self.high, other.high)

    def distribution(self):
        if not self.count:
            return Distribution(0, None, None, None, None)
        location = self.anchor + Fraction(self.centered_sum, self.count)
        variance = Fraction(self.centered_square_sum * self.count - self.centered_sum**2, self.count**2)
        return Distribution(self.count, location, variance, self.low, self.high)


class Margins:
    def __init__(self):
        self.left = Moments()
        self.right = Moments()
        self.discarded = 0

    def push(self, reading):
        if not reading.usable:
            self.discarded += 1
            return
        series = self.left if reading.edge == 'left' else self.right
        series.push(reading.mark)

    def merge(self, other):
        self.left.merge(other.left)
        self.right.merge(other.right)
        self.discarded += other.discarded

    def report(self, settings):
        return Inspection(self.left.distribution(), self.right.distribution(), self.discarded,
                          settings.nominal, settings.tolerance, settings.min_pairs)
