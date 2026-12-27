"""Zernio API v2로 인스타그램 캐러셀 게시. API 키는 절대 출력하지 않는다."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from .config import HANDLE

BASE = "https://api.zernio.com/v2"


def api(method, path, body=None, idempotency_key=None, **query):
    key = os.environ.get("ZERNIO_API_KEY", "").strip()
    if not key:
        raise RuntimeError("저장소 Actions secret에 ZERNIO_API_KEY가 없습니다")
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": "carousel-publisher/1.0"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    url = BASE + path + ("?" + urllib.parse.urlencode(query) if query else "")
    req = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), headers, method=method)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:   # 즉시 게시는 응답까지 몇 분 걸릴 수 있다
                return json.load(r)
        except urllib.error.HTTPError as e:
            # 조회만 다시 시도한다. 게시 요청은 다음 예약 실행이 externalId로 확인한 뒤 이어받는다.
            if method == "GET" and attempt < 3 and (e.code == 429 or e.code >= 500):
                time.sleep(5 * 2 ** attempt)
                continue
            text = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(text)["error"]
                text = f"{err.get('code')}: {err.get('message')}"
            except (ValueError, KeyError, TypeError, AttributeError):
                text = text[:200]
            raise RuntimeError(f"Zernio API HTTP {e.code} {text}".replace(key, "***")) from None
        except (urllib.error.URLError, TimeoutError) as e:
            if method == "GET" and attempt < 3:
                time.sleep(5 * 2 ** attempt)
                continue
            raise RuntimeError(f"Zernio API에 연결하지 못했습니다: {e}") from None


def account_id():
    found = api("GET", "/accounts", platform="instagram", limit=100)["data"]
    mine = [a for a in found if (a.get("username") or "").lstrip("@").lower() == HANDLE.lower()]
    if not mine:
        raise RuntimeError(f"Zernio에 인스타그램 @{HANDLE} 계정이 연결되어 있지 않습니다")
    ok = [a for a in mine if a["status"] == "connected" and a.get("isEnabled", True) and not a.get("needsReconnection")]
    if not ok:
        raise RuntimeError(f"Zernio에서 @{HANDLE} 계정을 다시 연결해야 합니다")
    return ok[0]["id"]


def wait_public(url):
    for _ in range(12):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                if r.headers.get_content_type() == "image/jpeg":
                    return
        except urllib.error.URLError:
            pass
        time.sleep(5)
    raise RuntimeError("이미지 주소가 공개되어 있지 않습니다. 저장소가 public인지 확인하세요")


def wait_published(post):
    """게시가 끝날 때까지 기다려 인스타그램 주소를 돌려준다."""
    for _ in range(60):
        leg = next((p for p in post["platforms"] if p["platform"] == "instagram"), {})
        if leg.get("status") == "published":
            return leg.get("platformPostUrl") or "published"
        if leg.get("status") in ("failed", "cancelled"):
            raise RuntimeError(f"인스타그램 게시 실패: {(leg.get('error') or {}).get('message') or leg['status']}")
        if leg.get("hold"):
            raise RuntimeError(f"Zernio가 게시를 보류했습니다: {leg['hold'].get('reason')}")
        time.sleep(10)
        post = api("GET", f"/posts/{post['id']}")
    raise RuntimeError("게시가 아직 끝나지 않았습니다. 다음 예약 실행이 이어서 확인합니다")


def publish(urls, caption, external_id, still_ok=lambda: True):
    """external_id(날짜-종류)가 같은 글이 이미 있으면 새로 만들지 않고 이어받는다."""
    account = account_id()
    old = [p for p in api("GET", "/posts", externalId=external_id, limit=10)["data"] if p["status"] != "cancelled"]
    if old:
        post = old[0]
        if post["status"] == "failed":
            print("실패했던 글을 다시 게시합니다")
            if not still_ok():
                raise RuntimeError("개장 시각이 지나 예측을 올리지 않습니다")
            api("POST", f"/posts/{post['id']}/retries", body={})
            time.sleep(10)
            post = api("GET", f"/posts/{post['id']}")
        return wait_published(post)
    for u in urls:
        wait_public(u)
    if not still_ok():
        raise RuntimeError("개장 시각이 지나 예측을 올리지 않습니다")
    return wait_published(api("POST", "/posts", idempotency_key=external_id, body={
        "content": caption,
        "mediaItems": [{"type": "image", "url": u} for u in urls],
        "platforms": [{"platform": "instagram", "accountId": account}],
        "publishNow": True,
        "externalId": external_id,
    }))
