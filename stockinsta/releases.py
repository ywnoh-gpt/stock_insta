"""미국 주요 지표와 연준 일정. 예측 본문의 안내와, 이슈를 조사하지 못한 날 브리핑의 일정표에 쓴다."""
import datetime as dt
import functools

import requests

from . import market
from .config import ET, KST

BEA_URL = "https://apps.bea.gov/API/signup/release_dates.json"
BEA = {"Gross Domestic Product": "GDP", "Personal Income and Outlays": "PCE 물가"}
# 노동통계국(BLS)은 자동 접속을 막아 공개된 연간 일정을 옮겨 적었다. 모두 동부시간 8:30.
# 해마다 https://www.bls.gov/schedule/ 에서 다음 해 일정을 더한다. 일정이 바뀌면 여기도 고친다.
BLS_TIME = dt.time(8, 30)
BLS = {2027: {
    "고용보고서": "01-08 02-05 03-05 04-02 05-07 06-04 07-02 08-06 09-03 10-08 11-05 12-03",
    "CPI(소비자물가)": "01-13 02-11 03-10 04-13 05-12 06-10 07-14 08-11 09-14 10-14 11-10 12-10",
    "PPI(생산자물가)": "01-14 02-12 03-12 04-14 05-13 06-11 07-15 08-10 09-10 10-15 11-12 12-15"}}

NOTES = {"고용보고서": "고용이 식는지 확인", "CPI(소비자물가)": "금리 방향을 가르는 물가", "PPI(생산자물가)": "기업이 겪는 물가 압력",
         "GDP": "경제 성장 속도", "PCE 물가": "연준이 기준으로 삼는 물가"}
# 연준이 공개한 2027년 일정. 결정은 회의 둘째 날 동부시간 14:00, 의사록은 3주 뒤 같은 시각.
# https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
FOMC = [dt.date.fromisoformat(x) for x in ("2026-12-09", "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28", "2027-09-15", "2027-11-17")]


@functools.cache
def bea_schedule():
    r = requests.get(BEA_URL, timeout=30, headers={"User-Agent": "stockinsta/1.0"})
    r.raise_for_status()
    return r.json()


def bea(day):
    data, out = bea_schedule(), []
    for key, name in BEA.items():
        times = {dt.datetime.fromisoformat(x) for x in data[key]["release_dates"]}
        out += [(t, name) for t in times if t.astimezone(ET).date() == day]
    return out


def on(day):
    """그날(동부시간) 나오는 지표를 시각순으로. 일정을 못 가져와도 예측 게시는 막지 않는다."""
    found = []
    if day.year in BLS:
        found = [(dt.datetime.combine(day, BLS_TIME, ET), name) for name, days in BLS[day.year].items() if f"{day:%m-%d}" in days.split()]
    elif day.year > max(BLS):
        print(f"::warning::{day.year}년 고용·물가 발표 일정이 releases.py에 없습니다")
    try:
        found += bea(day)
    except Exception as e:   # 형식이 바뀌어도 본문 한 줄 때문에 게시가 멈추면 안 된다
        print(f"::warning::GDP·PCE 발표 일정을 가져오지 못했습니다: {type(e).__name__}")
    return [{"name": n, "at": t.astimezone(KST).isoformat(timespec="minutes")} for t, n in sorted(found)]


def week(day):
    """그날부터 7일 안의 공식 일정. 브리핑 일정과 같은 모양."""
    out = []
    for n in range(8):
        d = day + dt.timedelta(days=n)
        for x in on(d):
            t = dt.datetime.fromisoformat(x["at"]).astimezone(ET)
            out.append((d, f"{t:%H:%M}", x["name"], NOTES[x["name"]]))
        if d in FOMC:
            out.append((d, "14:00", "연준 금리 결정", "FOMC 회의 결과 발표"))
        if d - dt.timedelta(weeks=3) in FOMC:
            out.append((d, "14:00", "연준 의사록 공개", "지난 FOMC 회의 내용"))
        if d.weekday() < 5 and not market.is_session(d):
            out.append((d, "", "미국 증시 휴장", "이날은 거래가 없어요"))
    return [dict(zip(("date", "time_et", "name", "note"), (str(d), *x))) for d, *x in sorted(out)][:5]
