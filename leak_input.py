"""
===============================================================================
ENGR 13000 Fall 2026

Program Description
    Read a GTOTrainer JSON export and validate the selected preflop or
    postflop decision rows before analysis.

Assignment Information
    Assignment:     Individual Project 4
    File:           leak_input.py
    Author:         Ching Hei Christopher Wai (waic)
    Team ID:        17

Collaborators and AI Assistance
    Individual project. Claude assisted with planning and documentation.
    Codex assisted with front end HTML development and generated the sample
    player-type JSON exports used for testing.

ACADEMIC INTEGRITY STATEMENT
    AI assistance is disclosed above. The student is responsible for reviewing,
    testing, validating, and explaining the submitted work. The final report
    documents how AI output was used and evaluated.
===============================================================================
"""

import json
from dataclasses import dataclass
from pathlib import Path

RANKS = "AKQJT98765432"
# The 169 starting hands in 13x13 grid order: pairs on the diagonal,
# suited hands above it, offsuit hands below it.
HANDS = tuple(
    a + b if i == j else a + b + "s" if i < j else b + a + "o"
    for i, a in enumerate(RANKS)
    for j, b in enumerate(RANKS)
)


@dataclass(frozen=True)
class Decision:
    """One validated decision. loss and mix are None when the export omits them."""
    spot: str
    hand: str
    grade: str
    picked: str
    favorite: str
    loss: float | None
    mix: tuple[float, float] | None


def load_decisions(path: Path, phase: str) -> list[Decision]:
    """Read an export and return the validated decisions for one phase."""
    # utf-8-sig also accepts files saved with a byte-order mark.
    with path.open(encoding="utf-8-sig") as source:
        data = json.load(source)
    key = {"preflop": "log", "postflop": "plog"}[phase]
    if not isinstance(data, dict) or not any(name in data for name in ("log", "plog")):
        raise ValueError("Expected a GTOTrainer export containing log or plog.")
    rows = data.get(key, [])
    if not isinstance(rows, list):
        raise ValueError(f"{key} must be an array of decisions.")

    decisions = []
    for index, row in enumerate(rows, 1):
        try:
            decisions.append(parse_decision(row, phase))
        except ValueError as error:
            # Name the row so the user can find it in the file.
            raise ValueError(f"{key} row {index}: {error}") from error
    return decisions


def parse_decision(row, phase: str) -> Decision:
    """Check one raw export row and return it as a Decision."""
    if not isinstance(row, list) or len(row) < 5:
        raise ValueError("Expected at least five decision fields.")
    spot, hand, grade, picked, favorite = row[:5]
    if not all(isinstance(value, str) and value.strip() for value in row[:5]):
        raise ValueError("Expected nonempty text for the first five fields.")
    if grade not in ("great", "ok", "bad"):
        raise ValueError("Grade must be great, ok, or bad.")
    if phase == "preflop":
        # game/stack/hero/node, plus the opponent when there is one
        parts = spot.split("/")
        if len(parts) not in (4, 5) or not all(parts) or hand not in HANDS:
            raise ValueError("Invalid preflop spot key or starting hand.")

    loss = row[5] if len(row) > 5 else None
    # type() rather than isinstance() so true/false are rejected (bool is an int).
    # The upper bound keeps the sum finite even for a full export.
    if loss is not None and (type(loss) not in (int, float) or not 0 <= loss <= 1e300):
        raise ValueError("Big blinds lost must be a finite nonnegative number or null.")

    mix = row[6] if len(row) > 6 else None  # solver [fold %, bet/raise %]
    if mix is not None:
        if (not isinstance(mix, list) or len(mix) != 2
                or not all(type(value) in (int, float) and 0 <= value for value in mix)
                or mix[0] > 100
                or sum(mix) > 101):
            raise ValueError("Solver mix must contain valid fold and bet/raise percentages.")
        # Rounded solver actions can sum to 101% when combined into bet/raise.
        mix = (mix[0], min(mix[1], 100 - mix[0]))
    return Decision(spot, hand, grade, picked, favorite, loss, mix)
