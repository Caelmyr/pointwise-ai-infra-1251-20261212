from workshop_case import WorkshopCase

from paperreach.operations import make_marks
from paperreach.values import Rejected


class TestReading(WorkshopCase):
    def test_duplicate_across_and_within_uploads(self):
        self.edition()
        marks = make_marks([(0, 20)])
        upload = self.run_action('submit', edition='spring', readings=marks + marks[:1])
        self.assertEqual((upload['inserted'], upload['duplicates']), (2, 1))
        replay = self.run_action('submit', edition='spring', readings=marks)
        self.assertEqual((replay['inserted'], replay['duplicates']), (0, 2))

    def test_conflict_rolls_back_other_marks(self):
        self.edition()
        marks = make_marks([(0, 20), (4, 24)])
        self.run_action('submit', edition='spring', readings=marks[:1])
        with self.assertRaisesRegex(Rejected, 'conflicting mark'):
            self.run_action('submit', edition='spring', readings=marks[1:] + [marks[0] | {'mark': 1}])
        observed = self.run_action('marks', edition='spring')['readings']
        self.assertEqual(observed, [marks[0] | {'usable': True}])

    def test_masks_and_noncontiguous_coupons_in_coverage(self):
        self.edition()
        marks = make_marks([(0, 20), (4, 24), (8, 28)])
        marks[1].update(usable=False, mark=None)
        del marks[2]
        result = self.run_action('submit', edition='spring', readings=marks[::-1])
        self.assertEqual(result['inserted'], 5)
        coverage = self.run_action('coverage', edition='spring')['coverage']['flat']
        self.assertEqual(coverage, {'seen': 3, 'complete': 1, 'left_only': ['c0000'],
                                    'right_only': ['c0001'], 'unusable': []})

    def test_same_mark_identity_in_other_condition_is_distinct(self):
        self.edition()
        flat = make_marks([(0, 20)])
        warped = make_marks([(10, 30)], 'warped')
        self.run_action('submit', edition='spring', readings=flat + warped)
        result = self.run_action('marks', edition='spring', condition='flat')
        self.assertEqual([row['condition'] for row in result['readings']], ['flat', 'flat'])

    def test_no_writes_to_sealed_snapshots(self):
        issue = self.activate()
        with self.assertRaisesRegex(Rejected, 'sealed'):
            self.run_action('submit', edition='spring', readings=make_marks([(0, 20)]))
        self.assertEqual(self.run_action('edition', edition='spring')['seal'], issue['seal'])

    def test_mark_changes_account_for_replacements_and_missing_rows(self):
        self.activate()
        self.activate('update', 2, ((0, 20), (4, 29)))
        result = self.run_action('mark-changes', earlier='spring', later='update')
        self.assertEqual(result['identical'], 3)
        self.assertEqual([entry['before']['mark'] for entry in result['changed']], [24])
        self.assertEqual([entry['mark'] for entry in result['removed']], [8, 28])

    def test_unusable_null_survives_reopen(self):
        self.edition()
        row = {'coupon': 'segment', 'condition': 'flat', 'edge': 'left', 'usable': False, 'mark': None}
        self.run_action('submit', edition='spring', readings=[row])
        self.reopen()
        self.assertEqual(self.run_action('marks', edition='spring')['readings'], [row])

    def test_three_left_and_three_right_spread_over_different_coupons(self):
        self.edition()
        marks = make_marks([(0, 20), (4, 24), (8, 28)])
        for row in marks:
            if row['edge'] == 'right':
                row['coupon'] += '-other'
        self.run_action('submit', edition='spring', readings=marks)
        summary = self.run_action('coverage', edition='spring')['coverage']['flat']
        self.assertEqual(summary['complete'], 0)
        self.assertEqual(len(summary['left_only']), 3)
        self.assertEqual(len(summary['right_only']), 3)
