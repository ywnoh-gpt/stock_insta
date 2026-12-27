"""가짜 시세로 세 캐러셀을 preview/에 그린다: python tests/preview.py"""
import sys, pathlib
sys.path[:0] = [str(pathlib.Path(__file__).parent), str(pathlib.Path(__file__).parents[1])]
import test_pipeline as t
from stockinsta import render
moves = {"^NDX": .35, "NVDA": 1.2, "MU": -2.1, "TSM": .1, "GOOGL": None, "GLD": -.2, "USO": 1.4}
t.market.daily = t.fake_daily
t.market.premarket_move = lambda a, *r: moves[a.ticker]
t.model.beta = lambda *a: 1.1
f = t.forecast(); r = t.cli.build_result(f)
out = pathlib.Path("preview")
render.render("evening", f, out / "evening"); render.render("morning", r, out / "morning")
t.news.research = lambda *a: t.briefing()
m = t.cli.build_macro(t.TUE, t.dt.datetime(2026, 12, 29, 12, 40, tzinfo=t.UTC))
render.render("macro", m, out / "macro")
print(t.text.macro_caption(m), "\n\n======\n\n", f["caption"], "\n\n======\n\n", t.text.morning_caption(r))
