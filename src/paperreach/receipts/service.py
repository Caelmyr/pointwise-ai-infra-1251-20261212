from paperreach.orders import service as orders
from paperreach.stock import service as stock
from paperreach.values import Rejected, key, record

from . import journal
from .contracts import Search

SCHEMA = journal.SCHEMA


def find(db, request):
    return journal.find(db, key(request, 'request'))


def show(db, data):
    record(data, ('request',))
    receipt = find(db, data['request'])
    if receipt is None:
        raise Rejected('receipt does not exist')
    return receipt.payload()


def apply(db, receipt):
    journal.store(db, receipt)
    return receipt.payload()


def history(db, data):
    query = Search.from_payload(data)
    if query.order:
        result = journal.by_order(db, query.order)
        rows = (result,) if result is not None else ()
    else:
        rows = journal.list_on(db, query.roll)
    return {'receipts': [receipt.payload() for receipt in rows
                         if query.roll is None or receipt.roll == query.roll]}


def reconciliation(db, data):
    record(data, ('roll',))
    roll = stock.get(db, data['roll'])
    cursor = 0
    delivered = trimmed = count = 0
    issues = []
    for receipt in journal.list_on(db, roll.material.roll):
        if receipt.prior_edge != cursor:
            issues.append({'request': receipt.request, 'expected_prior_edge': cursor,
                           'recorded_prior_edge': receipt.prior_edge})
        if receipt.lot != roll.material.lot:
            issues.append({'request': receipt.request, 'expected_lot': roll.material.lot,
                           'recorded_lot': receipt.lot})
        cursor = receipt.end
        delivered += receipt.delivered
        trimmed += receipt.trimmed
        count += 1
    if cursor != roll.used:
        issues.append({'stock_edge': roll.used, 'journal_edge': cursor})
    if delivered + trimmed != roll.used:
        issues.append({'stock_used': roll.used, 'journal_used': delivered + trimmed})
    return {'roll': roll.material.roll, 'receipts': count, 'delivered': delivered,
            'trimmed': trimmed, 'used': roll.used, 'remaining': roll.remaining,
            'balanced': not issues, 'issues': issues}


def lot_audit(db, data):
    record(data, ('lot',), ('grade',))
    lot = key(data['lot'], 'lot')
    query = {'grade': data['grade']} if 'grade' in data else {}
    entries = []
    for roll in stock.overview(db, query)['rolls']:
        if roll['lot'] == lot:
            entries.append(reconciliation(db, {'roll': roll['roll']}))
    if not entries:
        raise Rejected('no rolls from the requested lot')
    return {
        'lot': lot,
        'rolls': entries,
        'physical_remainder': sum(entry['remaining'] for entry in entries),
        'total_delivered': sum(entry['delivered'] for entry in entries),
        'total_trimmed': sum(entry['trimmed'] for entry in entries),
        'balanced': all(entry['balanced'] for entry in entries),
    }


def order_audit(db, data):
    record(data, ('order',))
    order, state = orders.get(db, data['order'])
    receipt = journal.by_order(db, order.order)
    if receipt is None:
        return {'order': order.order, 'state': state, 'receipt': None,
                'balanced': state != 'complete', 'issues': ['missing-receipt'] if state == 'complete' else []}
    issues = []
    if state != 'complete':
        issues.append('open-order-with-acknowledgement')
    if receipt.delivered != order.length:
        issues.append('delivered-length-mismatch')
    if receipt.trimmed > order.trim_limit:
        issues.append('trim-limit-exceeded')
    item = stock.get(db, receipt.roll)
    if item.material.grade != order.grade:
        issues.append('paper-grade-mismatch')
    if item.used < receipt.end:
        issues.append('receipt-beyond-stock-edge')
    return {
        'order': order.order, 'state': state, 'receipt': receipt.payload(),
        'balanced': not issues, 'issues': issues,
    }
