from dataclasses import dataclass
from typing import Callable

from paperreach.benchwork import service as benchwork
from paperreach.editions import service as editions
from paperreach.evidence import service as evidence
from paperreach.orders import service as orders
from paperreach.panel import service as panel
from paperreach.receipts import service as receipts
from paperreach.stock import service as stock
from paperreach.store import transaction
from paperreach.values import Rejected


@dataclass(frozen=True)
class Action:
    verb: str
    resource: str
    handler: Callable
    mutates: bool = False

    @property
    def method(self):
        return 'POST' if self.mutates else 'GET'

    @property
    def path(self):
        return '/api/' + self.resource


WORKSHOP = (
    Action('stock-register', 'stock/register', stock.register, True),
    Action('stock-retire', 'stock/retire', stock.retire, True),
    Action('stock-detail', 'stock/detail', stock.detail),
    Action('stock', 'stock', stock.overview),
    Action('stock-fit', 'stock/fit', stock.fit),
    Action('edition-open', 'editions/open', editions.create, True),
    Action('submit', 'editions/marks', editions.upload, True),
    Action('marks', 'editions/marks', editions.marks),
    Action('coverage', 'editions/coverage', editions.coverage),
    Action('mark-changes', 'editions/mark-changes', editions.mark_changes),
    Action('edition-seal', 'editions/seal', editions.seal, True),
    Action('edition-activate', 'editions/activate', editions.activate, True),
    Action('edition', 'editions/detail', editions.reopen),
    Action('editions', 'editions', editions.timeline),
    Action('panel', 'panel', panel.show),
    Action('panel-compare', 'panel/compare', panel.compare),
    Action('evidence', 'panel/evidence', evidence.show),
    Action('order-open', 'orders/open', orders.create, True),
    Action('order', 'orders/detail', orders.show),
    Action('queue', 'orders', orders.queue),
    Action('order-fit', 'orders/fit', orders.order_fit),
    Action('prepare', 'orders/prepare', orders.prepare, True),
    Action('void', 'orders/void', orders.void, True),
    Action('preflight', 'bench/preflight', benchwork.preflight),
    Action('worklist', 'bench/worklist', benchwork.worklist),
    Action('scan-check', 'bench/scan-check', benchwork.scan_check, True),
    Action('confirm', 'bench/confirm', benchwork.confirm, True),
    Action('receipt', 'receipts/detail', receipts.show),
    Action('receipts', 'receipts', receipts.history),
    Action('reconcile', 'receipts/reconcile', receipts.reconciliation),
    Action('lot-audit', 'receipts/lot-audit', receipts.lot_audit),
    Action('order-audit', 'receipts/order-audit', receipts.order_audit),
)
BY_VERB = {action.verb: action for action in WORKSHOP}
BY_ROUTE = {(action.method, action.path): action for action in WORKSHOP}


def execute(db, verb, data):
    action = BY_VERB.get(verb)
    if action is None:
        raise Rejected(f'unknown command {verb}')
    with transaction(db, write=action.mutates):
        return action.handler(db, data)


def route_index():
    return [{'command': action.verb, 'method': action.method, 'path': action.path} for action in WORKSHOP]
