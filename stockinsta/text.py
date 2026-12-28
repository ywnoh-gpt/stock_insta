"""슬라이드 문장과 인스타그램 본문."""
import datetime as dt

from .config import ASSETS, HANDLE
from .news import when_kst

LABEL = {"UP": "상승", "FLAT": "횡보", "DOWN": "하락"}
ICON = {"UP": "▲", "FLAT": "■", "DOWN": "▼"}
BY_TICKER = {a.ticker: a for a in ASSETS}


def pct(x):
    x = round(x, 2) + 0.0
    return f"{x:+.2f}%" if x else "0.00%"


def price(item, value):
    return f"{BY_TICKER[item['ticker']].unit}{value:,.2f}"


def day_ko(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.month}월 {d.day}일({'월화수목금토일'[d.weekday()]})"


def signal(item):
    """개장 전 흐름을 어디서 읽었는지."""
    a = BY_TICKER[item["ticker"]]
    if item["move_source"] == "beta":
        return "QQQ로 추정"
    return a.proxy_name or "개장 전 거래"


def reason(item):
    p, call, move = item["prob"], item["call"], item["move"]
    second = max((k for k in p if k != call), key=lambda k: p[k])
    if p[call] - p[second] < 5:
        return f"{LABEL[second]} 확률도 {p[second]}%로 비슷해 어느 쪽이든 열려 있어요."
    if call == "FLAT":
        if item["sigma"] <= 1.3:
            return f"개장 후 평소 변동폭이 ±{item['sigma']:.1f}% 정도라 1% 안에서 끝날 가능성이 가장 커요."
        return "한쪽으로 1%를 넘길 만큼 뚜렷한 움직임이 아직 없어요."
    if (move > 0) == (call == "UP") and abs(move) > 1:
        return "이 흐름이 마감까지 유지되기만 해도 1%를 넘겨요."
    return f"개장 후 평소 변동폭이 ±{item['sigma']:.1f}%로 커서 1% 안에 머물 가능성이 낮아요."


def _tags(extra):
    return " ".join("#" + t for t in ["미국주식", "나스닥", "미국증시"] + [a.tag for a in ASSETS[1:]] + extra)


def change(i):
    """거시 지표의 하루 등락. 금리는 %p."""
    x = i["change"] + 0.0
    return (f"{x:+.2f}" if x else "0.00") + i["unit"]


def event_time(x):
    day, clock = when_kst(x)
    return day_ko(day) + (f" {clock}" if clock else "")


def macro_caption(m):
    n = m["news"]
    lines = [f"{day_ko(m['date'])} 미국장 브리핑" + (": 오늘의 이슈 3가지" if n else ": 지표와 일정"), ""]
    if n:
        for k, i in enumerate(n["issues"], 1):
            lines += [f"{k}. {i['title']}", i["why"], ""]
    lines.append(f"{day_ko(m['previous_session'])} 마감 기준")
    lines += [f"· {i['name']} {i['value']} ({change(i)})" for i in m["items"]]
    if m["events"]:
        lines += ["", "일주일 일정 (한국시간)"] + [f"· {event_time(x)} {x['name']}" for x in m["events"]]
    if n:
        lines += ["", "이슈 출처: " + ", ".join(dict.fromkeys(s["name"] for i in n["issues"] for s in i["sources"])),
                  "이슈 요약은 AI가 기사와 발표 자료를 검색해 정리했어요."]
    lines += ["", "오늘 밤 예측은 다음 게시물에서 이어져요.", "",
              "정보 제공용이며 투자 권유가 아닙니다. 투자 판단과 책임은 본인에게 있습니다.",
              f"@{HANDLE}", "", "#미국주식 #나스닥 #미국증시 #거시경제 #미국금리 #환율 #연준 #경제뉴스 #증시브리핑 #서학개미"]
    return "\n".join(lines)


def release_note(f):
    """지표가 나오는 날의 안내. 겨울에는 예측 뒤에, 서머타임에는 예측 전에 발표된다."""
    issued, out = dt.datetime.fromisoformat(f["issued_at"]), []
    by_time = {}
    for x in f.get("releases", []):
        by_time.setdefault(dt.datetime.fromisoformat(x["at"]), []).append(x["name"])
    for t, names in by_time.items():
        what = f"{day_ko(t.date().isoformat())} {t:%H:%M} 미국 {', '.join(names)} 발표"
        out.append(f"📌 {what} 예정(한국시간). 발표 전에 계산한 예측이라 결과에 따라 흐름이 크게 바뀔 수 있어요." if t > issued
                   else f"📌 {what}(한국시간). 발표 뒤 시세로 계산한 예측이에요.")
    return "\n".join(out)


def repost_note(kind, d):
    if kind == "macro":
        return "장이 열린 뒤 내용을 보강해 다시 올린 브리핑이에요."
    t = dt.datetime.fromisoformat(d["issued_at"])
    return f"장이 열린 뒤 다시 올린 글이에요. 예측은 개장 전인 {t:%H:%M}(한국시간)에 계산한 그대로예요."


def evening_caption(f):
    lines = [f"{day_ko(f['date'])} 밤 미국장 예측", ""]
    for i in f["items"]:
        lines.append(f"{ICON[i['call']]} {i['name']} {LABEL[i['call']]} {i['prob'][i['call']]}%")
    ndx = f["items"][0]
    if note := release_note(f):
        lines += ["", note]
    lines += ["", f"장전 거래에서 나스닥 100 ETF(QQQ)는 직전 마감 대비 {pct(ndx['move'])}. {reason(ndx)}", "",
              "판정 기준은 직전 종가 대비 ±1%예요. 1% 넘게 오르면 상승, 1% 넘게 내리면 하락, 그 사이는 횡보.",
              "금은 GLD, 원유는 USO ETF 종가로 채점해요.",
              "결과는 내일 아침에 맞았든 틀렸든 그대로 올릴게요.", "",
              "오늘 나스닥, 어떻게 보세요? 댓글로 남겨주세요.", "",
              "개장 전 시세와 과거 변동성으로 계산한 통계적 확률이며 투자 권유가 아닙니다. 투자 판단과 책임은 본인에게 있습니다.",
              f"@{HANDLE}", "", _tags(["주식예측", "서학개미"])]
    return "\n".join(lines)


def vix_note(v):
    where = "안에서" if v["inside"] else "밖으로"
    return f"전날 VIX로 본 S&P 500 하루 변동폭은 ±{v['expected']:.2f}%, 실제는 {pct(v['spx'])}로 예상 범위 {where} 움직였어요."


def morning_caption(r):
    lines = [f"{day_ko(r['date'])} 미국장 예측 결과: {len(r['items'])}개 중 {r['hits']}개 적중", ""]
    for i in r["items"]:
        mark = "⭕" if i["hit"] else "❌"
        lines.append(f"{mark} {i['name']} {pct(i['change'])} (예측 {LABEL[i['call']]} → 실제 {LABEL[i['actual']]})")
    t = r["total"]
    lines += ["", f"누적 적중률 {t['hits'] / t['count']:.0%} ({t['count']}개 중 {t['hits']}개, {t['days']}거래일)", ""]
    if v := r.get("vix"):
        lines += [f"VIX(시장 불안 지수) {v['close']:.1f} ({pct(v['change'])})", vix_note(v), ""]
    lines += ["판정 기준은 직전 종가 대비 ±1%, 금은 GLD, 원유는 USO ETF 종가 기준이에요.",
              "다음 예측은 미국장이 열리는 날 밤 10시쯤 올라와요.", "",
              "과거 적중률이 앞으로의 수익을 보장하지 않으며 투자 권유가 아닙니다. 투자 판단과 책임은 본인에게 있습니다.",
              f"@{HANDLE}", "", _tags(["예측결과", "서학개미"])]
    return "\n".join(lines)
