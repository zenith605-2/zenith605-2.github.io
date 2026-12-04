#!/usr/bin/env python3
"""홈·가이드 페이지에 검색엔진용 구조화 데이터(JSON-LD)를 넣는다. (2026-12-05)

여러 번 돌려도 같다: <script type="application/ld+json" id="ld-auto"> 블록을 지우고 다시 넣는다.
가이드를 다시 굽는 빌더(i18n_build.py 등)를 돌린 뒤에는 이 스크립트를 한 번 더 돌린다.

  python3 tools/add_jsonld.py          # 쓰기
  python3 tools/add_jsonld.py --dry    # 바뀔 파일만 출력

넣는 값은 페이지에 이미 있는 것(title·description·canonical·lang)과 git 날짜뿐이다.
평점·설치 수처럼 바뀌는 숫자는 넣지 않는다.
"""
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://actparty.app"
PLAY = "https://play.google.com/store/apps/details?id=kr.testerparty.tester_party"
LOGO = SITE + "/img/icon-192.png"
ORG = {"@type": "Organization", "name": "ACT Party", "url": SITE + "/", "logo": LOGO}

LABELS = {
    "en": ("Home", "Guides"),
    "ko": ("홈", "가이드"),
    "ja": ("ホーム", "ガイド"),
    "zh-Hans": ("首页", "指南"),
    "zh-Hant": ("首頁", "指南"),
}
GUIDE_DIRS = {"guides": "en", "ko/guides": "ko", "ja/guides": "ja",
              "zh-Hans/guides": "zh-Hans", "zh-Hant/guides": "zh-Hant"}

BLOCK_RE = re.compile(r'<script type="application/ld\+json" id="ld-auto">.*?</script>\n', re.S)


def meta(src, pat):
    m = re.search(pat, src, re.S)
    return html.unescape(m.group(1).strip()) if m else None


def git_dates(path):
    rel = str(path.relative_to(ROOT))
    out = subprocess.run(["git", "-C", str(ROOT), "log", "--follow", "--format=%aI", "--", rel],
                         capture_output=True, text=True).stdout.split()
    return (out[-1], out[0]) if out else (None, None)


def crumb(items):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(items)]}


def home_graph():
    return [
        ORG,
        {"@type": "WebSite", "name": "ACT Party", "url": SITE + "/", "publisher": {"@id": SITE + "/#org"}},
        {"@type": "MobileApplication", "name": "ACT Party", "operatingSystem": "Android",
         "applicationCategory": "DeveloperApplication", "url": PLAY,
         "description": "Developers test each other's Android apps to fill the 12 testers Google requires "
                        "for a closed test. The app records daily opens from usage stats.",
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "publisher": {"@id": SITE + "/#org"}},
    ]


def guide_graph(path, src, lang, guides_url):
    home_l, guides_l = LABELS[lang]
    canonical = meta(src, r'<link rel="canonical" href="([^"]+)"') or (SITE + "/" + str(path.relative_to(ROOT)))
    title = meta(src, r"<title>(.*?)</title>")
    if path.name == "index.html":
        return [crumb([(home_l, SITE + "/"), (guides_l, canonical)])]
    title = re.sub(r"\s*\|\s*ACT Party\s*$", "", title or "")
    pub, mod = git_dates(path)
    art = {"@type": "Article", "headline": title[:110], "inLanguage": lang,
           "mainEntityOfPage": canonical, "url": canonical,
           "image": SITE + "/img/og-en.png",
           "author": ORG, "publisher": ORG}
    desc = meta(src, r'<meta name="description" content="([^"]*)"')
    if desc:
        art["description"] = desc
    if pub:
        art["datePublished"], art["dateModified"] = pub, mod
    return [art, crumb([(home_l, SITE + "/"), (guides_l, guides_url), (title, canonical)])]


def inject(path, graph, dry):
    src = path.read_text(encoding="utf-8")
    data = {"@context": "https://schema.org", "@graph": graph}
    block = ('<script type="application/ld+json" id="ld-auto">'
             + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
             + "</script>\n")
    new = BLOCK_RE.sub("", src)
    if "</head>" not in new:
        print("SKIP no </head>:", path)
        return False
    new = new.replace("</head>", block + "</head>", 1)
    if new == src:
        return False
    print("update", path.relative_to(ROOT))
    if not dry:
        path.write_text(new, encoding="utf-8")
    return True


def main():
    dry = "--dry" in sys.argv
    n = 0
    hg = home_graph()
    hg[0] = dict(ORG, **{"@id": SITE + "/#org"})
    n += inject(ROOT / "index.html", hg, dry)
    for d, lang in GUIDE_DIRS.items():
        folder = ROOT / d
        if not folder.is_dir():
            continue
        guides_url = SITE + "/" + d + "/"
        for p in sorted(folder.glob("*.html")):
            n += inject(p, guide_graph(p, p.read_text(encoding="utf-8"), lang, guides_url), dry)
    print(n, "files", "(dry)" if dry else "")


if __name__ == "__main__":
    main()
