"""시안 3개를 순서대로 한 번 게시한다. 같은 externalId가 있으면 새로 만들지 않는다."""
import os
import pathlib
import sys

sys.path.insert(0, ".")
from stockinsta import zernio

base = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ['GITHUB_SHA']}/samples"
for kind in ("macro", "evening", "morning"):
    d = pathlib.Path("samples", kind)
    urls = [f"{base}/{kind}/{p.name}" for p in sorted(d.glob("*.jpg"))]
    assert len(urls) == 7
    print(kind, zernio.publish(urls, (d / "caption.txt").read_text("utf-8"), f"sample-2026-12-24-{kind}"), flush=True)
