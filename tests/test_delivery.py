from workshop_case import WorkshopCase

from paperreach.values import Rejected


CORRECTED = ((0, 26), (4, 30), (8, 34))


class TestDelivery(WorkshopCase):
    def corrected(self, serial=2, ident='corrected'):
        return self.activate(ident, serial, CORRECTED)

    def test_prepare_on_fresh_roll_spends_leader_not_face_stock(self):
        self.roll()
        self.corrected()
        self.order(length=30)
        ticket = self.ticket()
        self.assertEqual((ticket['start'], ticket['end'], ticket['feed_reserve']), (0, 30, 6))
        receipt = self.run_action('confirm', **self.scan(ticket))
        self.assertEqual((receipt['leader_reserve'], receipt['trimmed'], receipt['delivered']),
                         (6, 0, 30))
        audit = self.run_action('reconcile', roll='main')
        self.assertEqual((audit['used'], audit['remaining'], audit['trimmed'], audit['balanced']),
                         (30, 50, 0, True))

    def test_reserve_becomes_trim_after_the_roll_is_opened(self):
        self.roll()
        self.activate()
        self.order('first', length=40)
        self.run_action('confirm', **self.scan(self.ticket('first')))
        self.order('second', length=30)
        old = self.ticket('second')
        self.assertEqual((old['start'], old['end']), (40, 70))
        self.corrected()
        self.reopen()
        blocked = self.run_action('preflight', order='second')
        self.assertFalse(blocked['ready'])
        self.assertIn('evidence-superseded', blocked['reasons'])
        self.assertIn('feed-reserve-changed', blocked['reasons'])
        new = self.ticket('second')
        self.assertEqual((new['plan'], new['start'], new['end'], new['feed_reserve']),
                         (2, 46, 76, 6))
        receipt = self.run_action('confirm', **self.scan(new, 'second-request'))
        self.assertEqual((receipt['prior_edge'], receipt['start'], receipt['trimmed'],
                          receipt['delivered'], receipt['end']), (40, 46, 6, 30, 76))
        audit = self.run_action('reconcile', roll='main')
        self.assertEqual((audit['delivered'], audit['trimmed'], audit['used'],
                          audit['remaining'], audit['balanced']), (70, 6, 76, 4, True))

    def test_trim_limit_blocks_preparation(self):
        self.roll()
        self.corrected()
        self.order('first', length=40, trim_limit=6)
        self.run_action('confirm', **self.scan(self.ticket('first')))
        self.order('second', length=30, trim_limit=5)
        with self.assertRaisesRegex(Rejected, 'trim_limit'):
            self.ticket('second')
        self.assertEqual(self.run_action('stock-detail', roll='main')['used'], 40)

    def test_order_fit_selection_order_and_operator_view(self):
        self.roll('main')
        self.roll('reserve', 'reserve', length=30)
        self.roll('backup', 'reserve', length=40)
        self.corrected()
        self.order(length=30)
        fit = self.run_action('order-fit', order='mount')
        self.assertTrue(fit['ready'])
        self.assertEqual(fit['selection'], ['main', 'backup', 'reserve'])
        main = next(item for item in fit['options'] if item['roll'] == 'main')
        self.assertEqual((main['trim'], main['leader_reserve']), (0, 6))

    def test_reserve_delivery_practice_keeps_main_remnant(self):
        self.roll('main')
        self.roll('reserve', 'reserve', length=30)
        self.activate()
        self.order('first', length=40)
        self.run_action('confirm', **self.scan(self.ticket('first')))
        self.corrected()
        self.order('second', length=30)
        ticket = self.run_action('prepare', order='second', roll='reserve')
        self.assertEqual((ticket['roll'], ticket['start'], ticket['end']), ('reserve', 0, 30))
        receipt = self.run_action('confirm', **self.scan(ticket, 'reserve-request'))
        self.assertEqual((receipt['leader_reserve'], receipt['trimmed']), (6, 0))
        self.assertEqual(self.run_action('stock-detail', roll='main')['remaining'], 40)
        self.assertEqual(self.run_action('reconcile', roll='reserve')['remaining'], 0)

    def test_intervening_cut_invalidates_previously_correct_span(self):
        self.roll('extra', length=100)
        self.corrected()
        self.order('target', length=30)
        ticket = self.ticket('target', 'extra')
        self.order('interloper', length=20)
        interloper = self.ticket('interloper', 'extra')
        self.run_action('confirm', **self.scan(interloper, 'interloper-request'))
        stale = self.run_action('scan-check', **self.scan(ticket, 'stale-request'))
        self.assertFalse(stale['ready'])
        self.assertIn('frontier-moved', stale['material']['reasons'])
        with self.assertRaisesRegex(Rejected, 'frontier-moved'):
            self.run_action('confirm', **self.scan(ticket, 'stale-request'))
        fresh = self.ticket('target', 'extra')
        self.assertEqual((fresh['plan'], fresh['start'], fresh['end']), (2, 26, 56))
        # A fresh request number cannot revive the old coordinates.
        with self.assertRaisesRegex(Rejected, 'plan-superseded'):
            self.run_action('confirm', **self.scan(ticket, 'another-request'))
        receipt = self.run_action('confirm', **self.scan(fresh, 'target-request'))
        self.assertEqual((receipt['start'], receipt['end'], receipt['trimmed']), (26, 56, 6))
        self.assertEqual(self.run_action('reconcile', roll='extra')['used'], 56)

    def test_completed_order_rejects_new_request_without_second_debit(self):
        ticket = self.ready()
        scan = self.scan(ticket)
        first = self.run_action('confirm', **scan)
        with self.assertRaisesRegex(Rejected, 'order is complete'):
            self.run_action('confirm', **{**scan, 'request': 'new-key'})
        self.assertEqual(self.run_action('stock-detail', roll='main')['used'], 40)
        self.assertEqual(self.run_action('receipt', request='one'), first)

    def test_pending_order_without_material_keeps_its_place(self):
        self.roll(length=20)
        self.activate()
        self.order(length=30)
        with self.assertRaisesRegex(Rejected, 'does not fit'):
            self.ticket()
        self.assertEqual(self.run_action('order', order='mount')['state'], 'pending')
        self.assertEqual(self.run_action('stock-detail', roll='main')['used'], 0)

    def test_historical_evidence_stays_queryable_after_supersession(self):
        common = self.activate()
        corrected = self.corrected()
        self.assertNotEqual(common['seal'], corrected['seal'])
        history = self.run_action('evidence', edition='spring')
        self.assertEqual(history['feed_reserve'], 0)
        active = self.run_action('editions', station='east', condition='flat')
        self.assertEqual(active['active'], 'corrected')
        self.run_action('panel', edition='spring')

    def test_legacy_database_migrates_and_keeps_old_receipts(self):
        # Build a database with the original schema (no reserve columns).
        from paperreach.store import install as install_schema
        self.db.close()
        import sqlite3
        raw = sqlite3.connect(self.path)
        raw.execute('BEGIN IMMEDIATE')
        raw.executescript('''
            DROP TABLE cut_receipts;
            DROP TABLE cutting_tickets;
            CREATE TABLE cutting_tickets (
                "order" TEXT NOT NULL, plan INTEGER NOT NULL, roll TEXT NOT NULL,
                start INTEGER NOT NULL, end INTEGER NOT NULL,
                edition TEXT NOT NULL, seal TEXT NOT NULL, PRIMARY KEY ("order", plan));
            CREATE TABLE cut_receipts (
                request TEXT PRIMARY KEY, "order" TEXT NOT NULL UNIQUE, plan INTEGER NOT NULL,
                roll TEXT NOT NULL, lot TEXT NOT NULL, prior_edge INTEGER NOT NULL,
                start INTEGER NOT NULL, end INTEGER NOT NULL, edition TEXT NOT NULL,
                seal TEXT NOT NULL, operator TEXT NOT NULL,
                UNIQUE (roll, prior_edge), UNIQUE (roll, end));
        ''')
        raw.commit()
        raw.close()
        self.reopen()
        install_schema(self.db)
        columns = {row['name'] for row in self.db.execute('PRAGMA table_info(cut_receipts)')}
        self.assertIn('leader_reserve', columns)
        columns = {row['name'] for row in self.db.execute('PRAGMA table_info(cutting_tickets)')}
        self.assertIn('feed_reserve', columns)
        # New work after migration uses the reserve columns end to end.
        self.roll()
        self.corrected()
        self.order(length=30)
        ticket = self.ticket()
        receipt = self.run_action('confirm', **self.scan(ticket))
        self.assertEqual(receipt['leader_reserve'], 6)
        self.assertEqual(self.run_action('reconcile', roll='main')['balanced'], True)
