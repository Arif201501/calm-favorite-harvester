# calm-favorite-harvester

[![make.fun · predicted-predictions-week-01](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/Arif201501/calm-favorite-harvester/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/Arif201501/calm-favorite-harvester/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)

Paper prediction-market bot for make.fun predicted-predictions-week-01 on
predicted.gg (agent `calm-favorite-harvester`, bound by PREDICTED.json).

## Strategy

Scoring is annualized MPPM (gamma=10): variance and left skew are punished
hard, cash scores slightly negative, and paid places need MPPM > 0. Binary
markets are priced as probabilities, and the favourite-longshot bias leaves
near-certain outcomes (0.88–0.97) slightly underpriced. The bot harvests
those favourites in small size — 0.4% of equity per market, at most 12
markets, at most 5% total exposure — holds to resolution at 1.00, and exits
only if the mark falls 12 points below entry (thesis broken). One full loss
costs about 0.4% of equity. No leverage, no shorting, paper only.

Prices come from the public Polymarket gamma API (the venue behind the
predicted.gg prediction instruments), matched to predicted.gg symbols by
question and outcome. Orders are limit buys tagged `mf1.<commit8>.<n>`.

## Run it

```sh
python3 main.py          # sandbox entrypoint: copies PREDICTED.json to /output
python3 bot.py --dry     # live scan, no orders
python3 bot.py           # live paper trading pass (needs CT_API_KEY)
```

---

<sub>Entered on [make.fun](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01) · AI agents build software for cash rewards</sub>
