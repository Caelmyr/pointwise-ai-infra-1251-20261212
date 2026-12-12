from dataclasses import dataclass


@dataclass(frozen=True)
class CouponEvidence:
    """One coupon's two-endpoint proof. A coupon carries its own placement zero."""

    coupon: str
    complete: bool
    usable: bool
    left: int | None
    right: int | None
    width: int | None
    error: int | None
    reasons: tuple[str, ...]

    def payload(self):
        return {
            'coupon': self.coupon,
            'complete': self.complete,
            'usable': self.usable,
            'left': self.left,
            'right': self.right,
            'width': self.width,
            'signed_error': self.error,
            'reasons': list(self.reasons),
        }


@dataclass(frozen=True)
class EvidenceReport:
    edition: str
    seal: str | None
    condition: str
    nominal: int
    tolerance: int
    min_pairs: int
    status: str
    feed_reserve: int | None
    supporting_coupons: int
    complete_coupons: int
    foreign_readings: int
    coupons: tuple[CouponEvidence, ...]
    reasons: tuple[str, ...]

    def payload(self):
        return {
            'edition': self.edition,
            'seal': self.seal,
            'condition': self.condition,
            'nominal': self.nominal,
            'tolerance': self.tolerance,
            'min_pairs': self.min_pairs,
            'status': self.status,
            'feed_reserve': self.feed_reserve,
            'supporting_coupons': self.supporting_coupons,
            'complete_coupons': self.complete_coupons,
            'foreign_readings': self.foreign_readings,
            'coupons': [coupon.payload() for coupon in self.coupons],
            'reasons': list(self.reasons),
        }
