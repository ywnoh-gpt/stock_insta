# stock_insta

미국장이 열리는 날마다 `@nasdaq_g.o.d`에 6장짜리 캐러셀을 두 번 올립니다. GitHub Actions에서 돌아갑니다.

| 시각 (KST) | 내용 |
|---|---|
| 밤 10시쯤 (월~금) | 예측: 나스닥 100 1장, 엔비디아·마이크론·TSMC·알파벳 각 1장, 금/원유 1장 |
| 아침 6시쯤 (화~토) | 같은 순서로 적중/빗나감, 실제 등락률, 누적 적중률 |

휴장일에는 올리지 않습니다. 본문(캡션)과 해시태그도 함께 올라갑니다.

## 처음 한 번 설정

1. 이 코드를 `main`에 합칩니다. 예약 실행은 기본 브랜치에서만 동작합니다.
2. Settings → Secrets and variables → Actions → New repository secret에서 `IG_ACCESS_TOKEN`을 추가합니다.
   - 인스타그램은 비즈니스 또는 크리에이터 계정이어야 하고, 토큰에 콘텐츠 게시 권한이 있어야 합니다.
   - `IG`로 시작하는 토큰은 `graph.instagram.com`, 나머지는 `graph.facebook.com`으로 보냅니다.
3. Actions → 인스타그램 게시 → Run workflow → `check-token`으로 토큰을 확인합니다. 글은 올라가지 않습니다.

4. `IG`로 시작하는 토큰은 60일마다 만료됩니다. 이 저장소의 Secrets 쓰기 권한만 가진 fine-grained PAT를 `SECRETS_PAT`으로 추가하면 매달 두 번 자동으로 연장합니다. PAT의 만료일도 확인하세요. Facebook 로그인 토큰은 자동 연장하지 않으니 만료 없는 시스템 사용자 토큰을 쓰세요.

설정이 끝나면 매번 승인하거나 실행할 일은 없습니다. 게시나 토큰 연장이 실패하면 워크플로가 실패로 표시됩니다.
토큰이 없으면 이미지와 본문만 `data/날짜/`에 저장하고 실패로 표시합니다.
저장소는 public이어야 합니다. 인스타그램이 이미지 주소를 직접 읽어 갑니다.

## 예측 방법

- 판정: 직전 종가 대비 +1% 초과 상승, -1% 미만 하락, 그 사이 횡보
- 확률: 장전 거래 등락(나스닥 100은 QQQ ETF)에 최근 변동성과 2년간의 등락 분포를 더해 계산
- 금은 GLD, 원유는 USO ETF 종가로 채점합니다. 선물은 월물이 바뀔 때 가격이 튀고 휴일 전날 장전 시세가 비는 날이 있어 쓰지 않습니다.
- 뉴스는 반영하지 않습니다.

종목, 기준 폭, 계정은 `stockinsta/config.py`에서 바꿉니다.

## 로컬 실행

```
pip install -r requirements.txt pytest
python -m pytest
python tests/preview.py          # 가짜 시세로 preview/에 그리기
python -m stockinsta rehearse    # 최근 거래일을 실제 시세로 재현
python -m stockinsta backtest
```

크롬이 필요합니다. 설치 위치가 다르면 `CHROME_PATH`로 지정하세요.
