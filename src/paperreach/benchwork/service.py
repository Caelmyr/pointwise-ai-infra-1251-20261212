from collections import Counter

from paperreach.editions import catalog as edition_catalog
from paperreach.evidence import service as evidence
from paperreach.orders import service as orders
from paperreach.receipts import service as receipts
from paperreach.receipts.contracts import CutReceipt
from paperreach.stock import service as stock
from paperreach.values import Rejected, key, record

from . import gauge
from .contracts import Acknowledgement, Verification


def _active_evidence(db, order):
    issue = edition_catalog.active(db, order.station, order.condition)
    if issue is None:
        return None, None
    return issue, evidence.report_for(db, issue)


def preflight(db, data):
    record(data, ('order',))
    order = orders.pending(db, data['order'])
    ticket = orders.latest(db, order.order)
    balance = stock.get(db, ticket.roll)
    issue, report = _active_evidence(db, order)
    check, geometry = gauge.check(order, ticket, balance, issue, report)
    return {'ticket': ticket.payload(), 'stock': balance.payload(),
            'feed_reserve': ticket.feed_reserve, 'geometry': geometry, **check.payload()}


def probe(db, acknowledgement):
    order = orders.pending(db, acknowledgement.order)
    ticket = orders.latest(db, order.order)
    scan = gauge.check_acknowledgement(acknowledgement, ticket)
    if not scan.ready:
        return Verification(acknowledgement, order, ticket, None, scan, None, None)
    balance = stock.get(db, ticket.roll)
    issue, report = _active_evidence(db, order)
    check, geometry = gauge.check(order, ticket, balance, issue, report)
    return Verification(acknowledgement, order, ticket, balance, scan, check, geometry)


def previously_confirmed(db, acknowledgement):
    prior = receipts.find(db, acknowledgement.request)
    if prior is not None and not acknowledgement.matches(prior):
        raise Rejected('request already signed for different inputs')
    return prior


def scan_check(db, data):
    acknowledgement = Acknowledgement.from_payload(data)
    prior = previously_confirmed(db, acknowledgement)
    if prior:
        return {'ready': True, 'already_confirmed': prior.payload()}
    return probe(db, acknowledgement).payload()


def confirm(db, data):
    acknowledgement = Acknowledgement.from_payload(data)
    prior = previously_confirmed(db, acknowledgement)
    if prior:
        return prior.payload()
    result = probe(db, acknowledgement)
    if not result.scanned.ready:
        raise Rejected('scan rejected: ' + ', '.join(result.scanned.reasons))
    if not result.material.ready:
        raise Rejected('ticket blocked: ' + ', '.join(result.material.reasons))
    order, ticket, balance, geometry = (
        result.order, result.ticket, result.balance, result.geometry)
    receipt = CutReceipt(
        acknowledgement.request, order.order, ticket.plan, ticket.roll, balance.material.lot,
        balance.used, ticket.start, ticket.end, ticket.edition, ticket.seal, acknowledgement.operator,
        geometry['leader_reserve'],
    )
    stock.debit(db, balance, ticket.end)
    orders.complete(db, order.order)
    return receipts.apply(db, receipt)


def worklist(db, data):
    record(data, ('station',))
    station = key(data['station'], 'station')
    queue = orders.queue(db, {'station': station})
    rows = []
    competing = {}
    blockers = Counter()
    for order in queue['orders']:
        ident = order['order']
        _, ticket = orders.placement(db, ident)
        if ticket is None:
            blockers['no-ticket'] += 1
            rows.append({'order': ident, 'ready': False, 'reasons': ['no-ticket']})
            continue
        readiness = preflight(db, {'order': ident})
        for reason in readiness['reasons']:
            blockers[reason] += 1
        if readiness['ready']:
            competing.setdefault(ticket.roll, []).append(ident)
        rows.append({'order': ident, 'ready': readiness['ready'], 'reasons': readiness['reasons'],
                     'roll': ticket.roll, 'edition': ticket.edition, 'plan': ticket.plan})
    shared_rolls = [{'roll': roll, 'orders': contenders} for roll, contenders in sorted(competing.items())
                    if len(contenders) > 1]
    return {
        'station': station,
        'orders': rows,
        'ready_count': sum(row['ready'] for row in rows),
        'blocked_count': sum(not row['ready'] for row in rows),
        'blockers': dict(sorted(blockers.items())),
        'shared_unreserved_rolls': shared_rolls,
    }
