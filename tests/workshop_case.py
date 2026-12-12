from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from paperreach.actions import execute
from paperreach.operations import make_marks
from paperreach.store import connection, install


class WorkshopCase(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.path = Path(folder) / 'workshop.sqlite'
        self.reopen()
        install(self.db)

    def reopen(self):
        if hasattr(self, 'db'):
            self.db.close()
        self.db = self.enterContext(connection(self.path))

    def run_action(self, verb, **data):
        return execute(self.db, verb, data)

    def roll(self, ident='main', kind='working', **changes):
        fields = {'roll': ident, 'grade': 'rag', 'lot': 'batch-blue', 'length': 80,
                  'leader': 6, 'kind': kind}
        return self.run_action('stock-register', **(fields | changes))

    def edition(self, ident='spring', serial=1, **changes):
        fields = {'edition': ident, 'station': 'east', 'condition': 'flat', 'serial': serial,
                  'nominal': 20, 'tolerance': 6, 'min_pairs': 3}
        return self.run_action('edition-open', **(fields | changes))

    def activate(self, ident='spring', serial=1, points=((0, 20), (4, 24), (8, 28)), **changes):
        self.edition(ident, serial, **changes)
        marks = make_marks(points, changes.get('condition', 'flat'))
        self.run_action('submit', edition=ident, readings=marks)
        self.run_action('edition-seal', edition=ident)
        return self.run_action('edition-activate', edition=ident)

    def order(self, ident='mount', length=40, **changes):
        fields = {'order': ident, 'station': 'east', 'condition': 'flat', 'grade': 'rag',
                  'length': length, 'trim_limit': 6, 'purpose': 'mount backing'}
        return self.run_action('order-open', **(fields | changes))

    def ticket(self, ident='mount', roll='main'):
        return self.run_action('prepare', order=ident, roll=roll)

    def scan(self, ticket, request='one', **changes):
        fields = {key: ticket[key] for key in ('order', 'plan', 'roll', 'start', 'end')}
        return fields | {'request': request, 'operator': 'desk'} | changes

    def ready(self):
        self.roll()
        self.activate()
        self.order()
        return self.ticket()
