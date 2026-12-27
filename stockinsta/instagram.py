"""Instagram Graph API 캐러셀 게시. 토큰은 절대 출력하지 않는다."""
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

from .config import GRAPH_VERSION, HANDLE, IG_ACCOUNT_ID


def token():
    return os.environ["IG_ACCESS_TOKEN"].strip()


def refresh_token():
    """Instagram 로그인 토큰을 60일 연장하고 GitHub secret을 새 값으로 바꾼다."""
    check_account()
    if not token().startswith("IG"):
        print("Facebook 로그인 토큰은 여기서 연장할 수 없어 유효한지만 확인했습니다")
        return
    if not os.getenv("GH_TOKEN"):
        raise RuntimeError("SECRETS_PAT이 없어 토큰을 자동 연장할 수 없습니다")
    q = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": token()})
    try:
        with urllib.request.urlopen("https://graph.instagram.com/refresh_access_token?" + q, timeout=60) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"토큰 연장 실패: HTTP {e.code}") from None
    print(f"::add-mask::{d['access_token']}", flush=True)
    subprocess.run(["gh", "secret", "set", "IG_ACCESS_TOKEN", "--repo", os.environ["GITHUB_REPOSITORY"]],
                   input=d["access_token"], text=True, check=True)
    print(f"토큰 연장 완료: {d['expires_in'] // 86400}일 남음")


def api(method, path, **params):
    # IG로 시작하면 Instagram 로그인 토큰, 아니면 Facebook 로그인 토큰
    host = "graph.instagram.com" if token().startswith("IG") else "graph.facebook.com"
    q = urllib.parse.urlencode({**params, "access_token": token()})
    url = f"https://{host}/{GRAPH_VERSION}/{path}"
    req = urllib.request.Request(url + "?" + q) if method == "GET" else urllib.request.Request(url, data=q.encode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(body)["error"]
            body = f"code {err.get('code')}/{err.get('error_subcode')}: {err.get('message')}"
        except (ValueError, KeyError, TypeError):
            body = body[:200]
        raise RuntimeError(f"Instagram API HTTP {e.code} {body}".replace(token(), "***")) from None


def check_account():
    name = api("GET", IG_ACCOUNT_ID, fields="username").get("username")
    if name != HANDLE:
        raise RuntimeError(f"토큰의 계정이 @{HANDLE}이 아닙니다: @{name}")


def wait_ready(ident):
    for _ in range(40):
        status = api("GET", ident, fields="status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"이미지 처리 실패: {status}")
        time.sleep(4)
    raise RuntimeError("이미지 처리 시간 초과")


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


def publish(urls, caption, still_ok=lambda: True):
    """게시하고 링크를 돌려준다. 첫 줄(날짜 포함)이 같은 글이 있으면 다시 올리지 않는다."""
    check_account()
    title = caption.splitlines()[0]
    for m in api("GET", f"{IG_ACCOUNT_ID}/media", fields="caption,permalink", limit=25).get("data", []):
        if (m.get("caption") or "").split("\n")[0].strip() == title:
            print("이미 올라간 글입니다")
            return m.get("permalink", "")
    children = []
    for u in urls:
        wait_public(u)
        children.append(api("POST", f"{IG_ACCOUNT_ID}/media", image_url=u, is_carousel_item="true")["id"])
    for c in children:
        wait_ready(c)
    parent = api("POST", f"{IG_ACCOUNT_ID}/media", media_type="CAROUSEL", children=",".join(children), caption=caption)["id"]
    wait_ready(parent)
    if not still_ok():
        raise RuntimeError("개장 시각이 지나 예측을 올리지 않습니다")
    # 재시도하면 중복 게시될 수 있으므로 한 번만 호출한다
    media = api("POST", f"{IG_ACCOUNT_ID}/media_publish", creation_id=parent)["id"]
    return api("GET", media, fields="permalink").get("permalink", "")
