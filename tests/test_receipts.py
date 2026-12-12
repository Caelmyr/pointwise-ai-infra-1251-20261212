from workshop_case import WorkshopCase

from paperreach.values import Rejected


class TestReceipt(WorkshopCase):
    def test_replay_stays_bound_to_its_original_edition(self):
        ticket = self.ready()
        scan = self.scan(ticket)
        signed = self.run_action('confirm', **scan)
        self.activate('update', 2)
        self.run_action('stock-retire', roll='main')
        self.reopen()
        self.assertEqual(self.run_action('confirm', **scan), signed)
        self.assertEqual(self.run_action('receipt', request='one'), signed)
        self.assertEqual(signed['edition'], 'spring')
        self.assertEqual(self.run_action('stock-detail', roll='main')['used'], 40)

    def test_different_payload_with_used_request_is_rejected(self):
        ticket = self.ready()
        self.run_action('confirm', **self.scan(ticket))
        with self.assertRaisesRegex(Rejected, 'different inputs'):
            self.run_action('confirm', **self.scan(ticket, operator='another'))
        self.assertEqual(len(self.run_action('receipts')['receipts']), 1)

    def test_new_request_cannot_debit_completed_order(self):
        ticket = self.ready()
        self.run_action('confirm', **self.scan(ticket))
        with self.assertRaisesRegex(Rejected, 'order is complete'):
            self.run_action('confirm', **self.scan(ticket, 'new-key'))
        self.assertEqual(self.run_action('reconcile', roll='main')['used'], 40)

    def test_reconciliation_is_per_roll_and_follows_ordered_edges(self):
        self.run_action('confirm', **self.scan(self.ready()))
        self.order('insert', length=30)
        self.run_action('confirm', **self.scan(self.ticket('insert'), 'receipt-two'))
        self.reopen()
        self.assertEqual(self.run_action('reconcile', roll='main'), {
            'roll': 'main', 'receipts': 2, 'delivered': 70, 'trimmed': 0,
            'used': 70, 'remaining': 10, 'balanced': True, 'issues': [],
        })
        history = self.run_action('receipts', roll='main')['receipts']
        self.assertEqual([cut['start'] for cut in history], [0, 40])

    def test_audit_shows_pending_receipt_then_completed(self):
        ticket = self.ready()
        self.assertIsNone(self.run_action('order-audit', order='mount')['receipt'])
        signed = self.run_action('confirm', **self.scan(ticket))
        audit = self.run_action('order-audit', order='mount')
        self.assertEqual(audit['receipt'], signed)
        self.assertTrue(audit['balanced'])

    def test_lot_audit_reconciles_both_original_and_reserve(self):
        self.run_action('confirm', **self.scan(self.ready()))
        self.roll('reserve', 'reserve', length=30)
        self.roll('other', 'reserve', lot='brown')
        rollup = self.run_action('lot-audit', lot='batch-blue', grade='rag')
        self.assertEqual(rollup['total_delivered'], 40)
        self.assertEqual(rollup['physical_remainder'], 70)
        self.assertEqual([entry['roll'] for entry in rollup['rolls']], ['main', 'reserve'])

    def test_history_uses_roll_and_order_as_intersection(self):
        self.run_action('confirm', **self.scan(self.ready()))
        self.roll('different', 'reserve')
        self.order('second', length=30)
        receipt = self.run_action('confirm', **self.scan(self.ticket('second', 'different'), 'second-id'))
        self.assertEqual(self.run_action('receipts', order='second', roll='different')['receipts'], [receipt])
        self.assertEqual(self.run_action('receipts', order='second', roll='main')['receipts'], [])

    def test_reconciliation_reports_inventory_without_corresponding_receipt(self):
        self.roll()
        self.db.execute('UPDATE rolls SET used = 8 WHERE roll = ?', ('main',))
        audit = self.run_action('reconcile', roll='main')
        self.assertFalse(audit['balanced'])
        self.assertEqual(audit['issues'], [{'stock_edge': 8, 'journal_edge': 0},
                                           {'stock_used': 8, 'journal_used': 0}])
