import unittest
from report_metrics import classify


class Report(unittest.TestCase):
    def test_orders_not_units(self):
        r = classify(60, 10, 50, 10, 1.7, 4, 15, 11)
        self.assertEqual((r['cost'], r['units_change']), (6, 4))
        self.assertAlmostEqual(r['change'], .2)

    def test_boundary(self):
        r = classify(0, 0, 0, 0, 2, 3)
        self.assertFalse(r['low_click'] or r['low_sale'])
        self.assertIsNone(r['cost'])

    def test_overlap(self):
        r = classify(9, 0, 10, 1, 1.99, 0)
        self.assertTrue(r['low_click'] and r['low_sale'])
        self.assertIsNone(r['change'])

    def test_missing(self):
        r = classify(9, None, 1, 1, None, None)
        self.assertIsNone(r['cost'])
        self.assertIsNone(r['low_sale'])

    def test_zero_base(self):
        self.assertIsNone(classify(2, 1, 0, 1, 3, 4)['change'])
