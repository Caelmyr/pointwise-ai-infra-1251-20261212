from dataclasses import dataclass

from paperreach.orders.contracts import Ticket, WorkOrder
from paperreach.stock.contracts import Balance, Span
from paperreach.values import integer, key, record


@dataclass(frozen=True)
class Acknowledgement:
    request: str
    order: str
    plan: int
    roll: str
    span: Span
    operator: str

    @classmethod
    def from_payload(cls, data):
        record(data, ('request', 'order', 'plan', 'roll', 'start', 'end', 'operator'))
        return cls(
            key(data['request'], 'request'), key(data['order'], 'order'),
            integer(data['plan'], 'plan', minimum=1), key(data['roll'], 'roll'),
            Span.from_payload(data['start'], data['end']), key(data['operator'], 'operator'),
        )

    def matches(self, receipt):
        return (
            self.order == receipt.order and self.plan == receipt.plan and self.roll == receipt.roll
            and self.span.start == receipt.start and self.span.end == receipt.end
            and self.operator == receipt.operator
        )


@dataclass(frozen=True)
class Decision:
    ready: bool
    reasons: tuple[str, ...]

    def payload(self):
        return {'ready': self.ready, 'reasons': list(self.reasons)}


@dataclass(frozen=True)
class Verification:
    acknowledgement: Acknowledgement
    order: WorkOrder
    ticket: Ticket
    balance: Balance | None
    scanned: Decision
    material: Decision | None
    geometry: dict | None = None

    @property
    def ready(self):
        return self.scanned.ready and self.material is not None and self.material.ready

    def payload(self):
        return {
            'request': self.acknowledgement.request,
            'ticket': self.ticket.payload(),
            'stock': self.balance.payload() if self.balance else None,
            'scanner': self.scanned.payload(),
            'material': self.material.payload() if self.material else None,
            'geometry': self.geometry,
            'ready': self.ready,
        }
