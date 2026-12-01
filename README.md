# ENGR 130 Project 4 · Poker Leak Analyzer

A Python project to analyze decision history exported from GTOTrainer. A leak is a recurring mistake in a particular poker situation.

## Planned analysis

Choose preflop or postflop and group decisions by situation. Report each group's mistake rate with a 95% confidence interval, flag groups whose entire interval lies above the overall mistake rate, and rank them by recorded big blinds lost. Planned outputs are a console summary, a report file, and a chart.

The Python analyzer is pending implementation.

## Input format

In GTOTrainer, open **Leaks → Export** to download a `gto-leaks-YYYY-MM-DD.json` file. The JSON object contains these decision arrays:

| Key | Fields in order |
| --- | --- |
| `log` | Preflop spot key, starting hand, grade, chosen action, most frequent solver action, big blinds lost |
| `plog` | Postflop situation, hand category, grade, chosen action, most frequent solver action, big blinds lost, solver fold and bet/raise percentages |

The grades are `great`, `ok`, and `bad`. A `bad` decision counts as a mistake. Older exports can omit loss or solver percentages, and an unavailable loss can be `null`. The export also contains `n` and `srs`, which track hands played and review scheduling.

The `gtotrainer-base` tag preserves the original exporter in `index.html` and the postflop row format in `postflop.js`.
