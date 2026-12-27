"""1080x1350 JPEG 6장. 밤 예측은 어두운 테마, 아침 결과는 밝은 테마."""
import html
import os
import tempfile
import pathlib

from playwright.sync_api import sync_playwright

from .config import ASSETS, HANDLE, ROOT, THRESHOLD
from .text import ICON, LABEL, day_ko, pct, price, reason, signal, verdict

def e(s):
    return html.escape(s).replace("%를", "%\u2060를").replace("%로", "%\u2060로")   # 조사만 다음 줄로 넘어가지 않게


CSS = """
@font-face{font-family:P;src:url(%s);font-weight:45 920}
*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1350px;font-family:P,sans-serif;background:var(--bg);color:var(--ink);
 padding:72px 76px 60px;display:flex;flex-direction:column;letter-spacing:-.02em;font-variant-numeric:tabular-nums;word-break:keep-all}
body.night{--bg:#10141d;--panel:#1b212e;--ink:#f4f6fa;--mute:#a3adbf;--line:#dfe4ee;--rule:#333c4e;--UP:#ff6166;--DOWN:#5b97ff;--FLAT:#aab3c3;--on:#10141d}
body.day{--bg:#f1f4f8;--panel:#ffffff;--ink:#131a26;--mute:#566176;--line:#39445a;--rule:#cdd5e1;--UP:#d42a38;--DOWN:#1c5fd4;--FLAT:#667085;--on:#ffffff}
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
.stamp{font-size:44px;font-weight:800;border-radius:999px;padding:14px 38px;margin-left:auto;align-self:center;letter-spacing:0}
.hit{background:var(--ink);color:var(--on)}.miss{border:4px solid var(--mute);color:var(--mute)}
.score{font-size:46px;font-weight:750;margin-top:40px}.score small{font-size:32px;color:var(--mute);font-weight:500;margin-left:16px}
"""


def bar(i):
    p = i["prob"]
    segs = "".join(f'<span style="flex:{p[k]};background:var(--{k})"></span>' for k in LABEL if p[k])
    leg = "".join(f'<span class="{"on" if k == i["call"] else ""}"><i class="dot" style="background:var(--{k})"></i>'
                  f'{LABEL[k]} <b>{p[k]}%</b></span>' for k in LABEL)
    return f'<div class="bar">{segs}</div><div class="legend">{leg}</div>'


def chart(i, height):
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
    end = "실제 마감" if actual else "오늘 ±1%"
    s += (f'<g font-size="28" fill="var(--mute)"><text x="0" y="{height - 6}">최근 {len(ys)}거래일 종가</text>'
          f'<text x="{W}" y="{height - 6}" text-anchor="end">{end}</text></g></svg>')
    return s


def big(k, word=None):
    return f'<div class="big {k}"><i>{ICON[k]}</i>{word or LABEL[k]}</div>'


def head(i, stamp=False):
    s = ""
    if stamp:
        s = f'<span class="stamp {"hit" if i["hit"] else "miss"}">{"적중" if i["hit"] else "빗나감"}</span>'
    return f'<div class="name">{e(i["name"])}<small>{e(i["sub"])}</small>{s}</div>'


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


def morning(i, first, r):
    out = head(i, True) + (f'<div class="call">{big(i["actual"], pct(i["change"]))}</div>')
    if first:
        t = r["total"]
        out += chart(i, 250) + f'<p class="why">{e(verdict(i))}</p>'
        out += (f'<div class="score">{len(r["items"])}개 중 {r["hits"]}개 적중'
                f'<small>누적 {t["hits"] / t["count"]:.0%} ({t["hits"]}/{t["count"]})</small></div>')
        out += '<div class="strip" style="margin-top:22px">' + "".join(
            f'<div>{"○" if x["hit"] else "✕"} {e(x["name"])}<b class="{x["actual"]}">{pct(x["change"])}</b></div>'
            for x in r["items"][1:]) + "</div>"
        return out
    return out + chart(i, 330) + (
        f'<div class="facts"><div>직전 종가<b>{price(i, i["closes"][-1])}</b></div><div>어제 종가<b>{price(i, i["close"])}</b></div>'
        f'</div><p class="why">{e(verdict(i))}</p><p class="legend" style="margin-top:34px">어젯밤 예측</p>{bar(i)}')


def pair(items, kind):
    out = ""
    for i in items:
        if kind == "evening":
            body = f'<div class="call">{big(i["call"])}<div class="side">확률<b>{i["prob"][i["call"]]}%</b></div></div>{bar(i)}'
            why = f'{signal(i)} {pct(i["move"])}. {reason(i)}'
        else:
            body = f'<div class="call">{big(i["actual"], pct(i["change"]))}</div>{bar(i)}'
            why = verdict(i)
        out += f'<section class="half">{head(i, kind == "morning")}{body}<p class="why">{e(why)}</p></section>'
    return out


def pages(kind, d):
    items = d["items"]
    assert len(items) == len(ASSETS) == 7
    first = evening(items[0], True, items[1:]) if kind == "evening" else morning(items[0], True, d)
    mid = [evening(i, False, None) if kind == "evening" else morning(i, False, d) for i in items[1:5]]
    title = day_ko(d["date"]) + (" 밤 미국장 예측" if kind == "evening" else " 미국장 결과")
    note = "직전 종가 대비 ±1% 기준 · 투자 권유 아님"
    css = CSS % (ROOT / "assets/PretendardVariable.woff2").as_uri()
    for n, body in enumerate([first, *mid, pair(items[5:], kind)], 1):
        yield (f'<!doctype html><meta charset="utf-8"><style>{css}</style><body class="{"night" if kind == "evening" else "day"}">'
               f'<div class="top"><span>{title}</span><span>{n}/6</span></div>{body}'
               f'<div class="foot"><span>@{HANDLE}</span><span>{note}</span></div>')


def render(kind, d, out):
    out.mkdir(parents=True, exist_ok=True)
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
