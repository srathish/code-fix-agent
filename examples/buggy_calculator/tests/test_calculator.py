"""Tests for the calculator fixture.

Two of these start red because of the seeded bugs in ``calculator.divide``
(integer division) and ``stats.maximum`` (off-by-one range). The agent's job is
to make every test here pass without touching this file.
"""

import unittest

from calculator import add, average, divide, subtract
from stats import maximum, total


class CalculatorTests(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_subtract(self):
        self.assertEqual(subtract(10, 4), 6)

    def test_divide_is_true_division(self):
        self.assertEqual(divide(7, 2), 3.5)

    def test_divide_by_zero_raises(self):
        with self.assertRaises(ZeroDivisionError):
            divide(1, 0)

    def test_average(self):
        self.assertEqual(average([2, 4, 6]), 4)


class StatsTests(unittest.TestCase):
    def test_maximum_includes_last_element(self):
        self.assertEqual(maximum([1, 2, 3, 4, 9]), 9)

    def test_maximum_in_the_middle(self):
        self.assertEqual(maximum([3, 9, 1]), 9)

    def test_maximum_empty_raises(self):
        with self.assertRaises(ValueError):
            maximum([])

    def test_total(self):
        self.assertEqual(total([1, 2, 3]), 6)


if __name__ == "__main__":
    unittest.main()
