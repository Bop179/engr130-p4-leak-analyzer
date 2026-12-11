"""
===============================================================================
ENGR 13000 Fall 2026

Program Description
    Analyze GTOTrainer decisions, rank recurring mistakes, and write an
    HTML report with accuracy, mistake costs, and confidence intervals.

Assignment Information
    Assignment:     Individual Project 4
    File:           analyze.py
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

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from html import escape
from math import sqrt
from pathlib import Path

from leak_input import HANDS, RANKS, Decision, load_decisions

AGGRESSIVE = {"Bet", "Raise", "Allin"}
# GTOTrainer's preflop node codes and the action each one faces.
FACING = {
    "FACINGRFI": "open",
    "FACINGLIMP": "limp",
    "LIMP_FACING2B": "raise",
    **{f"FACING{size}B": f"{size}-bet" for size in range(3, 7)},
    **{f"LIMP_FACING{size}B": f"{size}-bet" for size in range(3, 7)},
}
# Two-opponent nodes: the first and second opponent's actions.
MULTIWAY = {
    "FACINGRFI_CALL": ("open", "call"),
    "FACING3B_COLD": ("open", "3-bet"),
    "FACINGSQZ": ("call", "squeeze"),
    "FACINGSQZ_CALLER": ("open", "squeeze"),
    "FACINGC4B": ("3-bet", "cold 4-bet"),
    "FACINGC4B_3B": ("open", "cold 4-bet"),
}


@dataclass
class Situation:
    """Mistake count, 95% interval and recorded loss for one situation."""
    label: str
    count: int
    mistakes: int
    low: float
    high: float
    loss: float | None
    flagged: bool
    correction: str


def wilson_interval(mistakes: int, count: int) -> tuple[float, float]:
    """Return the 95% Wilson score interval for a mistake rate.

    Wilson rather than rate ± 1.96·SE because it stays within 0-1 and
    behaves well for the small groups most situations have.
    """
    rate = mistakes / count
    z = 1.959963984540054  # 95% two-sided
    scale = 1 + z**2 / count
    center = (rate + z**2 / (2 * count)) / scale
    half = z * sqrt(rate * (1 - rate) / count + z**2 / (4 * count**2)) / scale
    # Pin the exact endpoints so rounding can't give -1e-17 or 1.0000001.
    return (center - half if mistakes else 0.0,
            center + half if mistakes < count else 1.0)


def hand_category(hand: str) -> str:
    """Group a starting hand (e.g. "T9s") into a category such as "suited connector"."""
    a, b = hand[:2]
    suited = hand.endswith("s")
    gap = RANKS.index(b) - RANKS.index(a) - 1  # ranks between the two cards
    if a == b:
        # AA-JJ, TT-77, 66-22
        return ("premium pair", "medium pair", "small pair")[min(RANKS.index(a) // 4, 2)]
    if a == "A":
        if suited and b in "5432":
            return "suited wheel ace"
        return "suited ace" if suited else "offsuit ace"
    if b in "KQJT":
        return "suited broadway hand" if suited else "offsuit broadway hand"
    if suited:
        if gap == 0:
            return "suited connector"
        if gap <= 3:
            return f"suited {('one', 'two', 'three')[gap - 1]}-gapper"
        rank = {"K": "king", "Q": "queen", "J": "jack"}.get(a, "non-connected")
        return f"suited {rank} hand"
    return {0: "offsuit connector", 1: "offsuit one-gapper"}.get(gap, "weak offsuit hand")


def situation_label(row: Decision, phase: str) -> str:
    """Return the readable label decisions are grouped by."""
    if phase == "postflop":
        return f"{row.spot} · {row.hand}"
    # opponent is [] for 4-part keys and [name] for 5-part keys
    game, stack, *opponent, hero, node = row.spot.split("/")
    if node == "RFI":
        play = f"{hero} open"
    elif opponent and node in MULTIWAY and "+" in opponent[0]:
        first, second = opponent[0].split("+", 1)
        first_action, second_action = MULTIWAY[node]
        play = f"{hero} vs {first} {first_action} + {second} {second_action}"
    else:
        faced = " ".join((*opponent, FACING.get(node, node)))
        play = f"{hero} vs {faced}"
    return f"{game} {stack} · {play} · {hand_category(row.hand)}"


def mistake_type(row: Decision, phase: str) -> str:
    """Name the mistake by comparing the chosen action with the solver's favorite."""
    if row.picked == row.favorite:
        return "Wrong size"
    if row.favorite == "Fold":
        if phase == "postflop":
            return "Continuing when you should fold"
        action = "Raising" if row.picked in AGGRESSIVE else "Calling"
        return f"{action} hands that should fold"
    if row.picked == "Fold":
        return "Folding hands that should continue"
    if row.favorite == "Check":
        return "Betting when you should check"
    if row.picked == "Check":
        return "Checking when you should bet"
    if row.favorite == "Call":
        return "Raising when you should call"
    if row.picked == "Call":
        return "Calling when you should raise"
    return "Wrong size" if phase == "postflop" else "Shoving vs raising mix-ups"


def rank_situations(rows: list[Decision], phase: str) -> list[Situation]:
    """Group decisions by situation, flag leaks and rank them by recorded loss.

    A situation is flagged when the low end of its interval is above the
    overall mistake rate, so a few unlucky hands are not enough.
    """
    if not rows:
        return []
    baseline = sum(row.grade == "bad" for row in rows) / len(rows)
    groups = defaultdict(list)
    for row in rows:
        groups[situation_label(row, phase)].append(row)

    results = []
    for label, group in groups.items():
        mistakes = [row for row in group if row.grade == "bad"]
        low, high = wilson_interval(len(mistakes), len(group))
        losses = [row.loss for row in group if row.grade != "great" and row.loss is not None]
        corrections = Counter(
            "Right action, wrong size" if row.picked == row.favorite
            else f"You {row.picked} → solver {row.favorite}".replace("Allin", "All-in")
            for row in mistakes
        )
        results.append(Situation(
            label, len(group), len(mistakes), low, high,
            sum(losses) if losses else None, low > baseline,
            corrections.most_common(1)[0][0] if corrections else "",
        ))
    # Flagged first, then known loss before unknown, highest loss first.
    return sorted(results, key=lambda spot: (
        not spot.flagged, spot.loss is None, -(spot.loss or 0), -spot.mistakes, spot.label
    ))


def bar(label: str, fraction: float, value: str, color: str = "", tip: str = "") -> str:
    """Return the HTML for one labeled horizontal bar."""
    return (f'<div class="row" title="{escape(tip)}"><span>{escape(label)}</span>'
            f'<i class="track" aria-hidden="true"><b class="{color}" style="width:{fraction:.2%}"></b></i>'
            f'<span class="value">{escape(value)}</span></div>')


def cost_section(rows: list[Decision], phase: str) -> str:
    """Return the "Cost of mistakes" section: recorded loss per mistake type."""
    groups = defaultdict(list)
    for row in rows:
        if row.grade != "great":
            groups[mistake_type(row, phase)].append(row)
    if not groups:
        return "<h3>Cost of mistakes</h3><p class='muted'>No close decisions or mistakes.</p>"

    favorite_counts = Counter(row.favorite for row in rows)
    recorded = {}
    for label, group in groups.items():
        losses = [row.loss for row in group if row.loss is not None]
        recorded[label] = sum(losses) if losses else None
    largest = max((cost or 0 for cost in recorded.values()), default=0)
    total = sum(cost or 0 for cost in recorded.values())
    known = sum(row.loss is not None for group in groups.values() for row in group)
    missed = sum(map(len, groups.values()))
    heading = (f"{total / len(rows) * 100:.1f} bb/100 decisions recorded" if known else "Loss data unavailable")
    parts = [f"<h3>Cost of mistakes</h3><p class='muted'>{heading} · loss recorded for {known} of {missed} close decisions or mistakes.</p>"]
    for label in sorted(groups, key=lambda name: (recorded[name] is None, -(recorded[name] or 0), name)):
        group = groups[label]
        # Opportunities: every decision where the solver wanted the action this type misses.
        opportunities = sum(favorite_counts[action] for action in {row.favorite for row in group})
        cost = recorded[label]
        value = f"{cost / len(rows) * 100:.1f} bb" if cost is not None else "Unavailable"
        parts.append(bar(f"{label} · {len(group) / opportunities:.0%} of opportunities",
                         (cost or 0) / (largest or 1), value, "bad",
                         f"{len(group)} of {opportunities} decisions with the relevant solver action"))
    return "".join(parts)


def style_section(rows: list[Decision], phase: str) -> str:
    """Return the "Your style" section comparing looseness and aggression with the solver."""
    samples = [row for row in rows if row.mix is not None]
    if not samples:
        source = " GTOTrainer’s preflop screen gets them from its ranges." if phase == "preflop" else ""
        return f"<h3>Your style</h3><p class='muted'>This export has no saved solver frequencies.{source}</p>"
    n = len(samples)
    continued = sum(row.picked != "Fold" for row in samples)
    # The solver plays a mix, so its counts are sums of fractions.
    solver_continued = sum(1 - row.mix[0] / 100 for row in samples)
    aggressive = sum(row.picked in AGGRESSIVE for row in samples)
    solver_aggressive = sum(row.mix[1] / 100 for row in samples)
    measures = [
        ("Play on", continued / n, solver_continued / n, n, "Tighter", "Looser"),
        ("Bet or raise when continuing", aggressive / (continued or 1),
         solver_aggressive / (solver_continued or 1), continued, "More passive", "More aggressive"),
    ]
    parts = [f"<h3>Your style</h3><p class='muted'>Compared on {n} decisions with a saved solver mix.</p>"]
    for label, you, solver, count, left, right in measures:
        if not count or (label.startswith("Bet") and not solver_continued):
            parts.append(f"<p>{label} · <small>Too few decisions to compare</small></p>")
            continue
        delta = you - solver
        # Center means "like the solver"; a 20-point gap reaches the end.
        dot = 0.5 + max(-0.5, min(0.5, delta / 0.4))
        verdict = ("Too few decisions to tell" if count < 20 else
                   "Like the solver" if abs(delta) < 0.03 else left if delta < 0 else right)
        parts.append(f"""<div class="meter"><strong>{label}</strong>
          <div class="meter-labels"><span>{left}</span><strong>{verdict}</strong><span>{right}</span></div>
          <i class="track" aria-hidden="true"><b style="left:{dot:.2%}"></b></i>
          <small>You {you:.0%} · solver {solver:.0%}</small></div>""")
    return "".join(parts)


def hand_grid(rows: list[Decision]) -> str:
    """Return the 13x13 starting-hand heatmap, shaded by mistake rate."""
    seen = Counter(row.hand for row in rows)
    missed = Counter(row.hand for row in rows if row.grade == "bad")
    cells = []
    for hand in HANDS:
        count = seen[hand]
        description = f"{hand}: wrong {missed[hand]} of {count}"
        label = f'title="{description}" aria-label="{description}" role="img"'
        if count < 2:
            cells.append(f'<span class="sparse" {label}>{hand}</span>')
        else:
            ratio = missed[hand] / count
            cells.append(f'<span {label} style="background:color-mix(in srgb, var(--bad) {ratio:.0%}, var(--line))">{hand}</span>')
    return ('<h3>Hands you misplay</h3><div class="grid">' + "".join(cells)
            + '</div><small class="key">Never wrong <i></i> Always wrong · Outlined cells have fewer than two hands</small>')


def leak_card(spot: Situation) -> str:
    """Return the HTML card for one situation, with its interval drawn as a band."""
    loss = f"{spot.loss:.1f} bb lost" if spot.loss is not None else "Loss unavailable"
    return f"""<div class="leak"><strong>{escape(spot.label)}</strong>
      <div class="row"><span>Wrong {spot.mistakes} of {spot.count}</span>
      <i class="track" aria-hidden="true"><b style="left:{spot.low:.3%};width:{spot.high - spot.low:.3%}"></b></i>
      <span class="value">{spot.low:.1%}–{spot.high:.1%}</span></div>
      <small>{loss}{' · ' + escape(spot.correction) if spot.correction else ''}</small></div>"""


def render_phase(rows: list[Decision], spots: list[Situation], phase: str) -> str:
    """Return the HTML section for one phase: summary, cost, style, accuracy and leaks."""
    parts = [f'<section id="{phase}"><h2>{phase.title()} leaks</h2>']
    if not rows:
        parts.append(f"<p>No {phase} decisions in this export.</p>")
    else:
        right = sum(row.grade == "great" for row in rows)
        bad = [row for row in rows if row.grade == "bad"]
        baseline = len(bad) / len(rows)
        summary = "No mistakes yet."
        if bad:
            common, count = Counter(mistake_type(row, phase) for row in bad).most_common(1)[0]
            summary = f"Your most common mistake is {common.lower()} ({count / len(bad):.0%} of mistakes)."
        parts.append(f'<div class="summary"><strong>{right / len(rows):.0%}</strong>'
                     f'right across {len(rows)} decisions</div><p>{escape(summary)}</p>')
        parts.extend((cost_section(rows, phase), style_section(rows, phase)))

        preflop = phase == "preflop"
        buckets = defaultdict(list)
        for row in rows:
            # Position is the second-to-last part of a preflop key; the street starts a postflop one.
            key = row.spot.split("/")[-2] if preflop else row.spot.split(" · ", 1)[0]
            buckets[key].append(row)
        rates = [(key, len(group), sum(row.grade == "great" for row in group)) for key, group in buckets.items()]
        parts.append(f"<h3>Accuracy by {'position' if preflop else 'street'}</h3>")
        for key, count, right in sorted(rates, key=lambda bucket: (bucket[2] / bucket[1], bucket[0])):
            parts.append(bar(key, right / count, f"{right / count:.0%}", tip=f"{right} of {count} right"))
        if preflop:
            parts.append(hand_grid(rows))
        parts.append(f'<h3>Biggest leaks</h3><p class="muted">Overall mistake rate {baseline:.1%}. '
                     'A situation is flagged when its 95% Wilson interval lies above that rate. '
                     'Flagged situations are ranked by recorded loss.</p>')
        flagged = [spot for spot in spots if spot.flagged]
        parts.extend(map(leak_card, flagged))
        if not flagged:
            parts.append("<p>No situations passed the confidence threshold.</p>")
        others = [spot for spot in spots if not spot.flagged]
        if others:
            parts.append(f"<details><summary>Other situations ({len(others)})</summary>")
            parts.extend(map(leak_card, others))
            parts.append("</details>")
    parts.append("</section>")
    return "\n".join(parts)


def render_report(sections: dict[str, str]) -> str:
    """Wrap the phase sections in one self-contained HTML page."""
    # Inline the stylesheet so the report is a single self-contained file.
    css = (Path(__file__).resolve().parent / "docs" / "leaks.css").read_text(encoding="utf-8")
    links = " · ".join(f'<a href="#{phase}">{phase.title()}</a>' for phase in sections)
    content = "\n".join(sections.values())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Poker Leak Report</title><style>{css}</style></head>
<body><header><div><strong>Poker Leak Analyzer</strong><small>ENGR 130 Project 4</small></div></header>
<main><h1>Poker Leak Report</h1>
<nav aria-label="Report sections">{links}</nav>
{content}
</main></body></html>
"""


def main() -> None:
    """Read the export, rank the leaks, write the report and print a summary."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path, help="GTOTrainer JSON export")
    parser.add_argument("--phase", choices=("preflop", "postflop"), help="Limit the report to one phase")
    parser.add_argument("--output", type=Path, help="New HTML file to write")
    args = parser.parse_args()
    output = args.output or Path(f"{args.phase or 'leak'}-report.html")
    phases = (args.phase,) if args.phase else ("preflop", "postflop")
    analyses = {}
    try:
        for phase in phases:
            rows = load_decisions(args.export, phase)
            analyses[phase] = (rows, rank_situations(rows, phase))
        report = render_report({
            phase: render_phase(rows, spots, phase)
            for phase, (rows, spots) in analyses.items()
        })
        # "x" refuses to overwrite an existing report.
        with output.open("x", encoding="utf-8") as target:
            target.write(report)
    except FileExistsError:
        parser.exit(1, f"Error: {output} already exists. Choose a new output path.\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")

    for phase, (rows, spots) in analyses.items():
        flagged = [spot for spot in spots if spot.flagged]
        mistakes = sum(row.grade == "bad" for row in rows)
        print(f"{phase.title()} · {len(rows)} decisions · {mistakes} mistakes · {len(flagged)} flagged situations")
        for spot in flagged:
            loss = f"{spot.loss:.2f} bb lost" if spot.loss is not None else "loss unavailable"
            print(f"  {spot.label} · {spot.mistakes}/{spot.count} wrong · {spot.low:.1%}–{spot.high:.1%} · {loss}")
    print(f"Report written to {output}")


if __name__ == "__main__":
    main()
