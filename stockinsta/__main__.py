"""python -m stockinsta prepare evening|morning  /  publish evening|morning DATE --sha SHA"""
import argparse
import datetime as dt
import json
import os
import time

from . import instagram, market, model, render, text
from .config import ASSETS, ET, EVENING_NOT_BEFORE, KST, ROOT, SETTLE_MINUTES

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
            "items": items}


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
    r = {"date": f["date"], "items": items, "hits": sum(i["hit"] for i in items)}
    past = [json.loads(p.read_text("utf-8")) for p in DATA.glob("*/morning.json") if p.parent.name < f["date"]] + [r]
    r["total"] = {"days": len(past), "hits": sum(x["hits"] for x in past), "count": sum(len(x["items"]) for x in past)}
    return r


def prepare(kind):
    if kind == "evening":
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
    opens = market.open_close(day)[0]
    if kind == "morning" and not load(date, "evening").get("permalink"):
        print("::warning::전날 예측이 게시되지 않아 결과도 올리지 않습니다")
        return
    if kind == "evening" and now() >= opens:
        raise SystemExit("개장 시각이 지나 예측을 올리지 않습니다")
    base = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{sha}/data/{date}/{kind}"
    d["permalink"] = instagram.publish([f"{base}/{n:02d}.jpg" for n in range(1, 7)], d["caption"],
                                       (lambda: now() < opens) if kind == "evening" else (lambda: True)) or "published"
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
    render.render("evening", f, DATA / "evening")
    render.render("morning", r, DATA / "morning")
    for name, c in (("evening", text.evening_caption(f)), ("morning", text.morning_caption(r))):
        (DATA / name / "caption.txt").write_text(c, "utf-8")
        print(c, "\n")
    print([(i["ticker"], i["move"], i["move_source"]) for i in f["items"]])


def main():
    p = argparse.ArgumentParser(prog="stockinsta")
    s = p.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "publish"):
        q = s.add_parser(name)
        q.add_argument("kind", choices=["evening", "morning"])
        if name == "publish":
            q.add_argument("date")
            q.add_argument("--sha", required=True)
    s.add_parser("check-token")
    s.add_parser("refresh-token")
    s.add_parser("backtest")
    s.add_parser("rehearse")
    a = p.parse_args()
    if a.cmd == "prepare":
        prepare(a.kind)
    elif a.cmd == "publish":
        publish(a.kind, a.date, a.sha)
    elif a.cmd == "backtest":
        backtest()
    elif a.cmd == "refresh-token":
        instagram.refresh_token()
    elif a.cmd == "rehearse":
        rehearse()
    else:
        instagram.check_account()
        print(f"토큰 정상: @{instagram.HANDLE}")


if __name__ == "__main__":
    main()
