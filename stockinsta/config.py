"""바꾸고 싶은 값은 대부분 여기에 있습니다."""
import datetime as dt
import pathlib
from dataclasses import dataclass
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")

HANDLE = "nasdaq_g.o.d"                # 다른 계정에 잘못 올리는 것을 막는 확인용
IG_ACCOUNT_ID = "17841473194835010"
GRAPH_VERSION = "v27.0"

THRESHOLD = 1.0                        # ±1% 이내면 횡보
EVENING_NOT_BEFORE = dt.time(21, 55)   # KST, 예측 데이터를 뽑는 시각
SETTLE_MINUTES = 20                    # 마감 뒤 종가가 확정되기를 기다리는 시간


@dataclass(frozen=True)
class Asset:
    ticker: str
    name: str
    sub: str
    tag: str
    proxy: str | None = None           # 개장 전 움직임을 대신 읽을 선물
    proxy_name: str | None = None
    unit: str = "$"


# 슬라이드 순서: 나스닥 1장 + 종목 4장 + 금/원유 1장
ASSETS = [
    Asset("^NDX", "나스닥 100", "NDX", "나스닥", "NQ=F", "나스닥 선물", ""),
    Asset("NVDA", "엔비디아", "NVDA", "엔비디아"),
    Asset("MU", "마이크론", "MU", "마이크론"),
    Asset("TSM", "TSMC", "TSM", "TSMC"),
    Asset("GOOGL", "알파벳", "GOOGL", "구글"),
    Asset("GLD", "금", "GLD ETF", "금", "GC=F", "금 선물"),
    Asset("USO", "원유", "USO ETF", "원유", "CL=F", "WTI 선물"),
]
