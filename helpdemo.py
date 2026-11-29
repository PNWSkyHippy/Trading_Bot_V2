"""Demonstrate Python help() for a module, function, class, method, and keyword.

Run this file with ``python helpdemo.py`` to display each help entry.
Python keywords are language syntax, not Python objects with docstrings;
``help("for")`` displays Python's built-in help topic for the ``for`` keyword.
"""


def greet(name: str) -> str:
    """Return a short greeting for *name*.

    Args:
        name: The person or thing to greet.

    Returns:
        A greeting string.
    """
    return f"Hello, {name}!"


class Card:
    """Represent a playing card by its rank and suit."""

    def __init__(self, rank: str, suit: str) -> None:
        """Create a card with the given *rank* and *suit*."""
        self.rank = rank
        self.suit = suit

    def describe(self) -> str:
        """Return this card's rank-and-suit description."""
        return f"{self.rank} of {self.suit}"


def show_help_examples() -> None:
    """Print help for this module's examples and Python's ``for`` keyword."""
    import sys

    print("\n--- Module ---")
    help(sys.modules[__name__])

    print("\n--- Function ---")
    help(greet)

    print("\n--- Class ---")
    help(Card)

    print("\n--- Method ---")
    help(Card.describe)

    print("\n--- Keyword: for ---")
    help("for")


if __name__ == "__main__":
    show_help_examples()
