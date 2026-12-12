from .contracts import Decision


def check(order, ticket, balance):
    reasons = []
    material = balance.material
    if balance.retired:
        reasons.append('roll-retired')
    if material.grade != order.grade:
        reasons.append('grade-mismatch')
    if ticket.start != balance.used:
        reasons.append('frontier-moved')
    if ticket.end > material.length:
        reasons.append('past-roll-end')
    if ticket.end - ticket.start != order.length:
        reasons.append('wrong-piece-length')
    return Decision(not reasons, tuple(reasons))


def check_acknowledgement(request, ticket):
    reasons = []
    if request.plan != ticket.plan:
        reasons.append('plan-superseded')
    if request.roll != ticket.roll:
        reasons.append('wrong-roll')
    if (request.span.start, request.span.end) != (ticket.start, ticket.end):
        reasons.append('wrong-span')
    return Decision(not reasons, tuple(reasons))
