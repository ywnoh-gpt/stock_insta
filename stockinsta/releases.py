import requests
URLS = {"BLS": "https://www.bls.gov/schedule/news_release/bls.ics", "BEA": "https://apps.bea.gov/API/signup/release_dates.json"}
def probe():
    for k, u in URLS.items():
        try:
            r = requests.get(u, timeout=30, headers={"User-Agent": "stockinsta/1.0"})
            t = r.text
            print("PROBE", k, r.status_code, r.headers.get("content-type"), len(t)); print(t[:1500])
            for w in ("Consumer Price Index", "Employment Situation", "Producer Price Index", "Gross Domestic Product", "Personal Income and Outlays"):
                i = t.rfind(w); print("==", w, t.count(w), repr(t[max(0, i-250):i+500]) if i >= 0 else "")
        except Exception as e: print("PROBE", k, type(e).__name__, e)
