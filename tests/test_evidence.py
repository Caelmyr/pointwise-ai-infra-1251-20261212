from workshop_case import WorkshopCase

from paperreach.operations import make_marks
from paperreach.values import Rejected


def marks(points, names):
    rows = []
    for index, pair in enumerate(points):
        rows.append({'coupon': names[index], 'condition': 'flat', 'edge': 'left', 'mark': pair[0]})
        rows.append({'coupon': names[index], 'condition': 'flat', 'edge': 'right', 'mark': pair[1]})
    return rows


class TestEvidence(WorkshopCase):
    def seal(self, ident, serial, rows):
        self.edition(ident, serial)
        self.run_action('submit', edition=ident, readings=rows)
        self.run_action('edition-seal', edition=ident)
        return self.run_action('evidence', edition=ident)

    def test_per_coupon_signed_errors_and_reserve(self):
        common = self.seal('common', 1, marks([(0, 20), (4, 24), (8, 28)], 'abc'))
        self.assertEqual(common['status'], 'qualified')
        self.assertEqual(common['feed_reserve'], 0)
        self.assertEqual([row['signed_error'] for row in common['coupons']], [0, 0, 0])
        corrected = self.seal('corrected', 2, marks([(0, 26), (4, 30), (8, 34)], 'abc'))
        self.assertEqual(corrected['status'], 'qualified')
        self.assertEqual(corrected['feed_reserve'], 6)
        self.assertEqual([row['width'] for row in corrected['coupons']], [26, 26, 26])

    def test_translation_keeps_widths_and_qualification(self):
        origin = self.seal('origin', 1, marks([(0, 26), (4, 30), (8, 34)], 'abc'))
        moved = self.seal('moved', 2, marks([(100, 126), (-4, 20), (50, 76)], 'abc'))
        self.assertEqual(moved['status'], origin['status'])
        self.assertEqual(moved['feed_reserve'], origin['feed_reserve'])
        self.assertEqual([row['width'] for row in moved['coupons']], [26, 24, 26])
        self.assertEqual([row['signed_error'] for row in moved['coupons']], [6, 4, 6])

    def test_equal_to_tolerance_still_qualifies(self):
        report = self.seal('edge', 1, marks([(0, 26), (4, 30), (8, 34)], 'abc'))
        self.assertEqual(report['status'], 'qualified')
        self.assertTrue(all(row['usable'] for row in report['coupons']))

    def test_swapped_right_endpoints_fail_despite_identical_margin_columns(self):
        self.seal('corrected', 1, marks([(0, 26), (4, 30), (8, 34)], 'abc'))
        swapped = self.seal('swapped', 2, [
            {'coupon': 'a', 'condition': 'flat', 'edge': 'left', 'mark': 0},
            {'coupon': 'a', 'condition': 'flat', 'edge': 'right', 'mark': 34},
            {'coupon': 'b', 'condition': 'flat', 'edge': 'left', 'mark': 4},
            {'coupon': 'b', 'condition': 'flat', 'edge': 'right', 'mark': 30},
            {'coupon': 'c', 'condition': 'flat', 'edge': 'left', 'mark': 8},
            {'coupon': 'c', 'condition': 'flat', 'edge': 'right', 'mark': 26},
        ])
        self.assertEqual(swapped['status'], 'review')
        self.assertIsNone(swapped['feed_reserve'])
        self.assertEqual(swapped['supporting_coupons'], 2)
        self.assertIn('error-out-of-tolerance', swapped['reasons'])
        self.assertIn('insufficient-support', swapped['reasons'])
        panel_a = self.run_action('panel', edition='corrected')
        panel_b = self.run_action('panel', edition='swapped')
        self.assertEqual(panel_a['left'], panel_b['left'])
        self.assertEqual(panel_a['right'], panel_b['right'])
        with self.assertRaisesRegex(Rejected, 'not allowed for new cutting'):
            self.run_action('edition-activate', edition='swapped')

    def test_isolated_masked_and_foreign_readings_never_support(self):
        self.edition()
        rows = marks([(0, 26), (4, 30)], 'ab')
        rows.append({'coupon': 'lonely', 'condition': 'flat', 'edge': 'left', 'mark': 9})
        rows += [
            {'coupon': 'masked', 'condition': 'flat', 'edge': 'left', 'mark': 1},
            {'coupon': 'masked', 'condition': 'flat', 'edge': 'right', 'mark': None,
             'usable': False},
            {'coupon': 'other', 'condition': 'tilted', 'edge': 'left', 'mark': 0},
            {'coupon': 'other', 'condition': 'tilted', 'edge': 'right', 'mark': 30},
        ]
        self.run_action('submit', edition='spring', readings=rows)
        self.run_action('edition-seal', edition='spring')
        report = self.run_action('evidence', edition='spring')
        self.assertEqual(report['status'], 'review')
        self.assertEqual(report['foreign_readings'], 2)
        self.assertIn('isolated-endpoint', report['reasons'])
        self.assertIn('masked-reading', report['reasons'])
        self.assertIn('insufficient-support', report['reasons'])

    def test_non_positive_width_is_rejected_per_coupon(self):
        report = self.seal('bad', 1, marks([(10, 10), (4, 30), (8, 34)], 'abc'))
        bad = report['coupons'][0]
        self.assertEqual(bad['width'], 0)
        self.assertEqual(bad['reasons'], ['non-positive-width'])
        self.assertEqual(report['status'], 'review')

    def test_narrow_only_observations_need_no_overcut_reserve(self):
        report = self.seal('narrow', 1, marks([(0, 18), (4, 22), (8, 26)], 'abc'))
        self.assertEqual(report['status'], 'qualified')
        self.assertEqual(report['feed_reserve'], 0)
        self.assertEqual([row['signed_error'] for row in report['coupons']], [-2, -2, -2])

    def test_evidence_requires_sealed_edition(self):
        self.edition()
        with self.assertRaisesRegex(Rejected, 'seal the edition'):
            self.run_action('evidence', edition='spring')

    def test_shuffled_sharded_replays_keep_the_same_evidence(self):
        self.edition()
        rows = marks([(0, 26), (4, 30), (8, 34)], 'abc')
        self.run_action('submit', edition='spring', readings=rows[::3])
        self.run_action('submit', edition='spring', readings=rows[1::3][::-1])
        self.run_action('submit', edition='spring', readings=rows[2::3])
        self.run_action('submit', edition='spring', readings=rows[:2])
        sealed = self.run_action('edition-seal', edition='spring')
        report = self.run_action('evidence', edition='spring')
        self.reopen()
        self.assertEqual(sealed, self.run_action('edition-seal', edition='spring'))
        self.assertEqual(report, self.run_action('evidence', edition='spring'))
