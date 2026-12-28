"""python -m stockinsta prepare macro|evening|morning  /  publish 종류 DATE --sha SHA"""
import argparse
import datetime as dt
import json
import os
import pathlib
import time

from . import market, model, news, releases, render, text, zernio
from .config import ASSETS, ET, EVENING_NOT_BEFORE, HANDLE, INDICATORS, KST, ROOT, SETTLE_MINUTES

DATA = ROOT / "data"


def now():
    return dt.datetime.now(dt.timezone.utc)


def path(date, kind):
    return DATA / str(date) / f"{kind}.json"


def load(date, kind):
    p = path(date, kind)
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def save(date, kind, d):
    p = path(date, kind)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", "utf-8")


def output(**kv):
    print(kv)
    if f := os.getenv("GITHUB_OUTPUT"):
        with open(f, "a") as h:
            h.writelines(f"{k}={v}\n" for k, v in kv.items())


def wait_until(t, limit_minutes=50):
    left = (t - now()).total_seconds()
    if left > limit_minutes * 60:
        raise SystemExit(f"{t.astimezone(KST):%H:%M} KST까지 너무 많이 남았습니다")
    if left > 0:
        print(f"{t.astimezone(KST):%H:%M} KST까지 대기")
        time.sleep(left)


def build_macro(target, at):
    """직전 마감 지표 + 검색으로 확인한 이슈와 일정. 이슈를 확인하지 못한 날은 지표만 담는다."""
    prev = market.previous_session(target)
    items = []
    for ticker, name, sub, fmt in INDICATORS:
        pick = market.closes_near if ticker in ("KRW=X", "DX-Y.NYB") else market.closes_until
        close = pick(market.daily(ticker), prev)["Close"]
        last, before, month = (float(close.iloc[n]) for n in (-1, -2, -21))
        diff = (lambda a, b: a - b) if fmt == "rate" else (lambda a, b: (a / b - 1) * 100)
        items.append({"ticker": ticker, "name": name, "sub": sub, "value": f"{last:.2f}%" if fmt == "rate" else fmt.format(last),
                      "unit": "%p" if fmt == "rate" else "%", "change": round(diff(last, before), 2), "month": round(diff(last, month), 2),
                      "closes": [round(float(x), 4) for x in close.tail(21)]})
    known = "\n".join(f"{i['name']} {i['value']} ({text.change(i)})" for i in items)
    found = news.research(target, at, known)
    return {"date": str(target), "previous_session": str(prev), "issued_at": at.astimezone(KST).isoformat(timespec="seconds"),
            "items": items, "news": found, "events": found["events"] if found else releases.week(target)}


def briefing_day():
    day = now().astimezone(ET).date()
    return day if market.is_session(day) else market.next_session(day)


def build_forecast(target, at):
    prev = market.previous_session(target)
    hist = {a.ticker: market.closes_until(market.daily(a.ticker), prev) for a in ASSETS}
    index, items = ASSETS[0], []
    for a in ASSETS:
        h = hist[a.ticker]
        close = h["Close"]
        move, source = market.premarket_move(a, prev, float(close.iloc[-1]), target, at), "market"
        if move is None:
            if a.proxy:
                raise RuntimeError(f"{a.proxy} 개장 전 시세가 없습니다")
            move, source = items[0]["move"] * model.beta(close, hist[index.ticker]["Close"]), "beta"
        prob, sigma = model.probabilities(h["Open"], close, move)
        items.append({"ticker": a.ticker, "name": a.name, "sub": a.sub, "call": model.pick(prob), "prob": prob,
                      "move": round(move, 2), "move_source": source, "sigma": round(sigma, 2),
                      "week": round(float(close.iloc[-1] / close.iloc[-6] - 1) * 100, 2),
                      "closes": [round(float(x), 4) for x in close.tail(20)]})
    return {"date": str(target), "previous_session": str(prev), "issued_at": at.astimezone(KST).isoformat(timespec="seconds"),
            "items": items, "releases": releases.on(target)}


def review_vix(prev, target):
    """전날 VIX가 말한 S&P 500 하루 변동폭과 실제 움직임. VIX 시세가 없어도 결과 게시는 막지 않는다."""
    try:
        vix, spx = (market.closes_until(market.daily(t), target)["Close"] for t in ("^VIX", "^GSPC"))
        before, after = float(vix[prev]), float(vix[target])
        move = round((float(spx[target]) / float(spx[prev]) - 1) * 100, 2)
    except (RuntimeError, KeyError) as e:
        print(f"::warning::VIX 없이 결과를 만듭니다: {e}")
        return None
    expected = round(before / 252 ** .5, 2)   # VIX는 연 변동성(%)이라 거래일 수의 제곱근으로 나눈다
    return {"close": round(after, 2), "change": round((after / before - 1) * 100, 2), "before": round(before, 2),
            "expected": expected, "spx": move, "inside": abs(move) <= expected}


def build_result(f):
    target, prev = (dt.date.fromisoformat(f[k]) for k in ("date", "previous_session"))
    items = []
    for i in f["items"]:
        close = market.closes_until(market.daily(i["ticker"]), target)["Close"]
        base, last = float(close[prev]), float(close.iloc[-1])   # 액면분할이 있어도 같은 기준의 두 값
        change = (last / base - 1) * 100
        actual = model.classify(change)
        scale = base / i["closes"][-1]
        items.append({**i, "closes": [c * scale for c in i["closes"]], "close": round(last, 4),
                      "change": round(change, 2), "actual": actual, "hit": actual == i["call"]})
    r = {"date": f["date"], "items": items, "hits": sum(i["hit"] for i in items), "vix": review_vix(prev, target)}
    past = [json.loads(p.read_text("utf-8")) for p in DATA.glob("*/morning.json") if p.parent.name < f["date"]] + [r]
    r["total"] = {"days": len(past), "hits": sum(x["hits"] for x in past), "count": sum(len(x["items"]) for x in past)}
    return r


def prepare_repost(kind):
    """오늘 글을 앱에서 지운 뒤 다시 올린다. 예측은 개장 전에 계산한 그대로 두고 브리핑만 새로 만든다."""
    target = now().astimezone(ET).date()
    d = load(target, kind)
    if d is None or now() >= market.open_close(target)[1]:
        return output(skip="true", reason="다시 올릴 오늘 글이 없음")
    if d.get("repost") and d.get("permalink"):
        return output(skip="true", reason="이미 다시 게시됨")
    if not d.get("repost"):
        if kind == "macro":
            d = build_macro(target, now())
            d["caption"] = text.macro_caption(d)
        d.pop("permalink", None)
        d["repost"] = True
        d["caption"] = text.repost_note(kind, d) + "\n\n" + d["caption"]
    render.render(kind, d, DATA / str(target) / kind)
    save(target, kind, d)
    output(skip="false", date=target)


def prepare(kind):
    if os.getenv("REPOST") == "true" and kind != "morning":
        return prepare_repost(kind)
    if kind == "macro":
        target = now().astimezone(ET).date()
        if not market.is_session(target):
            return output(skip="true", reason="휴장일")
        d = load(target, "macro")
        if d is None:
            if now() >= market.open_close(target)[0]:
                return output(skip="true", reason="이미 개장")
            d = build_macro(target, now())
            d["caption"] = text.macro_caption(d)
    elif kind == "evening":
        target = now().astimezone(ET).date()
        if not market.is_session(target):
            return output(skip="true", reason="휴장일")
        d = load(target, "evening")
        if d is None:
            wait_until(dt.datetime.combine(now().astimezone(KST).date(), EVENING_NOT_BEFORE, KST))
            at = now()
            if at >= market.open_close(target)[0]:
                return output(skip="true", reason="이미 개장")
            d = build_forecast(target, at)
            d["caption"] = text.evening_caption(d)
    else:
        target = market.last_started_session(now())
        f = load(target, "evening")
        if f is None:
            return output(skip="true", reason="예측이 없는 날")
        d = load(target, "morning")
        if d is None:
            wait_until(market.open_close(target)[1] + dt.timedelta(minutes=SETTLE_MINUTES))
            d = build_result(f)
            d["caption"] = text.morning_caption(d)
    if d.get("permalink"):
        return output(skip="true", reason="이미 게시됨")
    render.render(kind, d, DATA / str(target) / kind)
    save(target, kind, d)
    output(skip="false", date=target)


def publish(kind, date, sha):
    day, d = dt.date.fromisoformat(date), load(date, kind)
    opens, closes = market.open_close(day)
    limit = closes if d.get("repost") else opens
    if kind == "morning" and not load(date, "evening").get("permalink"):
        print("::warning::전날 예측이 게시되지 않아 결과도 올리지 않습니다")
        return
    if kind != "morning" and now() >= limit:
        raise SystemExit("개장 시각이 지나 올리지 않습니다")
    base = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{sha}/data/{date}/{kind}"
    d["permalink"] = zernio.publish([f"{base}/{p.name}" for p in sorted((DATA / date / kind).glob("*.jpg"))], d["caption"], f"{date}-{kind}" + ("-repost" if d.get("repost") else ""),
                                    (lambda: True) if kind == "morning" else (lambda: now() < limit))
    save(date, kind, d)
    print("게시 완료:", d["permalink"])


def backtest():
    """시가를 '개장 전 움직임'으로 보고 최근 약 1년을 채점한다."""
    for a in ASSETS:
        h = market.daily(a.ticker)
        o, c = h["Open"].to_numpy(), h["Close"].to_numpy()
        hits, said, flat = [], [], []
        for t in range(250, len(c)):
            prob, _ = model.probabilities(o[:t], c[:t], (o[t] / c[t - 1] - 1) * 100)
            k, real = model.pick(prob), model.classify((c[t] / c[t - 1] - 1) * 100)
            hits.append(k == real); said.append(prob[k]); flat.append(real == "FLAT")
        n = len(hits)
        print(f"{a.ticker:6} {n}일 적중 {sum(hits) / n:.0%}  모델이 말한 확률 평균 {sum(said) / n:.0f}%  항상 횡보라고 할 때 {sum(flat) / n:.0%}")


def rehearse():
    """가장 최근에 끝난 거래일을 실제 시세로 재현해 preview/에 그린다. 게시하지 않는다."""
    global DATA
    DATA = ROOT / "preview"
    target = market.last_started_session(now())
    if now() < market.open_close(target)[1] + dt.timedelta(minutes=SETTLE_MINUTES):
        target = market.previous_session(target)
    f = build_forecast(target, dt.datetime.combine(target, dt.time(8), ET).astimezone(dt.timezone.utc))
    r = build_result(f)
    m = build_macro(market.next_session(target), now())
    render.render("macro", m, DATA / "macro")
    render.render("evening", f, DATA / "evening")
    render.render("morning", r, DATA / "morning")
    for name, c in (("macro", text.macro_caption(m)), ("evening", text.evening_caption(f)), ("morning", text.morning_caption(r))):
        (DATA / name / "caption.txt").write_text(c, "utf-8")
        print(c, "\n")
    for n in range(45):
        if x := releases.on(target + dt.timedelta(n)):
            print("지표 발표", text.release_note({"issued_at": f["issued_at"], "releases": x}))
    print([(i["ticker"], i["move"], i["move_source"]) for i in f["items"]])
    print("JSON", json.dumps([f, r, m], ensure_ascii=False))   # 로그만으로 같은 슬라이드를 다시 그릴 수 있게


def main():
    p = argparse.ArgumentParser(prog="stockinsta")
    s = p.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "publish"):
        q = s.add_parser(name)
        q.add_argument("kind", choices=["macro", "evening", "morning"])
        if name == "publish":
            q.add_argument("date")
            q.add_argument("--sha", required=True)
    s.add_parser("check-connection")
    s.add_parser("brief")   # 예약 작업의 Claude가 읽는 작성 규칙
    s.add_parser("check-briefing").add_argument("file", nargs="?", help="없으면 BRIEFING 환경변수")
    s.add_parser("backtest")
    s.add_parser("rehearse")
    a = p.parse_args()
    if a.cmd == "prepare":
        prepare(a.kind)
    elif a.cmd == "publish":
        publish(a.kind, a.date, a.sha)
    elif a.cmd == "backtest":
        backtest()
    elif a.cmd == "rehearse":
        rehearse()
    elif a.cmd == "brief":
        day = briefing_day()
        print(news.brief(day, now(), releases.week(day)))
    elif a.cmd == "check-briefing":
        raw = pathlib.Path(a.file).read_text("utf-8") if a.file else os.environ["BRIEFING"]
        print("브리핑 형식 정상:", ", ".join(i["title"] for i in news.given(raw, briefing_day())["issues"]))
    else:
        zernio.account_id()
        print(f"Zernio 연결 정상: @{HANDLE}")


if __name__ == "__main__":
    main()
