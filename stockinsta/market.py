"""미국 증시 일정과 Yahoo Finance 시세."""
import datetime as dt
import functools
import time

import exchange_calendars as xc
import pandas as pd
import yfinance as yf

from .config import ET


@functools.lru_cache
def calendar():
    return xc.get_calendar("XNYS")


def is_session(day):
    return calendar().is_session(pd.Timestamp(day))


def previous_session(day):
    return calendar().previous_session(pd.Timestamp(day)).date()


def next_session(day):
    return calendar().next_session(pd.Timestamp(day)).date()


def open_close(day):
    c, s = calendar(), pd.Timestamp(day)
    return c.session_open(s).to_pydatetime(), c.session_close(s).to_pydatetime()


def last_started_session(now):
    """now 시점에 이미 개장한 가장 최근 거래일."""
    day = now.astimezone(ET).date()
    if is_session(day) and now >= open_close(day)[0]:
        return day
    return calendar().date_to_session(pd.Timestamp(day - dt.timedelta(days=1)), "previous").date()


def _history(ticker, **kw):
    error = None
    for attempt in range(4):
        try:
            df = yf.Ticker(ticker).history(auto_adjust=False, **kw).dropna(subset=["Close"])
            if len(df):
                return df
            error = "빈 응답"
        except Exception as e:  # yfinance는 요청 제한·네트워크 오류를 여러 타입으로 던진다
            error = e
        time.sleep(5 * 2 ** attempt)
    raise RuntimeError(f"{ticker} 시세를 받지 못했습니다: {error}")


def daily(ticker):
    df = _history(ticker, period="2y", interval="1d")
    df.index = [t.date() for t in df.index]
    return df[~df.index.duplicated(keep="last")]


def intraday(ticker, now):
    df = _history(ticker, start=(now - dt.timedelta(days=9)).date(), interval="5m", prepost=True)
    return df["Close"].tz_convert("UTC")


def closes_until(df, last_day):
    """last_day까지의 일봉. 마지막 봉이 last_day가 아니면 오래된 데이터이므로 중단한다."""
    df = df[[d <= last_day for d in df.index]]
    if not len(df) or df.index[-1] != last_day:
        raise RuntimeError(f"{last_day} 종가가 아직 없습니다")
    return df


def closes_near(df, last_day):
    """환율처럼 미국 휴장일과 달력이 다른 지표용. 며칠 이상 묵은 값이면 중단한다."""
    df = df[[d <= last_day for d in df.index]]
    if not len(df) or (last_day - df.index[-1]).days > 3:
        raise RuntimeError(f"{last_day} 무렵 시세가 없습니다")
    return df


def premarket_move(asset, prev_day, prev_close, target, now):
    """직전 정규장 마감 이후 지금까지의 등락률(%). 최근 시세가 없으면 None."""
    bars = intraday(asset.proxy or asset.ticker, now)
    got = f"{len(bars)}개 {bars.index[0]} ~ {bars.index[-1]}"
    bars = bars[bars.index < pd.Timestamp(now)]
    print(f"{asset.proxy or asset.ticker} 5분봉 {got}, {now:%m-%d %H:%M} 이전 마지막 {bars.index[-1] if len(bars) else None}")
    if not len(bars) or pd.Timestamp(now) - bars.index[-1] > pd.Timedelta(hours=2):
        return None
    if asset.proxy:
        before = bars[bars.index < pd.Timestamp(open_close(prev_day)[1])]
        if not len(before):
            return None
        base = before.iloc[-1]
    else:
        if bars.index[-1].tz_convert(ET).date() != target:
            return None
        base = prev_close
    return float((bars.iloc[-1] / base - 1) * 100)
