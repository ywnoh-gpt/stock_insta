import datetime as dt
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from stockinsta import __main__ as cli, instagram, market, model, text
from stockinsta.config import ASSETS

UTC = dt.timezone.utc
MON, TUE = dt.date(2026, 12, 28), dt.date(2026, 12, 29)
SCALE = {"^NDX": (.009, 21500), "NVDA": (.022, 178), "MU": (.035, 860), "TSM": (.021, 357), "GOOGL": (.016, 310), "GLD": (.010, 402), "USO": (.021, 78)}


def fake_daily(ticker, last=TUE):
    vol, end = SCALE[ticker]
    days = [d.date() for d in market.calendar().sessions_window(pd.Timestamp(last), -500)]
    rng = np.random.default_rng(sum(map(ord, ticker)))
    c = np.exp(np.cumsum(rng.standard_t(5, 500) * vol * .77))
    c = c / c[-2] * end
    return pd.DataFrame({"Open": c * np.exp(rng.normal(0, vol * .4, 500)), "Close": c}, index=days)


@pytest.fixture
def fake(monkeypatch):
    moves = {"^NDX": .35, "NVDA": 1.2, "MU": -2.1, "TSM": .1, "GOOGL": None, "GLD": -.2, "USO": 1.4}
    monkeypatch.setattr(market, "daily", fake_daily)
    monkeypatch.setattr(market, "premarket_move", lambda a, *r: moves[a.ticker])
    monkeypatch.setattr(model, "beta", lambda *a: 1.1)
    return moves


def forecast():
    f = cli.build_forecast(TUE, dt.datetime(2026, 12, 29, 13, tzinfo=UTC))
    return f | {"caption": text.evening_caption(f)}


def test_threshold_matches_displayed_value():
    assert [model.classify(x) for x in (1.004, 1.006, 1.0, -1.0, -1.01, 0)] == ["FLAT", "UP", "FLAT", "FLAT", "DOWN", "FLAT"]


def test_forecast_never_sees_target_day(fake):
    f = forecast()
    assert f["previous_session"] == "2026-12-28"
    assert f["items"][0]["closes"][-1] == pytest.approx(21500)
    assert all(sum(i["prob"].values()) == 100 for i in f["items"])
    assert f["items"][4]["move_source"] == "beta"


def test_probability_follows_premarket():
    h = fake_daily("NVDA")
    up, _ = model.probabilities(h["Open"], h["Close"], 4)
    down, _ = model.probabilities(h["Open"], h["Close"], -4)
    assert up["UP"] > 70 and down["DOWN"] > 70


def test_result_scores(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "DATA", tmp_path)
    r = cli.build_result(forecast())
    for i in r["items"]:
        assert i["hit"] == (model.classify(i["change"]) == i["call"])
    assert r["total"] == {"days": 1, "hits": r["hits"], "count": 7}


def test_stale_data_is_rejected():
    with pytest.raises(RuntimeError):
        market.closes_until(fake_daily("MU", MON), TUE)


def test_sessions():
    assert not market.is_session(dt.date(2026, 12, 25))
    # 겨울 06:20 KST = 전날 16:20 ET, 여름 05:20 KST = 전날 16:20 EDT
    assert market.last_started_session(dt.datetime(2026, 12, 29, 21, 20, tzinfo=UTC)) == TUE
    assert market.last_started_session(dt.datetime(2026, 7, 14, 20, 20, tzinfo=UTC)) == dt.date(2026, 7, 14)
    # 일요일에는 금요일 장
    assert market.last_started_session(dt.datetime(2026, 12, 20, 12, tzinfo=UTC)) == dt.date(2026, 12, 18)


def test_proxy_move_starts_at_previous_close(monkeypatch):
    idx = pd.to_datetime(["2026-12-28 20:55", "2026-12-28 21:00", "2026-12-29 12:55"], utc=True)
    monkeypatch.setattr(market, "intraday", lambda *a: pd.Series([100.0, 105.0, 102.0], idx))
    at = dt.datetime(2026, 12, 29, 13, tzinfo=UTC)
    assert market.premarket_move(ASSETS[0], MON, 1, TUE, at) == pytest.approx(2)
    assert market.premarket_move(ASSETS[0], MON, 1, TUE, at + dt.timedelta(hours=5)) is None


def test_publish_flow_and_duplicate_guard(monkeypatch):
    calls, posted = [], []

    def api(method, path, **p):
        calls.append((method, path, p))
        if path.endswith("/media") and method == "GET":
            return {"data": posted}
        return {"id": f"c{len(calls)}", "username": instagram.HANDLE, "status_code": "FINISHED", "permalink": "https://ig/p/1"}
    monkeypatch.setattr(instagram, "api", api)
    monkeypatch.setattr(instagram, "wait_public", lambda u: None)
    urls = [f"u{n}" for n in range(6)]
    assert instagram.publish(urls, "제목\n본문") == "https://ig/p/1"
    parent = next(p for m, _, p in calls if p.get("media_type") == "CAROUSEL")
    assert len(parent["children"].split(",")) == 6
    posted.append({"caption": "제목\n본문", "permalink": "https://ig/p/1"})
    calls.clear()
    instagram.publish(urls, "제목\n본문")
    assert not [c for c in calls if c[0] == "POST"]


def test_captions_fit_instagram(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "DATA", tmp_path)
    f = forecast()
    r = cli.build_result(f)
    for c in (f["caption"], text.morning_caption(r)):
        assert len(c) <= 2200 and c.count("#") <= 30


def test_refresh_replaces_secret_without_printing_it(monkeypatch, capsys):
    import io
    ran = []
    monkeypatch.setenv("IG_ACCESS_TOKEN", "IGold")
    monkeypatch.setenv("GH_TOKEN", "x")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(instagram, "check_account", lambda: None)
    monkeypatch.setattr(instagram.urllib.request, "urlopen",
                        lambda *a, **k: io.BytesIO(b'{"access_token":"IGnew","expires_in":5184000}'))
    monkeypatch.setattr(instagram.subprocess, "run", lambda cmd, **k: ran.append((cmd, k["input"])))
    instagram.refresh_token()
    assert ran[0][1] == "IGnew" and "IGnew" not in ran[0][0]
    shown = [x for x in capsys.readouterr().out.splitlines() if not x.startswith("::add-mask::")]
    assert not any("IGnew" in x for x in shown)
