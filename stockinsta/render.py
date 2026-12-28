"""1080x1350 JPEG 7장(표지 + 6장). 브리핑은 남색, 밤 예측은 어두운, 아침 결과는 밝은 테마."""
import html
import os
import tempfile
import pathlib

from playwright.sync_api import sync_playwright

from .config import ASSETS, HANDLE, ROOT, THRESHOLD
from .news import when_kst
from .text import ICON, LABEL, change, day_ko, pct, price, reason, signal, vix_note

def e(s):
    return html.escape(s).replace("%를", "%\u2060를").replace("%로", "%\u2060로")   # 조사만 다음 줄로 넘어가지 않게


CSS = """
@font-face{font-family:P;src:url(%s);font-weight:45 920}
*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1350px;font-family:P,sans-serif;background:var(--bg);color:var(--ink);
 padding:72px 76px 60px;display:flex;flex-direction:column;letter-spacing:-.02em;font-variant-numeric:tabular-nums;word-break:keep-all}
body.night{--bg:#10141d;--panel:#1b212e;--ink:#f4f6fa;--mute:#a3adbf;--line:#dfe4ee;--rule:#333c4e;--UP:#ff6166;--DOWN:#5b97ff;--FLAT:#aab3c3}
body.day{--bg:#f1f4f8;--panel:#ffffff;--ink:#131a26;--mute:#566176;--line:#39445a;--rule:#cdd5e1;--UP:#d42a38;--DOWN:#1c5fd4;--FLAT:#667085;--hit:#0b7a53;--miss:#4a5264}
body.dusk{--bg:#25304a;--panel:#33405f;--ink:#f6f8fc;--mute:#bdc8dc;--line:#e3e9f4;--rule:#4a587a;--UP:#ff8f93;--DOWN:#8fbaff;--FLAT:#c6cede}
.top,.foot{display:flex;justify-content:space-between;font-size:32px;color:var(--mute);font-weight:500}
.foot{margin-top:auto;font-size:28px;padding-top:28px}
.name{display:flex;align-items:baseline;gap:20px;margin-top:52px;font-size:68px;font-weight:750}
.name small{font-size:34px;color:var(--mute);font-weight:500}
.call{display:flex;align-items:center;justify-content:space-between;margin-top:14px}
.big{font-size:176px;font-weight:850;line-height:1.12;letter-spacing:-.05em}
.big i{font-style:normal;font-size:.55em;vertical-align:.17em;margin-right:.18em}
.side{text-align:right;font-size:34px;color:var(--mute);font-weight:500;line-height:1.35}
.side b{display:block;font-size:92px;color:var(--ink);font-weight:750;line-height:1.1}
.UP{color:var(--UP)}.DOWN{color:var(--DOWN)}.FLAT{color:var(--FLAT)}
.bar{display:flex;gap:4px;height:26px;margin-top:26px}
.bar span{border-radius:5px;min-width:6px}
.legend{display:flex;justify-content:space-between;margin-top:14px;font-size:34px;color:var(--mute)}
.legend b{color:var(--ink);font-weight:650}
.legend .on b,.legend .on{color:var(--ink);font-weight:800}
.dot{display:inline-block;width:20px;height:20px;border-radius:5px;margin-right:12px}
body>*{flex-shrink:0}
svg{display:block;margin-top:34px}
.facts{display:flex;gap:48px;margin-top:26px;font-size:30px;color:var(--mute)}
.facts b{display:block;font-size:44px;color:var(--ink);font-weight:700;margin-top:4px}
.why{text-wrap:pretty;font-size:38px;line-height:1.45;font-weight:550;margin-top:30px}
.strip{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:34px}
.strip div{background:var(--panel);border-radius:16px;padding:20px 24px;font-size:31px;color:var(--mute)}
.strip b{display:block;font-size:40px;font-weight:750;margin-top:2px}
.half{margin-top:44px}.half+.half{border-top:2px solid var(--rule);padding-top:40px}
.half .name{margin-top:0;font-size:56px}.half .big{font-size:112px}.half .side b{font-size:68px}
.half .why{font-size:34px;margin-top:22px}.half .bar{margin-top:16px}
.verdict{display:flex;align-items:center;gap:18px;border-radius:18px;padding:20px 32px;margin-top:26px;font-size:50px;font-weight:800;color:#fff}
.hit{background:var(--hit)}.miss{background:var(--miss)}
.versus{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}
.versus div{background:var(--panel);border-radius:18px;padding:22px 30px;font-size:32px;color:var(--mute);font-weight:500}
.versus b{display:block;font-size:76px;font-weight:850;line-height:1.2;letter-spacing:-.04em}
.versus b i{font-style:normal;font-size:.6em;vertical-align:.13em;margin-right:.2em}
.half .verdict{font-size:40px;padding:14px 28px;margin-top:18px}.half .versus div{padding:16px 28px;font-size:29px}.half .versus b{font-size:60px}
.title{font-size:132px;font-weight:850;line-height:1.14;letter-spacing:-.05em;margin-top:60px}
.lead{font-size:44px;font-weight:550;color:var(--mute);margin-top:30px}
.count{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:40px}
.count div{background:var(--panel);border-radius:18px;padding:24px 30px;font-size:38px;font-weight:750}
.count b{display:block;font-size:84px;font-weight:800;line-height:1.1;color:var(--ink)}
.marks{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:52px}
.marks div{display:flex;align-items:center;background:var(--panel);border-radius:18px;padding:22px 28px;font-size:42px;font-weight:700}
.marks div:first-child{grid-column:1/-1}
.marks span{margin-left:auto;font-size:36px;font-weight:650}
.marks i{flex:none;font-style:normal;color:#fff;width:52px;height:52px;border-radius:50%%;display:grid;place-items:center;font-size:32px;font-weight:800;margin-right:20px}
.heads{display:grid;gap:14px;margin-top:44px}
.heads div{display:flex;align-items:center;gap:26px;background:var(--panel);border-radius:18px;padding:22px 30px;min-height:112px;font-size:42px;font-weight:700;line-height:1.25}
.heads i{flex:none;font-style:normal;font-size:52px;font-weight:850;color:var(--mute);width:40px}
.h{font-size:68px;font-weight:800;line-height:1.22;margin-top:52px;letter-spacing:-.04em;text-wrap:balance}
.tiles{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:36px}
.tiles div{background:var(--panel);border-radius:18px;padding:22px 28px;font-size:31px;color:var(--mute);font-weight:550}
.tiles b{display:block;font-size:62px;font-weight:800;color:var(--ink);line-height:1.2}
.tiles span{font-size:35px;font-weight:700}
.key{background:var(--panel);border-radius:18px;padding:24px 34px;margin-top:30px;font-size:34px;color:var(--mute);font-weight:550}
.key b{display:block;font-size:84px;font-weight:850;color:var(--ink);line-height:1.15;letter-spacing:-.04em}
ul{list-style:none;margin-top:32px;display:grid;gap:18px}
li{font-size:37px;line-height:1.38;font-weight:550;padding-left:34px;position:relative;text-wrap:pretty}
li:before{content:"";position:absolute;left:0;top:18px;width:14px;height:14px;border-radius:4px;background:var(--mute)}
.so{border-top:2px solid var(--rule);margin-top:28px;padding-top:24px;font-size:37px;line-height:1.38;font-weight:700;text-wrap:pretty}
.src{font-size:27px;color:var(--mute);margin-top:22px}
.vix{display:grid;grid-template-columns:auto 1fr;gap:32px;align-items:center;background:var(--panel);border-radius:18px;padding:16px 30px;margin-top:20px;font-size:30px;color:var(--mute);font-weight:550}
.vix b{display:block;font-size:60px;font-weight:800;color:var(--ink);line-height:1.1}
.vix span{font-size:30px;font-weight:700}
.vix p{font-size:32px;line-height:1.4;color:var(--ink);text-wrap:pretty}
.cal{display:grid;gap:14px;margin-top:36px}
.cal div{display:grid;grid-template-columns:230px 1fr;background:var(--panel);border-radius:18px;padding:24px 30px;font-size:42px;font-weight:750;line-height:1.3}
.cal small{display:block;font-size:31px;font-weight:500;color:var(--mute)}
"""


def bar(i):
    p = i["prob"]
    segs = "".join(f'<span style="flex:{p[k]};background:var(--{k})"></span>' for k in LABEL if p[k])
    leg = "".join(f'<span class="{"on" if k == i["call"] else ""}"><i class="dot" style="background:var(--{k})"></i>'
                  f'{LABEL[k]} <b>{p[k]}%</b></span>' for k in LABEL)
    return f'<div class="bar">{segs}</div><div class="legend">{leg}</div>'


def chart(i, height, start=None, end=None):
    """최근 종가 선 + 오늘의 ±1% 구간. 결과 슬라이드에는 실제 종가까지 잇는다."""
    ys = list(i["closes"])
    base, actual = ys[-1], i.get("close")
    lo_b, hi_b = base * (1 - THRESHOLD / 100), base * (1 + THRESHOLD / 100)
    every = ys + [lo_b, hi_b] + ([actual] if actual else [])
    lo, hi = min(every), max(every)
    W, top, H = 928, 12, height - 56
    X = lambda n: 8 + n * (W - 150) / (len(ys) - 1)
    Y = lambda v: top + (hi - v) / (hi - lo) * (H - top - 12)
    pts = " ".join(f"{X(n):.1f},{Y(v):.1f}" for n, v in enumerate(ys))
    x0, x1 = X(len(ys) - 1), W - 12
    s = (f'<svg width="{W}" height="{height}" viewBox="0 0 {W} {height}">'
         f'<rect x="{x0}" y="{Y(hi_b):.1f}" width="{x1 - x0}" height="{Y(lo_b) - Y(hi_b):.1f}" fill="var(--FLAT)" opacity=".38" rx="4"/>'
         f'<polyline points="{pts}" fill="none" stroke="var(--line)" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>')
    if actual:
        s += (f'<line x1="{x0}" y1="{Y(base):.1f}" x2="{x1 - 10}" y2="{Y(actual):.1f}" stroke="var(--{i["actual"]})" stroke-width="6" stroke-linecap="round"/>'
              f'<circle cx="{x1 - 10}" cy="{Y(actual):.1f}" r="11" fill="var(--{i["actual"]})" stroke="var(--bg)" stroke-width="4"/>')
    s += f'<circle cx="{x0}" cy="{Y(base):.1f}" r="9" fill="var(--line)" stroke="var(--bg)" stroke-width="4"/>'
    start = start or f"최근 {len(ys)}거래일 종가"
    end = end or ("실제 마감" if actual else "오늘 ±1%")
    s += (f'<g font-size="28" fill="var(--mute)"><text x="0" y="{height - 6}">{start}</text>'
          f'<text x="{W}" y="{height - 6}" text-anchor="end">{end}</text></g></svg>')
    return s


def big(k):
    return f'<div class="big {k}"><i>{ICON[k]}</i>{LABEL[k]}</div>'


def head(i):
    return f'<div class="name">{e(i["name"])}<small>{e(i["sub"])}</small></div>'


def verdict(i):
    """맞았는지 한 줄, 그 아래 예측과 실제를 나란히."""
    call, actual = i["call"], i["actual"]
    return (f'<div class="verdict {"hit" if i["hit"] else "miss"}">{"✓ 예측이 맞았어요" if i["hit"] else "✕ 예측이 틀렸어요"}</div>'
            f'<div class="versus"><div>어젯밤 예측<b class="{call}"><i>{ICON[call]}</i>{LABEL[call]}</b></div>'
            f'<div>실제 {LABEL[actual]}<b class="{actual}"><i>{ICON[actual]}</i>{pct(i["change"])}</b></div></div>')


def cover(kind, d):
    items = d["items"]
    if kind == "evening":
        n = {k: sum(i["call"] == k for i in items) for k in LABEL}
        return ('<div class="title">오늘 밤<br>미국장,<br>어디로 갈까?</div>'
                '<div class="lead">나스닥부터 엔비디아, 금, 원유까지</div>' + chart(items[0], 260, "나스닥 100 최근 20거래일", "오늘 밤은?")
                + '<div class="count">' + "".join(f'<div class="{k}">{ICON[k]} {LABEL[k]}<b>{n[k]}개</b></div>' for k in LABEL) + "</div>")
    t = d["total"]
    return (f'<div class="title">어젯밤 예측,<br>{len(items)}개 중 {d["hits"]}개<br>맞았어요</div>'
            f'<div class="lead">누적 적중률 {t["hits"] / t["count"]:.0%} ({t["count"]}개 중 {t["hits"]}개)</div><div class="marks">' + "".join(
                f'<div><i class="{"hit" if i["hit"] else "miss"}">{"✓" if i["hit"] else "✕"}</i>{e(i["name"])}'
                f'<span class="{i["actual"]}">{pct(i["change"])}</span></div>' for i in items) + "</div>")


def evening(i, first, rest):
    out = head(i) + f'<div class="call">{big(i["call"])}<div class="side">확률<b>{i["prob"][i["call"]]}%</b></div></div>' + bar(i)
    if first:
        out += chart(i, 190) + f'<p class="why">{e(signal(i))} {pct(i["move"])}. {e(reason(i))}</p>'
        out += '<div class="strip">' + "".join(
            f'<div>{e(x["name"])}<b class="{x["call"]}">{ICON[x["call"]]} {LABEL[x["call"]]}</b></div>' for x in rest) + "</div>"
        return out
    close = i["closes"][-1]
    return out + chart(i, 330) + (
        f'<div class="facts"><div>{e(signal(i))}<b>{pct(i["move"])}</b></div><div>최근 5거래일<b>{pct(i["week"])}</b></div>'
        f'<div>직전 종가<b>{price(i, close)}</b></div></div><p class="why">{e(reason(i))}</p>')


def morning(i, vix=None):
    extra = ""
    if vix:
        k = tone(vix["change"])
        extra = (f'<div class="vix"><div>VIX<b>{vix["close"]:.1f}</b><span class="{k}">{ICON[k]} {pct(vix["change"])}</span></div>'
                 f'<p>{e(vix_note(vix))}</p></div>')
    return head(i) + verdict(i) + chart(i, 140 if vix else 270) + (
        f'<div class="facts"><div>직전 종가<b>{price(i, i["closes"][-1])}</b></div><div>어제 종가<b>{price(i, i["close"])}</b></div></div>'
        f'<p class="legend" style="margin-top:{22 if vix else 34}px">어젯밤 매긴 확률</p>{bar(i)}') + extra


def pair(items, kind):
    out = ""
    for i in items:
        if kind == "evening":
            body = (f'<div class="call">{big(i["call"])}<div class="side">확률<b>{i["prob"][i["call"]]}%</b></div></div>{bar(i)}'
                    f'<p class="why">{e(signal(i))} {pct(i["move"])}. {e(reason(i))}</p>')
        else:
            body = verdict(i) + bar(i)
        out += f'<section class="half">{head(i)}{body}</section>'
    return out


def line(i, height, end):
    """기준선 없이 한 달 흐름만 보여주는 선."""
    ys, W, H = i["closes"], 928, height - 50
    lo, hi = min(ys), max(ys)
    pts = [(8 + n * (W - 24) / (len(ys) - 1), 14 + (hi - v) / ((hi - lo) or 1) * (H - 28)) for n, v in enumerate(ys)]
    return (f'<svg width="{W}" height="{height}" viewBox="0 0 {W} {height}"><polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" '
            f'fill="none" stroke="var(--line)" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="11" fill="var(--ink)" stroke="var(--bg)" stroke-width="4"/>'
            f'<g font-size="28" fill="var(--mute)"><text x="0" y="{height - 4}">20거래일 전</text>'
            f'<text x="{W}" y="{height - 4}" text-anchor="end">{end}</text></g></svg>')


def tone(x):
    return "UP" if x > 0 else "DOWN" if x < 0 else "FLAT"


def macro(m):
    items, n = m["items"], m["news"]
    by = {i["ticker"]: i for i in items}
    closed = day_ko(m["previous_session"])
    if n:
        yield ('<div class="title">오늘 미국장,<br>이것만은<br>알고 가요</div><div class="lead">거시경제와 주요 이슈 3가지</div><div class="heads">'
               + "".join(f'<div><i>{k}</i>{e(i["title"])}</div>' for k, i in enumerate(n["issues"], 1)) + "</div>")
    else:
        yield ('<div class="title">오늘 미국장,<br>지표부터<br>보고 가요</div><div class="lead">금리, 환율, 지수 한눈에</div><div class="tiles">'
               + "".join(f'<div>{e(i["name"])}<b>{i["value"]}</b></div>' for i in (items[0], items[1], items[2], items[5])) + "</div>")
    yield (f'<div class="h">숫자로 보는 시장</div><div class="lead" style="margin-top:12px;font-size:36px">{closed} 마감 기준</div><div class="tiles">' + "".join(
        f'<div>{e(i["name"])}<b>{i["value"]}</b><span class="{tone(i["change"])}">{ICON[tone(i["change"])]} {change(i)}</span></div>' for i in items) + "</div>")
    out = ""
    for t in ("^TNX", "KRW=X"):
        i = by[t]
        k = tone(i["month"])
        out += (f'<section class="half">{head(i)}<div class="call"><div class="big">{i["value"]}</div>'
                f'<div class="side">20거래일 동안<b class="{k}">{i["month"]:+.2f}{i["unit"]}</b></div></div>{line(i, 236, closed)}</section>')
    yield out
    for k, i in enumerate(n["issues"] if n else [], 1):
        yield (f'<div class="lead" style="margin-top:48px;font-size:38px">이슈 {k}</div><div class="h" style="margin-top:8px">{e(i["title"])}</div>'
               f'<div class="key">{e(i["number_label"])}<b>{e(i["number"])}</b></div><ul>' + "".join(f"<li>{e(p)}</li>" for p in i["points"])
               + f'</ul><div class="so">{e(i["why"])}</div><div class="src">출처: {e(", ".join(s["name"] for s in i["sources"]))}</div>')
    if not m["events"]:
        return
    rows = ""
    for x in m["events"]:
        day, clock = when_kst(x)
        rows += f'<div><span>{day_ko(day).split("월 ")[1]}<small>{clock or "하루 종일"}</small></span><span>{e(x["name"])}<small>{e(x["note"])}</small></span></div>'
    yield f'<div class="h">앞으로 일주일 일정</div><div class="lead" style="margin-top:12px;font-size:36px">한국시간 기준</div><div class="cal">{rows}</div>'


THEME = {"macro": "dusk", "evening": "night", "morning": "day"}
TITLE = {"macro": " 미국장 브리핑", "evening": " 밤 미국장 예측", "morning": " 미국장 결과"}


def slides(kind, d):
    if kind == "macro":
        return list(macro(d))
    items = d["items"]
    assert len(items) == len(ASSETS) == 7
    if kind == "evening":
        singles = [evening(items[0], True, items[1:])] + [evening(i, False, None) for i in items[1:5]]
    else:
        singles = [morning(items[0], d.get("vix"))] + [morning(i) for i in items[1:5]]
    return [cover(kind, d), *singles, pair(items[5:], kind)]


def pages(kind, d):
    bodies = slides(kind, d)
    title = day_ko(d["date"]) + TITLE[kind]
    note = "정보 제공용 · 투자 권유 아님" if kind == "macro" else "직전 종가 대비 ±1% 기준 · 투자 권유 아님"
    css = CSS % (ROOT / "assets/PretendardVariable.woff2").as_uri()
    for n, body in enumerate(bodies, 1):
        yield (f'<!doctype html><meta charset="utf-8"><style>{css}</style><body class="{THEME[kind]}">'
               f'<div class="top"><span>{title}</span><span>{n}/{len(bodies)}</span></div>{body}'
               f'<div class="foot"><span>@{HANDLE}</span><span>{note}</span></div>')


def render(kind, d, out):
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.jpg"):   # 장수가 줄어든 날 예전 이미지가 섞이지 않게
        old.unlink()
    exe = os.getenv("CHROME_PATH")
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        b = pw.chromium.launch(executable_path=exe) if exe else pw.chromium.launch(channel="chrome")
        page = b.new_page(viewport={"width": 1080, "height": 1350})
        for n, src in enumerate(pages(kind, d), 1):
            f = pathlib.Path(tmp, f"{n}.html")
            f.write_text(src, encoding="utf-8")
            page.goto(f.as_uri())
            page.evaluate("document.fonts.ready")
            if page.evaluate("Math.max(document.querySelector('.foot').getBoundingClientRect().bottom-1291,document.body.scrollWidth-1080)") > 0:
                raise RuntimeError(f"{n}번 슬라이드 내용이 화면을 넘칩니다")
            page.screenshot(path=out / f"{n:02d}.jpg", type="jpeg", quality=93)
        b.close()
