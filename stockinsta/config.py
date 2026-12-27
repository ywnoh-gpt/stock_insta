"""바꾸고 싶은 값은 대부분 여기에 있습니다."""
import datetime as dt
import pathlib
from dataclasses import dataclass
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")

HANDLE = "nasdaq_g.o.d"                # 다른 계정에 잘못 올리는 것을 막는 확인용

THRESHOLD = 1.0                        # ±1% 이내면 횡보
EVENING_NOT_BEFORE = dt.time(21, 55)   # KST, 예측 데이터를 뽑는 시각
NEWS_MODEL = "claude-opus-5-6"         # 이슈를 찾고 요약하는 모델
SETTLE_MINUTES = 20                    # 마감 뒤 종가가 확정되기를 기다리는 시간


@dataclass(frozen=True)
class Asset:
    ticker: str
    name: str
    sub: str
    tag: str
    proxy: str | None = None           # 장전 거래가 없는 지수는 ETF로 읽는다
    proxy_name: str | None = None
    unit: str = "$"


# 슬라이드 순서: 나스닥 1장 + 종목 4장 + 금/원유 1장
ASSETS = [
    Asset("^NDX", "나스닥 100", "NDX", "나스닥", "QQQ", "장전 QQQ", ""),
    Asset("NVDA", "엔비디아", "NVDA", "엔비디아"),
    Asset("MU", "마이크론", "MU", "마이크론"),
    Asset("TSM", "TSMC", "TSM", "TSMC"),
    Asset("GOOGL", "알파벳", "GOOGL", "구글"),
    Asset("GLD", "금", "GLD ETF", "금"),
    Asset("USO", "원유", "USO ETF", "원유"),
]

# 거시 브리핑 지표: (티커, 이름, 설명, 형식). 형식이 rate면 등락을 %p로 적는다
INDICATORS = [
    ("^GSPC", "S&P 500", "미국 대형주 500", "{:,.0f}"),
    ("^IXIC", "나스닥 종합", "기술주 중심", "{:,.0f}"),
    ("^TNX", "미 10년물 금리", "국채 금리", "rate"),
    ("^VIX", "VIX", "시장 불안 지수", "{:.1f}"),
    ("DX-Y.NYB", "달러 인덱스", "주요 통화 대비 달러", "{:.1f}"),
    ("KRW=X", "원/달러 환율", "1달러에 몇 원", "{:,.0f}원"),
    ("GLD", "금 ETF (GLD)", "GLD ETF", "${:,.0f}"),
    ("USO", "원유 ETF (USO)", "USO ETF", "${:,.0f}"),
]
