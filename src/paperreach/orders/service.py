from paperreach.editions import service as editions
from paperreach.panel import service as panel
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


def prepare(db, data):
    request = PlanRequest.from_payload(data)
    order = pending(db, request.order)
    roll = stock.get(db, request.roll)
    if roll.material.grade != order.grade:
        raise Rejected('selected roll has the wrong paper grade')
    start, end = stock.next_span(roll, order.length)
    issue = editions.current(db, order.station, order.condition)
    if panel.inspect(db, issue).status != 'qualified':
        raise Rejected('current bench panel does not qualify')
    previous = worklist.latest(db, order.order)
    serial = 1 if previous is None else previous.plan + 1
    ticket = Ticket(order.order, serial, roll.material.roll, start, end, issue.settings.edition, issue.seal)
    if previous and (previous.payload() | {'plan': serial}) == ticket.payload():
        return previous.payload()
    worklist.write_plan(db, ticket)
    return ticket.payload()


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
