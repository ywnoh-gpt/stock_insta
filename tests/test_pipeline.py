import copy
import datetime as dt
import json
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from stockinsta import __main__ as cli, market, model, news, releases, render, text, zernio
from stockinsta.config import ASSETS, HANDLE

UTC = dt.timezone.utc
MON, TUE = dt.date(2026, 12, 28), dt.date(2026, 12, 29)
SCALE = {"^NDX": (.009, 21500), "NVDA": (.022, 178), "MU": (.035, 860), "TSM": (.021, 357), "GOOGL": (.016, 310), "GLD": (.010, 402), "USO": (.021, 78),
         "^GSPC": (.008, 7430), "^IXIC": (.01, 25187), "^TNX": (.012, 5.03), "^VIX": (.06, 16), "DX-Y.NYB": (.004, 101), "KRW=X": (.005, 1450)}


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
    monkeypatch.setattr(releases, "bea_schedule", lambda: BEA)
    return moves


def forecast():
    f = cli.build_forecast(TUE, dt.datetime(2026, 12, 29, 13, tzinfo=UTC))
    return f | {"caption": text.evening_caption(f)}


BEA = {"Gross Domestic Product": {"release_dates": ["2027-01-28T13:30:00+00:00"]},
       "Personal Income and Outlays": {"release_dates": ["2027-01-28T13:30:00+00:00", "2027-04-30T12:30:00+00:00"]}}


def test_releases_follow_us_clock(monkeypatch):
    monkeypatch.setattr(releases, "bea_schedule", lambda: BEA)
    note = lambda d, hour: text.release_note({"issued_at": f"{d}T{hour}+09:00", "releases": releases.on(dt.date.fromisoformat(d))})
    winter, summer = note("2027-01-13", "21:56:00"), note("2027-04-13", "21:56:00")
    assert "1월 13일(수) 22:30 미국 CPI(소비자물가) 발표 예정" in winter and "발표 전에" in winter
    assert "4월 13일(화) 21:30 미국 CPI(소비자물가) 발표(한국시간)" in summer and "발표 뒤" in summer
    assert "GDP, PCE 물가 발표" in note("2027-01-28", "21:56:00")
    assert note("2027-01-12", "21:56:00") == ""


def test_release_schedule_failure_keeps_posting(monkeypatch):
    def down():
        raise OSError
    monkeypatch.setattr(releases, "bea_schedule", down)
    assert [x["name"] for x in releases.on(dt.date(2027, 1, 13))] == ["CPI(소비자물가)"]
    assert releases.on(dt.date(2027, 1, 28)) == []


def test_bls_dates_are_trading_weekdays():
    for year, table in releases.BLS.items():
        for days in table.values():
            days = [dt.date.fromisoformat(f"{year}-{d}") for d in days.split()]
            assert [d.month for d in days] == list(range(1, 13)) and all(d.weekday() < 5 for d in days)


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
    monkeypatch.setattr(cli, "DATA", tmp_path)
    r = cli.build_result(forecast())
    slides = list(render.pages("morning", r))
    assert len(slides) == len(list(render.pages("evening", forecast()))) == 7
    assert f'{len(r["items"])}개 중 {r["hits"]}개' in slides[0]
    for item, slide in zip(r["items"], slides[1:6]):
        assert ("예측이 맞았어요" if item["hit"] else "예측이 틀렸어요") in slide


BRIEFING = json.loads(pathlib.Path(__file__).with_name("briefing.json").read_text("utf-8"))
SEEN = {s["url"] for i in BRIEFING["issues"] for s in i["sources"]}


def briefing():
    return copy.deepcopy(BRIEFING)


def macro(monkeypatch, found):
    monkeypatch.setattr(news, "research", lambda *a: found)
    m = cli.build_macro(TUE, dt.datetime(2026, 12, 29, 12, 40, tzinfo=UTC))
    return m | {"caption": text.macro_caption(m)}


def test_macro_with_and_without_news(fake, monkeypatch):
    full, plain = macro(monkeypatch, briefing()), macro(monkeypatch, None)
    assert len(list(render.pages("macro", full))) == 7 and len(list(render.pages("macro", plain))) == 4
    assert full["previous_session"] == "2026-12-28" and full["items"][2]["unit"] == "%p"
    for m in (full, plain):
        assert len(m["caption"]) <= 2200 and m["caption"].count("#") <= 30


def test_briefing_is_checked_before_posting():
    assert news.check(briefing(), SEEN, MON)
    for edit in (lambda b: b["issues"].pop(),
                 lambda b: b["issues"][0]["sources"][0].update(url="https://made.up/story"),
                 lambda b: b["issues"][0].update(sources=[b["issues"][0]["sources"][0]] * 2),
                 lambda b: b["issues"][0].update(why="자세한 내용은 https://spam.example"),
                 lambda b: b["issues"][0]["points"].__setitem__(0, "가" * 80),
                 lambda b: b["events"][0].update(date="2027-02-01"),
                 lambda b: b["events"][0].update(time_et="오전")):
        b = briefing()
        edit(b)
        with pytest.raises(ValueError):
            news.check(b, SEEN, MON)


def test_briefing_from_scheduled_task(monkeypatch):
    monkeypatch.setenv("BRIEFING", json.dumps(BRIEFING))
    assert len(news.research(MON, None, "")["issues"]) == 3
    one_source = briefing()
    one_source["issues"][0]["sources"].pop()
    monkeypatch.setenv("BRIEFING", json.dumps(one_source))
    with pytest.raises(ValueError):
        news.research(MON, None, "")
    assert "sources" in news.brief(MON, dt.datetime(2026, 12, 28, 11, tzinfo=UTC), [])


def test_official_week(monkeypatch):
    monkeypatch.setattr(releases, "bea_schedule", lambda: BEA)
    assert [x["name"] for x in releases.week(MON)] == ["연준 의사록 공개", "미국 증시 휴장"]
    names = [x["name"] for x in releases.week(dt.date(2027, 1, 25))]
    assert names == ["연준 금리 결정", "GDP", "PCE 물가"]
    for n in releases.NOTES.items():
        assert len(n[0]) <= news.LIMITS["name"] and len(n[1]) <= news.LIMITS["note"]


def test_event_time_in_korea():
    assert news.when_kst({"date": "2026-12-30", "time_et": "14:00"}) == ("2026-12-31", "04:00")
    assert news.when_kst({"date": "2026-07-01", "time_et": "08:30"}) == ("2026-07-01", "21:30")
    assert news.when_kst({"date": "2027-01-01", "time_et": ""}) == ("2027-01-01", "")


class FakeClaude:
    """검색 한 번 → 일시 정지 → 최종 JSON."""
    def __init__(self, stop="end_turn"):
        self.stop, self.calls = stop, []
        self.beta = self.messages = self

    def stream(self, **kw):
        from types import SimpleNamespace as N
        self.calls.append(kw | {"messages": list(kw["messages"])})
        usage = N(input_tokens=1, cache_read_input_tokens=0, output_tokens=1, server_tool_use=None)
        if len(self.calls) == 1:
            r = N(stop_reason="pause_turn", container=N(id="c1"), usage=usage,
                  content=[N(type="web_search_tool_result", content=[N(url=u) for u in SEEN])])
        else:
            r = N(stop_reason=self.stop, container=None, usage=usage, content=[N(type="text", text=json.dumps(BRIEFING))])
        import contextlib
        return contextlib.nullcontext(N(get_final_message=lambda: r))


def test_research_resumes_and_verifies(monkeypatch):
    at = dt.datetime(2026, 12, 28, 12, 40, tzinfo=UTC)
    c = FakeClaude()
    assert len(news.ask(c, MON, at, "시세")["issues"]) == 3
    assert c.calls[1]["container"] == "c1" and c.calls[1]["messages"][-1]["role"] == "assistant"
    with pytest.raises(ValueError):
        news.ask(FakeClaude("refusal"), MON, at, "시세")


def test_no_key_means_no_news(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert news.research(MON, dt.datetime.now(UTC), "") is None


def test_publish_sends_every_image_in_order(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "DATA", tmp_path)
    monkeypatch.setattr(cli, "now", lambda: dt.datetime(2026, 12, 29, 12, 45, tzinfo=UTC))
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    cli.save("2026-12-29", "macro", {"caption": "본문"})
    (tmp_path / "2026-12-29/macro").mkdir()
    for n in (2, 1, 3):
        (tmp_path / f"2026-12-29/macro/{n:02d}.jpg").touch()
    sent = []
    monkeypatch.setattr(zernio, "publish", lambda urls, *a: sent.append((urls, a[1])) or "https://ig/p/9")
    cli.publish("macro", "2026-12-29", "abc")
    assert [u[-6:] for u in sent[0][0]] == ["01.jpg", "02.jpg", "03.jpg"] and sent[0][1] == "2026-12-29-macro"
    assert cli.load("2026-12-29", "macro")["permalink"] == "https://ig/p/9"


def test_longest_allowed_briefing_fits_the_slides(fake, monkeypatch, tmp_path):
    b = briefing()

    def fill(n):
        return ("연준이 기준금리를 올렸고 " * 9)[:n - 1] + "요"
    for i in b["issues"]:
        i.update({k: fill(n) for k, n in news.LIMITS.items() if k in i}, points=[fill(news.POINT)] * 3)
        i["sources"] = [s | {"name": "가" * 18} for s in (i["sources"] * 2)[:3]]
    for x in b["events"]:
        x.update(name=fill(news.LIMITS["name"]), note=fill(news.LIMITS["note"]))
    m = macro(monkeypatch, news.check(b, SEEN, MON))
    render.render("macro", m, tmp_path / "a")
    assert len(list((tmp_path / "a").glob("*.jpg"))) == 7 and len(m["caption"]) <= 2200
    render.render("macro", macro(monkeypatch, None), tmp_path / "a")   # 장수가 줄면 예전 이미지는 지워진다
    assert len(list((tmp_path / "a").glob("*.jpg"))) == 4


def test_review_compares_vix_range_with_actual_move(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "DATA", tmp_path)
    rows = {"^VIX": [15.7, 14.84], "^GSPC": [7000.0, 7084.0]}
    monkeypatch.setattr(market, "daily", lambda t: pd.DataFrame({"Close": rows[t]}, index=[MON, TUE]) if t in rows else fake_daily(t))
    r = cli.build_result(forecast())
    assert r["vix"] == {"close": 14.84, "change": -5.48, "before": 15.7, "expected": .99, "spx": 1.2, "inside": False}
    assert "예상 범위 밖으로" in text.morning_caption(r) and "예상 범위 밖으로" in list(render.pages("morning", r))[1]
    render.render("morning", r, tmp_path / "m")

    def missing(t):
        if t == "^VIX":
            raise RuntimeError("없음")
        return fake_daily(t)
    monkeypatch.setattr(market, "daily", missing)
    r = cli.build_result(forecast())
    assert r["vix"] is None and "VIX" not in text.morning_caption(r) and len(list(render.pages("morning", r))) == 7


def test_repost_keeps_the_original_forecast(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "DATA", tmp_path)
    monkeypatch.setattr(cli, "now", lambda: dt.datetime(2026, 12, 29, 16, tzinfo=UTC))   # 개장 뒤
    monkeypatch.setattr(render, "render", lambda *a: None)
    monkeypatch.setenv("REPOST", "true")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    f = forecast()
    cli.save(TUE, "evening", f | {"caption": "본문", "permalink": "old"})
    cli.prepare("evening")
    d = cli.load(TUE, "evening")
    assert d["items"] == f["items"] and d["issued_at"] == f["issued_at"] and "permalink" not in d
    assert d["caption"].startswith("장이 열린 뒤 다시 올린 글이에요.") and "22:00" in d["caption"]
    sent = []
    monkeypatch.setattr(zernio, "publish", lambda urls, caption, key, ok: sent.append((key, ok())) or "new")
    cli.publish("evening", str(TUE), "sha")
    assert sent == [(f"{TUE}-evening-repost", True)]
    cli.prepare("evening")   # 한 번 다시 올린 뒤에는 건너뛴다
    assert cli.load(TUE, "evening")["permalink"] == "new"
