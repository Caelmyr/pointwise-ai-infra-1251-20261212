"""Per-coupon cutting evidence.

A trial cut is proven only by two usable endpoints of the same coupon, the same
edition and the same working condition. Each coupon carries its own placement
zero, so translating both readings of a coupon together never changes the
proven width or the edition's conclusion. Margin columns can look identical
between two editions while the per-coupon pairings do not; those statistics
stay available through the diagnostic panel, but cutting uses this evidence.
"""
from paperreach.editions import service as editions
from paperreach.readings import service as readings
from paperreach.values import Rejected, record

from .contracts import CouponEvidence, EvidenceReport


def _coupon(coupon, edges, nominal, tolerance):
    left_row = edges.get('left')
    right_row = edges.get('right')
    left = left_row.mark if left_row is not None and left_row.usable else None
    right = right_row.mark if right_row is not None and right_row.usable else None
    reasons = []
    if left_row is None or right_row is None:
        reasons.append('isolated-endpoint')
    elif left is None or right is None:
        reasons.append('masked-reading')
    if not reasons:
        width = right - left
        error = width - nominal
        if width <= 0:
            reasons.append('non-positive-width')
        elif abs(error) > tolerance:
            reasons.append('error-out-of-tolerance')
        return CouponEvidence(coupon, True, not reasons, left, right, width, error, tuple(reasons))
    return CouponEvidence(coupon, not reasons, False, left, right, None, None, tuple(reasons))


def evaluate(issue, marks):
    settings = issue.settings
    own = tuple(mark for mark in marks if mark.condition == settings.condition)
    foreign = len(marks) - len(own)
    grouped = {}
    for mark in own:
        grouped.setdefault(mark.coupon, {})[mark.edge] = mark
    coupons = tuple(_coupon(coupon, grouped[coupon], settings.nominal, settings.tolerance)
                    for coupon in sorted(grouped))
    supporting = tuple(coupon for coupon in coupons if coupon.usable)
    reasons = []
    if any(coupon.reasons == ('isolated-endpoint',) for coupon in coupons):
        reasons.append('isolated-endpoint')
    if any('masked-reading' in coupon.reasons for coupon in coupons):
        reasons.append('masked-reading')
    if any('non-positive-width' in coupon.reasons for coupon in coupons):
        reasons.append('non-positive-width')
    if any('error-out-of-tolerance' in coupon.reasons for coupon in coupons):
        reasons.append('error-out-of-tolerance')
    if foreign:
        reasons.append('foreign-condition')
    if len(supporting) < settings.min_pairs:
        reasons.append('insufficient-support')
    if reasons:
        status = 'review'
        reserve = None
    else:
        status = 'qualified'
        overcut = max((coupon.error for coupon in supporting if coupon.error > 0), default=0)
        reserve = overcut
    return EvidenceReport(
        settings.edition, issue.seal, settings.condition, settings.nominal,
        settings.tolerance, settings.min_pairs, status, reserve, len(supporting),
        sum(coupon.complete for coupon in coupons), foreign, coupons, tuple(reasons),
    )


def report_for(db, issue):
    if issue.seal is None:
        raise Rejected('seal the edition before requesting evidence')
    marks = readings.read(db, issue.settings.edition)
    return evaluate(issue, marks)


def show(db, data):
    record(data, ('edition',))
    issue = editions.get(db, data['edition'])
    if issue.seal is None:
        raise Rejected('seal the edition before requesting evidence')
    return report_for(db, issue).payload()
