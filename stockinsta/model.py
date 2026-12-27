"""상승/횡보/하락 확률.

당일 등락 = 개장 전까지 이미 움직인 폭 + 남은 시간의 변동.
남은 변동은 최근 변동성(EWMA)에 과거 2년의 실제 충격 분포를 곱해 만든다.
뉴스나 방향성에 대한 의견은 넣지 않는다.
"""
import numpy as np

from .config import THRESHOLD

CLASSES = ["UP", "FLAT", "DOWN"]


def classify(pct):
    pct = round(pct, 2)
    return "UP" if pct > THRESHOLD else "DOWN" if pct < -THRESHOLD else "FLAT"


def volatility(close):
    """(다음 거래일 변동성, 과거의 표준화 충격)"""
    r = np.diff(np.log(np.asarray(close, float)))
    if len(r) < 120:
        raise ValueError("변동성을 계산할 일봉이 부족합니다")
    var, z = float(np.var(r[:60])), []
    for i, x in enumerate(r):
        if i >= 60:
            z.append(x / var ** 0.5)
        var = 0.94 * var + 0.06 * x * x
    z = np.array(z)
    return var ** 0.5, (z - z.mean()) / z.std()


def session_share(open_, close):
    """하루 분산 중 정규장에서 생기는 비율."""
    o, c = np.asarray(open_, float), np.asarray(close, float)
    total = np.var(np.log(c[1:] / c[:-1]))
    return float(np.clip(np.var(np.log(c[1:] / o[1:])) / total, 0.4, 1.0))


def probabilities(open_, close, move_pct):
    sigma, z = volatility(close)
    sd = sigma * session_share(open_, close) ** 0.5
    pct = (np.exp(np.log1p(move_pct / 100) + sd * z) - 1) * 100
    p = np.array([(pct > THRESHOLD).mean(), (abs(pct) <= THRESHOLD).mean(), (pct < -THRESHOLD).mean()])
    whole = np.floor(p * 100).astype(int)
    for i in np.argsort(-(p * 100 - whole))[: 100 - whole.sum()]:
        whole[i] += 1
    return dict(zip(CLASSES, map(int, whole))), sd * 100


def pick(prob):
    """가장 높은 확률. 동률이면 횡보를 우선한다."""
    return max(["FLAT", "UP", "DOWN"], key=lambda k: prob[k])


def beta(close, index_close):
    j = close.to_frame("a").join(index_close.to_frame("b"), how="inner").pct_change().dropna().tail(250)
    return float(j["a"].cov(j["b"]) / j["b"].var())
