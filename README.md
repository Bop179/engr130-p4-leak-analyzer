# ENGR 130 Project 4 · Poker Leak Analyzer

A Python project to analyze decision history exported from GTOTrainer. A leak is a recurring mistake in a particular poker situation.

## Run the analyzer

Use Python 3.10 or later. Export your history from **Leaks → Export** in GTOTrainer, then run one of these commands from this repository.

```sh
python3 analyze.py gto-leaks-YYYY-MM-DD.json --phase preflop
python3 analyze.py gto-leaks-YYYY-MM-DD.json --phase postflop
```

The analyzer prints a summary and writes a self-contained HTML report. Open `preflop-report.html` or `postflop-report.html` locally. Use `--output new-report.html` to choose another file. The analyzer reads the export on your computer.

## Read the report

- **Accuracy** is the share of decisions graded `great`. The mistake rate counts only `bad` decisions.
- **Cost of mistakes** uses recorded big blinds lost on `ok` and `bad` decisions. Missing loss stays unknown. The chart reports recorded loss per 100 total decisions and shows coverage.
- **Your style** compares play-on and bet/raise frequencies with the solver for decisions that saved a solver mix. Standard preflop exports lack these mixes.
- **Accuracy by position or street** lists the lowest accuracy first. The preflop report also shows the 13×13 starting-hand heatmap.
- **Biggest leaks** groups decisions by situation and hand category. A group is flagged when the lower end of its 95% Wilson interval exceeds the overall mistake rate for that phase. Flagged groups are ranked by recorded loss. Treat the flags as leads for review since the baseline comes from the same session history and several groups may be compared.

## Input format

In GTOTrainer, open **Leaks → Export** to download a `gto-leaks-YYYY-MM-DD.json` file. The JSON object contains these decision arrays:

| Key | Fields in order |
| --- | --- |
| `log` | Preflop spot key, starting hand, grade, chosen action, most frequent solver action, big blinds lost |
| `plog` | Postflop situation, hand category, grade, chosen action, most frequent solver action, big blinds lost, solver fold and bet/raise percentages |

The grades are `great`, `ok`, and `bad`. A `bad` decision counts as a mistake. Older exports can omit loss or solver percentages, and an unavailable loss can be `null`. The export also contains `n` and `srs`, which track hands played and review scheduling.

The `gtotrainer-base` tag preserves the original exporter in `index.html` and the postflop row format in `postflop.js`.
