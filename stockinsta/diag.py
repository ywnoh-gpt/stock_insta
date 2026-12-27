import datetime as dt
from . import market as m
now=dt.datetime.now(dt.timezone.utc)
for t in ["NQ=F","GC=F","CL=F","QQQ","GLD","USO","NVDA","TSM"]:
    b=m._history(t,start=(now-dt.timedelta(days=25)).date(),interval="5m",prepost=True)["Close"].tz_convert("UTC")
    print(t)
    for d in sorted({x.date() for x in b.index}):
        x=b[[i.date()==d for i in b.index]]
        pre=x[[i.hour<13 for i in x.index]]
        print("  ",d,f"{d:%a}","전체",len(x),"13시UTC 이전",len(pre),"마지막",pre.index[-1].strftime("%H:%M") if len(pre) else None)
