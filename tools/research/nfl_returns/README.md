# NFL injury returns backtest (Dec 5 2026)

Aidan asked whether the playoff sims can factor in when injured players come back. These scripts test it.

1. `bt_extract.py WORKDIR` (made from nfl-data/madden/nfl_weekly.py up to its walk-forward backtest): runs the model's data steps and saves bt.pkl.
2. `return_bt.py bt.pkl` learns each player's chance to play h team games later from his status now and games missed in a row (2014-2025), writes `return_curves.json` (copied to nfl-data/), and tests projecting the non-QB injury number.
3. `qb_bt.py bt.pkl ret_bt.pkl WORKDIR` tests a missing regular QB (4+ of the last 8 starts) coming back.
4. `frozen_bt.py bt.pkl ret_bt.pkl qb_bt.pkl WORKDIR` tests both the way the sim works: every team's nfelo frozen at the origin week.

Results (frozen ratings, 2016-2025, 18,636 later games, mean absolute margin miss vs carrying this week's injuries forward):
- QB returns: -0.035 points (se 0.005), log loss better, better in 9 of 10 seasons. Games with a team missing its regular QB (6,411): -0.101 (se 0.016).
- Other players' returns: +0.004 (se 0.005), no gain. Not used.

The sim uses QB returns only (tools/nfl_returns.py).
