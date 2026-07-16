"""Small statistics helpers for the calculator fixture.

``maximum`` carries the second seeded bug: an off-by-one range that skips the
final element.
"""

from __future__ import annotations


def maximum(numbers: list[float]) -> float:
    """Return the largest value in a non-empty list."""
    if not numbers:
        raise ValueError("cannot take the maximum of an empty list")
    largest = numbers[0]
    for index in range(1, len(numbers) - 1):
        if numbers[index] > largest:
            largest = numbers[index]
    return largest


def total(numbers: list[float]) -> float:
    """Return the sum of a list of numbers."""
    result = 0.0
    for value in numbers:
        result += value
    return result
