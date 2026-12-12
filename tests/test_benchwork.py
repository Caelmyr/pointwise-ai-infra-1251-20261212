from concurrent.futures import ThreadPoolExecutor

from workshop_case import WorkshopCase

from paperreach.actions import execute
from paperreach.store import connection
from paperreach.values import Rejected


class TestBench(WorkshopCase):
    def test_acknowledgement_debits_and_closes_atomically(self):
        ticket = self.ready()
        result = self.run_action('confirm', **self.scan(ticket))
        self.assertEqual((result['prior_edge'], result['start'], result['end']), (0, 0, 40))
        self.assertEqual(self.run_action('order', order='mount')['state'], 'complete')
        self.assertEqual(self.run_action('stock-detail', roll='main')['remaining'], 40)

    def test_stale_scan_cannot_acknowledge_replacement_ticket(self):
        original = self.ready()
        self.activate('update', 2)
        self.ticket()
        readiness = self.run_action('scan-check', **self.scan(original))
        self.assertEqual(readiness['scanner']['reasons'], ['plan-superseded'])
        with self.assertRaisesRegex(Rejected, 'plan-superseded'):
            self.run_action('confirm', **self.scan(original))

    def test_frontier_is_checked_again_after_preflight(self):
        ticket = self.ready()
        self.order('other', length=15)
        competing = self.ticket('other')
        self.assertTrue(self.run_action('preflight', order='mount')['ready'])
        self.run_action('confirm', **self.scan(competing, 'other-first'))
        self.reopen()
        with self.assertRaisesRegex(Rejected, 'frontier-moved'):
            self.run_action('confirm', **self.scan(ticket))
        self.assertEqual(self.run_action('stock-detail', roll='main')['used'], 15)

    def test_roll_retired_between_ticket_and_scan_is_blocked(self):
        ticket = self.ready()
        self.run_action('stock-retire', roll='main')
        observed = self.run_action('scan-check', **self.scan(ticket))
        self.assertFalse(observed['ready'])
        self.assertEqual(observed['material']['reasons'], ['roll-retired'])

    def test_worklist_discloses_competing_unreserved_spans(self):
        self.ready()
        self.order('pending-without-ticket')
        self.order('another', length=10)
        self.ticket('another')
        result = self.run_action('worklist', station='east')
        self.assertEqual(result['ready_count'], 2)
        self.assertEqual(result['blockers'], {'no-ticket': 1})
        self.assertEqual(result['shared_unreserved_rolls'], [{'roll': 'main', 'orders': ['another', 'mount']}])

    def test_concurrent_confirmation_only_debits_one_span(self):
        first = self.ready()
        self.order('another', length=15)
        second = self.ticket('another')

        def apply(scan):
            with connection(self.path) as conn:
                try:
                    return execute(conn, 'confirm', scan)['delivered']
                except Rejected as error:
                    return str(error)

        with ThreadPoolExecutor(2) as pool:
            requests = [self.scan(first), self.scan(second, 'another-request')]
            outcome = list(pool.map(apply, requests))
        self.assertEqual(outcome.count('ticket blocked: frontier-moved'), 1)
        self.assertIn(self.run_action('stock-detail', roll='main')['used'], (15, 40))
        self.assertEqual(len(self.run_action('receipts')['receipts']), 1)

    def test_invalid_span_does_not_change_the_ledger(self):
        ticket = self.ready()
        with self.assertRaisesRegex(Rejected, 'wrong-span'):
            self.run_action('confirm', **self.scan(ticket, end=39))
        self.assertEqual(self.run_action('receipts')['receipts'], [])
        self.assertEqual(self.run_action('stock-detail', roll='main')['used'], 0)

    def test_receipt_failure_rolls_back_inventory_and_order(self):
        import sqlite3

        ticket = self.ready()
        self.db.execute('''
            CREATE TEMP TRIGGER block_receipt BEFORE INSERT ON cut_receipts
            BEGIN SELECT RAISE(ABORT, 'simulated journal refusal'); END
        ''')
        scan = self.scan(ticket)
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'journal refusal'):
            self.run_action('confirm', **scan)
        self.reopen()
        self.assertEqual(self.run_action('stock-detail', roll='main')['used'], 0)
        self.assertEqual(self.run_action('order', order='mount')['state'], 'pending')
        self.assertEqual(self.run_action('receipts')['receipts'], [])
        self.assertEqual(self.run_action('confirm', **scan)['end'], 40)

    def test_wrong_material_scan_keeps_target_ticket_valid(self):
        first = self.ready()
        self.roll('spare', 'reserve')
        bad = self.scan(first, roll='spare')
        result = self.run_action('scan-check', **bad)
        self.assertEqual(result['scanner']['reasons'], ['wrong-roll'])
        self.assertIsNone(result['stock'])
        self.assertTrue(self.run_action('preflight', order='mount')['ready'])
        signed = self.run_action('confirm', **self.scan(first))
        self.assertEqual((signed['roll'], signed['end']), ('main', 40))
        self.assertEqual(self.run_action('stock-detail', roll='spare')['used'], 0)
