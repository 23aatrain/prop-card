"""One-off: past women's college basketball first-half totals and half scores, to see whether the 1H Under rule carries over
(Aidan, Dec 23 2026). Same pull as tools/cbb_halves_hist.py with the women's feeds; ESPN 'ls' holds quarters.
  python3 tools/wcbb_halves_hist.py OUT_DIR"""
import os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cbb_halves_hist.py')).read()
src = src.replace('scoreboard/ncaab?', 'scoreboard/ncaaw?').replace('mens-college-basketball', 'womens-college-basketball')
assert 'ncaaw?' in src and 'womens-college' in src
exec(compile(src, 'wcbb_halves_hist', 'exec'))
