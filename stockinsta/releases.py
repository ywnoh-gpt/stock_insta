"""예측 게시물에 알릴 미국 주요 지표의 발표 시각."""
import datetime as dt
import functools

import requests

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
