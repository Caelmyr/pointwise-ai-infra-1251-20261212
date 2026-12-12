from paperreach.stock import service as stock
from paperreach.values import Rejected

from .contracts import Decision


def check(order, ticket, balance, active_issue, evidence_report):
    """Re-validate a ticket against the live ledger and the active evidence.

    The ticket's span is recomputed from the current roll frontier every time,
    so a span that was correct when the ticket was prepared is rejected once the
    frontier moves. The sealed evidence used by the ticket must still be the
    active qualified edition of this station and condition.
    """
    reasons = []
    material = balance.material
    if balance.retired:
        reasons.append('roll-retired')
    if material.grade != order.grade:
        reasons.append('grade-mismatch')
    if active_issue is None:
        reasons.append('no-active-evidence')
    elif active_issue.seal != ticket.seal or active_issue.settings.edition != ticket.edition:
        reasons.append('evidence-superseded')
        if evidence_report is not None and evidence_report.status == 'qualified' \
                and evidence_report.feed_reserve != ticket.feed_reserve:
            reasons.append('feed-reserve-changed')
    elif evidence_report is None or evidence_report.status != 'qualified':
        reasons.append('evidence-unqualified')
    geometry = None
    if not balance.retired:
        try:
            geometry = stock.planned_cut(balance, order.length, ticket.feed_reserve)
        except Rejected:
            reasons.append('past-roll-end')
        if geometry is not None:
            if geometry['trim'] > order.trim_limit:
                reasons.append('trim-limit-exceeded')
            if geometry['start'] != ticket.start or geometry['end'] != ticket.end:
                reasons.append('frontier-moved')
    if ticket.end - ticket.start != order.length:
        reasons.append('wrong-piece-length')
    return Decision(not reasons, tuple(reasons)), geometry


def check_acknowledgement(request, ticket):
    reasons = []
    if request.plan != ticket.plan:
        reasons.append('plan-superseded')
    if request.roll != ticket.roll:
        reasons.append('wrong-roll')
    if (request.span.start, request.span.end) != (ticket.start, ticket.end):
        reasons.append('wrong-span')
    return Decision(not reasons, tuple(reasons))
