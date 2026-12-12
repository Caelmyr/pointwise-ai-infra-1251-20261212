from fractions import Fraction
import random

from workshop_case import WorkshopCase

from paperreach.editions.contracts import Edition
from paperreach.operations import chunks, make_marks, make_panel
from paperreach.panel.service import from_shards, summarize
from paperreach.readings.contracts import Reading
from paperreach.values import Rejected


class TestPanel(WorkshopCase):
    def test_large_offset_variance(self):
        base = 10**15
        self.activate(points=((base, base + 20), (base + 4, base + 24), (base + 8, base + 28)))
        result = self.run_action('panel', edition='spring')
        self.assertEqual(result['left']['population_variance'], '32/3')
        self.assertEqual(result['mean_span_error'], '0')
        self.assertEqual(result['status'], 'qualified')

    def test_zero_spread_is_valid(self):
        self.activate(points=((0, 20), (0, 20), (0, 20)))
        result = self.run_action('panel', edition='spring')
        self.assertEqual(result['right']['population_variance'], '0')
        self.assertEqual(result['status'], 'qualified')

    def test_all_invalid_is_insufficient(self):
        self.edition()
        marks = make_marks([(0, 20), (0, 20), (0, 20)])
        rows = [row | {'mark': None, 'usable': False} for row in marks]
        self.run_action('submit', edition='spring', readings=rows)
        self.run_action('edition-seal', edition='spring')
        result = self.run_action('panel', edition='spring')
        self.assertEqual(result['discarded'], 6)
        self.assertIsNone(result['mean_span_error'])
        self.assertEqual(result['status'], 'insufficient')

    def test_uneven_shards_and_permutation(self):
        settings, marks = make_panel(53, 83)
        baseline = summarize(marks, settings)
        random.Random(17).shuffle(marks)
        for width in (1, 3, 7, 29, len(marks)):
            with self.subTest(width=width):
                self.assertEqual(from_shards(chunks(marks, width), settings), baseline)

    def test_condition_never_contributes_to_other_panel(self):
        settings = Edition('spring', 'east', 'flat', 1, 20, 6, 1)
        marks = [Reading('id', 'flat', 'left', 100, True), Reading('id', 'flat', 'right', 121, True),
                 Reading('id', 'tilted', 'right', 16000, True)]
        self.assertEqual(summarize(marks, settings).residual, Fraction(1))

    def test_compare_discloses_both_signed_shifts(self):
        self.activate()
        self.activate('update', 2, ((2, 21), (6, 25), (10, 29)))
        report = self.run_action('panel-compare', earlier='spring', later='update')
        self.assertEqual(report['sides']['left']['shift'], '2')
        self.assertEqual(report['sides']['right']['shift'], '1')

    def test_draft_cannot_supply_panel(self):
        self.edition()
        with self.assertRaisesRegex(Rejected, 'seal the edition'):
            self.run_action('panel', edition='spring')

    def test_singleton_support_has_defined_variance(self):
        self.activate(points=((0, 20),), min_pairs=1)
        observed = self.run_action('panel', edition='spring')
        self.assertEqual(observed['left']['population_variance'], '0')
        self.assertEqual(observed['right']['mean'], '20')
        self.assertEqual(observed['status'], 'qualified')

    def test_active_panel_does_not_mix_observations_from_later_edition(self):
        old = self.activate()
        before = self.run_action('panel', edition=old['edition'])
        # The later edition fails the per-coupon cutting evidence even though its
        # margin panel still computes; it stays sealed but never becomes active.
        self.edition('unusual', 2)
        self.run_action('submit', edition='unusual',
                        readings=make_marks([(0, 907), (4, 909), (8, 911)]))
        new = self.run_action('edition-seal', edition='unusual')
        with self.assertRaisesRegex(Rejected, 'not allowed for new cutting'):
            self.run_action('edition-activate', edition='unusual')
        self.reopen()
        retained = self.run_action('panel', edition='spring')
        after = self.run_action('panel', edition=new['edition'])
        self.assertEqual(before, retained)
        self.assertNotEqual(after['mean_span_error'], retained['mean_span_error'])
        self.assertEqual(after['status'], 'review')
        self.assertEqual(self.run_action('evidence', edition='unusual')['status'], 'review')

    def test_negative_coordinates_use_the_same_physical_units(self):
        self.activate(points=((-90, -70), (-70, -49), (-49, -31)))
        observed = self.run_action('panel', edition='spring')
        self.assertEqual(observed['mean_span_error'], '-1/3')
        self.assertEqual(observed['left']['low'], -90)
        self.assertEqual(observed['right']['high'], -31)
        self.assertEqual(observed['status'], 'qualified')
