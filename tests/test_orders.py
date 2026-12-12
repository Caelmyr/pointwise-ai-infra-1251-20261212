from workshop_case import WorkshopCase

from paperreach.values import Rejected


class TestOrder(WorkshopCase):
    def test_ticket_captures_scope_and_seal(self):
        self.roll()
        issue = self.activate()
        self.order()
        ticket = self.ticket()
        self.assertEqual(ticket['edition'], issue['edition'])
        self.assertEqual(ticket['seal'], issue['seal'])
        self.assertEqual((ticket['start'], ticket['end']), (0, 40))
        self.assertEqual(ticket, self.ticket())
        self.assertEqual(self.run_action('stock-detail', roll='main')['used'], 0)

    def test_fresh_plan_can_replace_older_draft(self):
        original = self.ready()
        self.activate('update', 2)
        revised = self.ticket()
        result = self.run_action('order', order='mount')
        self.assertEqual(revised['plan'], 2)
        self.assertEqual(result['plans'], [original, revised])

    def test_wrong_grade_cannot_be_reassigned(self):
        self.roll(grade='cotton')
        self.activate()
        self.order()
        with self.assertRaisesRegex(Rejected, 'wrong paper grade'):
            self.ticket()

    def test_underweight_evidence_cannot_open_ticket(self):
        self.roll()
        # One coupon can never satisfy the configured floor of three coupons.
        with self.assertRaisesRegex(Rejected, 'not allowed for new cutting'):
            self.activate(points=((0, 20),))
        self.assertEqual(self.run_action('editions', station='east', condition='flat')['active'], None)
        self.order()
        with self.assertRaisesRegex(Rejected, 'no active edition'):
            self.ticket()
        self.assertEqual(self.run_action('order', order='mount')['plans'], [])

    def test_pending_can_be_voided_without_debit(self):
        self.ready()
        result = self.run_action('void', order='mount')
        self.assertEqual(result['state'], 'void')
        self.assertEqual(len(result['plans']), 1)
        with self.assertRaisesRegex(Rejected, 'is void'):
            self.ticket()
        self.assertEqual(self.run_action('stock-detail', roll='main')['used'], 0)

    def test_overlong_piece_does_not_open_ticket(self):
        self.roll(length=29)
        self.activate()
        self.order(length=30)
        with self.assertRaisesRegex(Rejected, 'does not fit'):
            self.ticket()

    def test_completed_order_leaves_pending_list(self):
        ticket = self.ready()
        self.run_action('confirm', **self.scan(ticket))
        self.assertEqual(self.run_action('queue', station='east')['orders'], [])
        finished = self.run_action('queue', station='east', state='complete')['orders']
        self.assertEqual([entry['order'] for entry in finished], ['mount'])

    def test_out_of_scope_station_has_no_current_evidence(self):
        self.roll()
        self.activate()
        self.order(station='west')
        with self.assertRaisesRegex(Rejected, 'no active edition'):
            self.ticket()
        self.assertEqual(self.run_action('order', order='mount')['plans'], [])

    def test_switching_stock_preserves_both_issuance_records(self):
        first = self.ready()
        self.roll('different', 'reserve', length=40)
        second = self.ticket(roll='different')
        self.assertEqual(second['plan'], first['plan'] + 1)
        self.assertEqual(second['start'], 0)
        self.assertEqual(second['end'], 40)
        self.assertEqual(self.run_action('order', order='mount')['plans'], [first, second])
        self.assertEqual([item['used'] for item in self.run_action('stock')['rolls']], [0, 0])
