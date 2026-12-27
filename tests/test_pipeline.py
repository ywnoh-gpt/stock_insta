import datetime as dt
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from stockinsta import __main__ as cli, market, model, text, zernio
from stockinsta.config import ASSETS, HANDLE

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


class FakeZernio:
    def __init__(self, posts=(), final="published", **account):
        self.posts, self.final, self.sent = list(posts), final, []
        self.account = {"id": "acc", "username": HANDLE, "status": "connected", "isEnabled": True, "needsReconnection": False} | account

    def post(self, status):
        return {"id": "p1", "status": status, "platforms": [
            {"platform": "instagram", "status": status, "platformPostUrl": "https://ig/p/1", "error": {"message": "이유"}}]}

    def __call__(self, method, path, body=None, idempotency_key=None, **q):
        if method == "POST":
            self.sent.append((path, body, idempotency_key))
            return self.post("processing")
        if path == "/accounts":
            return {"data": [self.account]}
        return {"data": self.posts} if path == "/posts" else self.post(self.final)


@pytest.fixture
def publish(monkeypatch):
    monkeypatch.setattr(zernio, "wait_public", lambda u: None)
    monkeypatch.setattr(zernio.time, "sleep", lambda s: None)

    def run(fake, ok=True):
        monkeypatch.setattr(zernio, "api", fake)
        return zernio.publish([f"u{n}" for n in range(7)], "본문", "2026-12-29-evening", lambda: ok)
    return run


def test_publishes_seven_images_once(publish):
    z = FakeZernio()
    assert publish(z) == "https://ig/p/1"
    [(path, body, key)] = z.sent
    assert path == "/posts" and key == body["externalId"] == "2026-12-29-evening"
    assert [m["url"] for m in body["mediaItems"]] == [f"u{n}" for n in range(7)]
    assert body["platforms"] == [{"platform": "instagram", "accountId": "acc"}] and body["publishNow"] is True


def test_existing_post_is_not_duplicated(publish):
    z = FakeZernio()
    z.posts = [z.post("published")]
    assert publish(z) == "https://ig/p/1" and not z.sent


def test_failed_post_is_retried_not_recreated(publish):
    z = FakeZernio()
    z.posts = [z.post("failed")]
    publish(z)
    assert [p for p, *_ in z.sent] == ["/posts/p1/retries"]


def test_nothing_is_sent_after_open_or_to_wrong_account(publish):
    z = FakeZernio()
    with pytest.raises(RuntimeError, match="개장"):
        publish(z, ok=False)
    for bad in ({"username": "other"}, {"needsReconnection": True}, {"status": "disconnected"}):
        with pytest.raises(RuntimeError, match="연결"):
            publish(FakeZernio(**bad))
    assert not z.sent


def test_failure_is_reported(publish):
    with pytest.raises(RuntimeError, match="이유"):
        publish(FakeZernio(final="failed"))


def test_api_error_hides_key(monkeypatch):
    import io
    monkeypatch.setenv("ZERNIO_API_KEY", "sk_secret")

    def refuse(req, timeout):
        assert req.get_header("Authorization") == "Bearer sk_secret"
        raise zernio.urllib.error.HTTPError(req.full_url, 401, "", {}, io.BytesIO(b'{"error":{"code":"invalid_credentials","message":"bad sk_secret"}}'))
    monkeypatch.setattr(zernio.urllib.request, "urlopen", refuse)
    with pytest.raises(RuntimeError) as e:
        zernio.api("GET", "/accounts")
    assert "invalid_credentials" in str(e.value) and "sk_secret" not in str(e.value)


def test_captions_fit_instagram(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "DATA", tmp_path)
    f = forecast()
    r = cli.build_result(f)
    for c in (f["caption"], text.morning_caption(r)):
        assert len(c) <= 2200 and c.count("#") <= 30


def test_morning_slides_state_the_verdict(fake, monkeypatch, tmp_path):
    from stockinsta import render
    monkeypatch.setattr(cli, "DATA", tmp_path)
    r = cli.build_result(forecast())
    slides = list(render.pages("morning", r))
    assert len(slides) == len(list(render.pages("evening", forecast()))) == 7
    assert f'{len(r["items"])}개 중 {r["hits"]}개' in slides[0]
    for item, slide in zip(r["items"], slides[1:6]):
        assert ("예측이 맞았어요" if item["hit"] else "예측이 틀렸어요") in slide
