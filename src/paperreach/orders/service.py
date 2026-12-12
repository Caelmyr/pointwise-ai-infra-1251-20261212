from paperreach.editions import service as editions
from paperreach.evidence import service as evidence
from paperreach.stock import service as stock
from paperreach.values import Rejected, key, record

from . import worklist
from .contracts import PlanRequest, Ticket, WorkOrder

SCHEMA = worklist.SCHEMA


def get(db, ident):
    result = worklist.find(db, key(ident, 'order'))
    if result is None:
        raise Rejected(f'unknown order {ident}')
    return result


def create(db, data):
    order = WorkOrder.from_payload(data)
    existing = worklist.find(db, order.order)
    if existing:
        if existing[0] != order:
            raise Rejected('order already has different requirements')
    else:
        worklist.insert(db, order)
    return show(db, {'order': order.order})


def pending(db, ident):
    order, state = get(db, ident)
    if state != 'pending':
        raise Rejected(f'order is {state}')
    return order


def show(db, data):
    record(data, ('order',))
    order, state = get(db, data['order'])
    return {**order.payload(), 'state': state, 'plans': worklist.history(db, order.order)}


def queue(db, data):
    record(data, ('station',), ('state',))
    station = key(data['station'], 'station')
    state = data.get('state', 'pending')
    if state not in ('pending', 'complete', 'void'):
        raise Rejected('unknown work order state')
    rows = worklist.list_for(db, station, state)
    return {'station': station, 'state': state, 'orders': [dict(row) for row in rows]}


def active_evidence(db, order):
    """Only the active qualified edition of this station and condition can cut."""
    issue = editions.current(db, order.station, order.condition)
    report = evidence.report_for(db, issue)
    if report.status != 'qualified':
        raise Rejected('current bench evidence does not qualify: ' + ', '.join(report.reasons))
    return issue, report


def prepare(db, data):
    request = PlanRequest.from_payload(data)
    order = pending(db, request.order)
    roll = stock.get(db, request.roll)
    if roll.material.grade != order.grade:
        raise Rejected('selected roll has the wrong paper grade')
    issue, report = active_evidence(db, order)
    reserve = report.feed_reserve
    geometry = stock.planned_cut(roll, order.length, reserve)
    if geometry['trim'] > order.trim_limit:
        raise Rejected(
            f"feed reserve needs {geometry['trim']} mm of trim but trim_limit is {order.trim_limit}")
    previous = worklist.latest(db, order.order)
    serial = 1 if previous is None else previous.plan + 1
    ticket = Ticket(order.order, serial, roll.material.roll, geometry['start'], geometry['end'],
                    issue.settings.edition, issue.seal, reserve)
    if previous and (previous.payload() | {'plan': serial}) == ticket.payload():
        return previous.payload()
    worklist.write_plan(db, ticket)
    return ticket.payload()


def order_fit(db, data):
    """Read-only view of every currently confirmable roll for a pending order.

    Selection order is deterministic: working rolls before reserve rolls, then
    rolls whose registered leader covers the reserve (no face trim), then less
    trim, then more remaining length, then the roll identifier.
    """
    record(data, ('order',))
    order = pending(db, data['order'])
    try:
        issue, report = active_evidence(db, order)
    except Rejected as blocked:
        return {'order': order.order, 'ready': False, 'reasons': [str(blocked)],
                'evidence': None, 'options': [], 'selection': []}
    options = []
    for balance in stock.balances_for_grade(db, order.grade):
        if balance.retired:
            continue
        try:
            geometry = stock.planned_cut(balance, order.length, report.feed_reserve)
        except Rejected:
            continue
        if geometry['trim'] > order.trim_limit:
            continue
        options.append({
            'roll': balance.material.roll, 'kind': balance.material.kind,
            'lot': balance.material.lot, 'start': geometry['start'], 'end': geometry['end'],
            'trim': geometry['trim'], 'leader_reserve': geometry['leader_reserve'],
            'remaining_after': geometry['remaining_after'],
        })
    ranked = sorted(options, key=lambda item: (
        0 if item['kind'] == 'working' else 1, 0 if item['trim'] == 0 else 1,
        item['trim'], -item['remaining_after'], item['roll']))
    return {
        'order': order.order, 'ready': bool(ranked),
        'reasons': [] if ranked else ['no-fitting-material'],
        'evidence': {'edition': issue.settings.edition, 'seal': issue.seal,
                     'feed_reserve': report.feed_reserve, 'status': report.status},
        'options': options, 'selection': [item['roll'] for item in ranked],
    }


def placement(db, ident):
    order, _ = get(db, ident)
    return order, worklist.latest(db, order.order)


def latest(db, ident):
    ticket = worklist.latest(db, ident)
    if ticket is None:
        raise Rejected('order has no cutting ticket')
    return ticket


def complete(db, ident):
    if not worklist.resolve(db, ident, 'complete'):
        raise Rejected('order can no longer be completed')


def void(db, data):
    record(data, ('order',))
    order = pending(db, data['order'])
    worklist.resolve(db, order.order, 'void')
    return show(db, data)
