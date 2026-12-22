"""Test the exact rupee conversion used by the frozen historical importer."""
import unittest
from decimal import Decimal

from import_catalog import crore


class CroreTest(unittest.TestCase):
    def test_nonnegative_exact_amount(self):
        self.assertEqual(crore("6.75 cr"), 67_500_000)
        self.assertEqual(crore(Decimal("0.0000001")), 1)
        self.assertEqual(crore("1,234.25"), 12_342_500_000)
        self.assertEqual(crore(0), 0)

    def test_reject_negative_or_nonfinite_amount(self):
        for value in ("-1", "NaN", "sNaN", "Infinity", "-Infinity"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "finite nonnegative"):
                crore(value)

    def test_reject_fractional_rupee(self):
        with self.assertRaisesRegex(ValueError, "fractional rupee"):
            crore("0.00000001")


if __name__ == "__main__":
    unittest.main()
