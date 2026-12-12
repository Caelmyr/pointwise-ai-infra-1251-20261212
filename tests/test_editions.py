from workshop_case import WorkshopCase

from paperreach.operations import make_marks
from paperreach.values import Rejected


class TestEdition(WorkshopCase):
    def test_sealing_precedes_activation(self):
        self.edition()
        with self.assertRaisesRegex(Rejected, 'sealed edition'):
            self.run_action('edition-activate', edition='spring')
        self.assertIsNone(self.run_action('editions', station='east', condition='flat')['active'])

    def test_activation_and_scope_survive_reopen(self):
        old = self.activate()
        current = self.activate('update', 2)
        alternate = self.activate('angled', 1, condition='angled')
        self.reopen()
        timeline = self.run_action('editions', station='east', condition='flat')
        self.assertEqual(timeline, {'active': 'update', 'editions': [old, current]})
        self.assertEqual(self.run_action('editions', station='east', condition='angled')['editions'], [alternate])

    def test_old_snapshot_retains_settings_after_activation(self):
        old = self.activate(tolerance=2)
        changed = self.activate('update', 2, tolerance=6)
        self.assertNotEqual(old['seal'], changed['seal'])
        self.assertEqual(self.run_action('edition', edition='spring'), old)
        with self.assertRaisesRegex(Rejected, 'later edition'):
            self.run_action('edition-activate', edition='spring')

    def test_seal_is_canonical_across_shard_and_arrival_order(self):
        self.edition()
        marks = make_marks([(0, 20), (4, 24), (8, 28)])
        self.run_action('submit', edition='spring', readings=marks[::2])
        self.run_action('submit', edition='spring', readings=marks[::-2])
        first = self.run_action('edition-seal', edition='spring')
        self.assertEqual(first['rows'], 6)
        self.reopen()
        self.assertEqual(first, self.run_action('edition-seal', edition='spring'))

    def test_seal_needs_own_condition(self):
        self.edition()
        self.run_action('submit', edition='spring', readings=make_marks([(0, 20)], 'tilted'))
        with self.assertRaisesRegex(Rejected, 'no marks for its condition'):
            self.run_action('edition-seal', edition='spring')

    def test_duplicate_serial_scoped_to_station_and_condition(self):
        self.edition()
        with self.assertRaisesRegex(Rejected, 'serial is already'):
            self.edition('similar')
        other = self.edition('other', station='west')
        self.assertEqual(other['serial'], 1)

    def test_reject_scope_change_when_comparing_marks(self):
        self.activate()
        self.activate('west-regime', 1, station='west')
        with self.assertRaisesRegex(Rejected, 'different calibration scopes'):
            self.run_action('mark-changes', earlier='spring', later='west-regime')

    def test_last_draft_and_sealed_future_do_not_become_current(self):
        first = self.activate()
        self.edition('candidate', 3)
        self.run_action('submit', edition='candidate', readings=make_marks([(2, 22)]))
        sealed = self.run_action('edition-seal', edition='candidate')
        self.edition('more-recent-draft', 4)
        self.reopen()
        timeline = self.run_action('editions', station='east', condition='flat')
        self.assertEqual(timeline['active'], first['edition'])
        self.assertEqual(timeline['editions'][1], sealed)
        self.assertIsNone(timeline['editions'][2]['seal'])

    def test_snapshot_fingerprint_covers_invalid_readings_and_settings(self):
        original = self.activate()
        self.edition('different', 2)
        marks = make_marks([(0, 20), (4, 24), (8, 28)])
        marks[-1]['usable'] = False
        self.run_action('submit', edition='different', readings=marks)
        revised = self.run_action('edition-seal', edition='different')
        self.assertNotEqual(revised['seal'], original['seal'])
        self.assertEqual(revised['rows'], original['rows'])
