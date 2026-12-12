from workshop_case import WorkshopCase

from paperreach.values import Rejected


class TestStock(WorkshopCase):
    def test_registration_is_idempotent(self):
        first = self.roll()
        self.assertEqual(first, self.roll())
        self.assertEqual(first['remaining'], 80)
        self.assertEqual(first['used'], 0)

    def test_label_conflict_does_not_replace_material(self):
        self.roll()
        with self.assertRaisesRegex(Rejected, 'different material'):
            self.roll(length=70)
        self.assertEqual(self.run_action('stock-detail', roll='main')['length'], 80)

    def test_fit_keeps_each_roll_independent(self):
        self.roll(length=30)
        self.roll('second', length=30)
        response = self.run_action('stock-fit', grade='rag', piece=50)
        self.assertEqual(response['options'], [])
        exact = self.run_action('stock-fit', grade='rag', piece=30)
        self.assertEqual([entry['end'] for entry in exact['options']], [30, 30])

    def test_retirement_retains_roll_but_withdraws_capacity(self):
        self.roll()
        retired = self.run_action('stock-retire', roll='main')
        result = self.run_action('stock')
        self.assertTrue(retired['retired'])
        self.assertEqual(result['rolls'], [retired])
        self.assertEqual(result['working_available'], 0)

    def test_reserve_options_are_grade_filtered(self):
        self.roll('reserve', 'reserve', length=30)
        self.roll('different', 'reserve', grade='wood')
        result = self.run_action('stock-fit', grade='rag', piece='30', kind='reserve')
        self.assertEqual(result['options'][0]['remaining_after'], 0)
        self.assertEqual([entry['roll'] for entry in result['options']], ['reserve'])

    def test_noninteger_length_fails_before_new_state(self):
        with self.assertRaises(Rejected):
            self.roll(length=True)
        self.assertEqual(self.run_action('stock')['rolls'], [])

    def test_registration_replay_never_restocks_cut_stock(self):
        self.run_action('confirm', **self.scan(self.ready()))
        self.reopen()
        balance = self.roll()
        self.assertEqual((balance['used'], balance['remaining']), (40, 40))

    def test_fit_starts_from_committed_edge_and_never_advertises_retired_roll(self):
        first = self.ready()
        self.run_action('confirm', **self.scan(first))
        self.roll('candidate')
        self.run_action('stock-retire', roll='candidate')
        options = self.run_action('stock-fit', grade='rag', piece=40)['options']
        self.assertEqual(options, [{'roll': 'main', 'kind': 'working', 'lot': 'batch-blue',
                                    'start': 40, 'end': 80, 'remaining_after': 0}])
