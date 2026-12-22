"""앱별 정적 페이지 + 사이트맵 생성기.

board.html / app.html 은 브라우저에서 데이터를 불러온다. 사람에게는 충분하지만
크롤러는 그 안을 못 본다. 검색 유입이 웹을 만드는 이유이므로, 앱마다 내용이
HTML 에 박힌 페이지를 따로 굽는다.

    python web/build.py

앱이 늘거나 설명이 바뀌면 다시 돌린다. 결과는 web/a/{package}/index.html.
"""
import html
import io
import datetime
import kw_pages
import og_card
import json
import re
import os
import shutil
import sys
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
SITE = 'https://actparty.app'

# 캐시 버전은 index.html 한 군데서만 관리한다. 여기 숫자를 따로 적어 두면
# 사이트를 올릴 때마다 이 파일만 옛 버전으로 남는다 (v74 로 26개 남아 있었다).
CACHE_V = re.search(r'app\.css\?v=(\d+)',
                    io.open('index.html', encoding='utf-8').read()).group(1)
# 끝의 referrer 는 출처 이름표다 — Play Console 이 "사이트 앱 페이지에서 온
# 설치"를 따로 센다 (2026-09-21, 광고·사이트·공유 중 어디서 오는지 몰랐다).
ACT_STORE = ('https://play.google.com/store/apps/details'
             '?id=kr.testerparty.tester_party'
             '&referrer=utm_source%3Dactparty_site%26utm_medium%3Dapp_page')

SUPABASE_URL = 'https://eedqzvckdxfcuoyycivu.supabase.co'
SUPABASE_KEY = 'sb_publishable_hF3_Mw-TybTPGxXPBx4M3Q_sPKe06UU'

STATIC_PAGES = [
    ('/', '1.0'),
    ('/board.html', '0.9'),
    ('/check.html', '0.9'),
    ('/guides/', '0.8'),
    ('/ko/test-pumasi.html', '0.9'),
    ('/android-closed-testing.html', '0.9'),
    ('/guides/test-swap.html', '0.8'),
    ('/a/', '0.6'),
    ('/guides/what-google-checks.html', '0.8'),
    ('/guides/daily-opens-data.html', '0.8'),
    ('/guides/why-testers-drop.html', '0.7'),
    ('/guides/production-form.html', '0.8'),
    ('/guides/google-group.html', '0.8'),
    ('/guides/country-availability.html', '0.8'),
    ('/guides/blocked-screens.html', '0.8'),
    ('/guides/closed-test-setup.html', '0.8'),
    ('/guides/troubleshooting.html', '0.8'),
    ('/guides/app-not-available.html', '0.8'),
]


def public_apps():
    """anon 키로 부른다 — 로그인 없이 읽히는 게 이 설계의 전제다."""
    req = urllib.request.Request(
        f'{SUPABASE_URL}/rest/v1/rpc/public_apps',
        data=b'{}',
        headers={
            'apikey': SUPABASE_KEY,
            'Authorization': f'Bearer {SUPABASE_KEY}',
            'Content-Type': 'application/json',
        })
    # anon 은 statement_timeout 3초다. public_apps 는 평소 0.2~1.4초인데 DB 가 바쁘면
    # 3초를 넘겨 500 으로 끊긴다 — 10/6 05:05·22:11 빌드가 이걸로 실패했다.
    # 잠깐 쉬었다 다시 부른다.
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == 3:
                raise
            time.sleep(15 * (attempt + 1))


# /a/ 페이지는 검색용이라 영어로 굽는다. 그런데 앱에서 기록을 공유할 때
# 찍히는 QR 이 여기로 오고, 그 그림은 주로 한국어 카톡방에서 돈다
# (2026-09-22). 문구마다 한국어를 data-ko 로 붙여 두고, 한국어 기기(또는
# 사이트에서 한국어를 고른 사람)면 화면에서 바꿔 끼운다.
KO_TEXT = [('>App board<', '앱 보드'), ('>Guides<', '가이드'), ('>My apps<', '내 앱'), ('>Privacy<', '개인정보처리방침'), ('>Terms<', '이용약관'), ('1. Join the Google Group', '1. 구글 그룹 가입'), ('Membership is what lets Google show you the test build.', '그룹에 가입해야 구글이 테스트 빌드를 보여 줘요.'), ('Opt in to the test', '테스트 참여 (옵트인)'), ('Use the same Google account you join with.', '그룹에 가입한 구글 계정 그대로 쓰세요.'), ('Install from Play', 'Play에서 설치'), ('The link only opens after you are opted in.', '옵트인을 마쳐야 이 링크가 열려요.'), ('Get it on Google Play', 'Google Play에서 받기'), ('Released — anyone can install it.', '출시된 앱이라 누구나 설치할 수 있어요.'), ('>Package<', '패키지'), ('>Developer karma<', '개발자 카르마'), ('>Finished trades<', '완료한 품앗이'), ('Test this app, get testers back', '이 앱을 테스트하고, 테스터를 돌려받으세요'), ('Get ACT Party — free', 'ACT Party 무료로 받기'), ('Open on the board', '보드에서 열기'), ('View on Play', 'Play에서 보기'), ('Apps looking for testers right now', '지금 테스터를 찾는 앱'), ('Test one of these and its developer tests yours back.', '이 중 하나를 테스트하면 그 개발자가 내 앱을 테스트해 줘요.'), ('See the whole board →', '보드 전체 보기 →'), ('← All apps looking for testers', '← 테스터를 찾는 모든 앱')]

KO_SCRIPT = """<script>
(function () {
  var l = '';
  try { l = localStorage.getItem('lang') || ''; } catch (_) {}
  if (!l) {
    var ls = navigator.languages || [navigator.language || 'en'];
    l = String(ls[0] || '').toLowerCase().indexOf('ko') === 0 ? 'ko' : 'en';
  }
  if (l !== 'ko') return;
  document.documentElement.lang = 'ko';
  document.querySelectorAll('[data-ko]').forEach(function (el) {
    el.textContent = el.getAttribute('data-ko');
  });
})();
</script>"""


def add_ko(out):
    head, body = out.split('<body>', 1)
    for en, ko in KO_TEXT:
        esc = html.escape(ko, quote=True)
        if en.startswith('>') and en.endswith('<'):
            word = en[1:-1]
            body = body.replace(en, f'><span data-ko="{esc}">{word}</span><')
        else:
            body = body.replace(en, f'<span data-ko="{esc}">{en}</span>')
    body = body.replace('</body>', KO_SCRIPT + '\n</body>')
    return head + '<body>' + body


# 검색에 올릴 만큼 내용이 있는 앱만 색인한다 (2026-11-12). 711개 페이지가 83~126단어로
# 대부분 같은 안내 문구라 구글이 앱 페이지 79개를 "크롤링됨 - 색인 안 됨"으로 뺐고,
# 사이트 전체 색인도 32개에 머물렀다. 설명이 짧은 페이지는 noindex,follow 로 두고
# (주소·링크는 그대로) 사이트맵에서 뺀다. 설명이 채워지면 다음 빌드에서 자동으로 올라간다.
RICH_MIN = 200


def is_rich(a):
    return len(a.get('description') or '') + len(a.get('long_description') or '') >= RICH_MIN


GUIDES_TESTING = [
    ('/guides/test-swap.html', 'How to swap closed tests with other developers'),
    ('/guides/closed-test-setup.html', 'Setting up a closed test so testers can actually install'),
    ('/guides/why-testers-drop.html', 'Why testers disappear during closed testing'),
    ('/guides/app-not-available.html', 'Fixing "App not available" for testers'),
    ('/closed-testing-14-days.html', 'What the 14 days of closed testing look like'),
]
GUIDES_RELEASED = [
    ('/guides/production-form.html', 'Answering the production access form'),
    ('/guides/what-google-checks.html', 'What Google checks before granting production'),
    ('/closed-testing-14-days.html', 'What the 14 days of closed testing look like'),
]


def apps_index(listed):
    """/a/ — 색인할 앱 페이지를 한곳에서 링크한다 (2026-11-27). 지금까지 앱 페이지로 가는
    정적 링크가 없어서(보드는 JS 로 그린다) 구글은 사이트맵으로만 앱 페이지를 알았다."""
    e = html.escape
    rich = [a for a in listed if is_rich(a)]
    looking = [a for a in rich if a.get('recruiting') and not a.get('released_at')]
    released = [a for a in rich if a.get('released_at')]
    other = [a for a in rich if a not in looking and a not in released]

    def lst(rows):
        return '\n'.join(
            f'      <li><a href="/a/{e(a["package_name"])}/">{e(a.get("name") or a["package_name"])}</a>'
            f' <span class="muted">— {e((a.get("description") or "")[:90])}</span></li>'
            for a in sorted(rows, key=lambda x: (x.get('name') or '').lower()))

    def sec(title, ko, rows):
        if not rows:
            return ''
        return (f'  <div class="card" style="margin-bottom:16px">\n'
                f'    <h2 style="font-size:17px;margin:0 0 8px"><span data-ko="{e(ko)}">{e(title)}</span> ({len(rows)})</h2>\n'
                f'    <ul style="margin:0;padding-left:18px;line-height:1.8">\n{lst(rows)}\n    </ul>\n  </div>\n')

    return add_ko(f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Android apps in closed testing on ACT Party</title>
<meta name="description" content="{len(rich)} Android apps listed on ACT Party: {len(looking)} looking for closed testers right now, {len(released)} already released on Google Play after their closed test.">
<link rel="canonical" href="{SITE}/a/">
<link rel="stylesheet" href="/assets/app.css?v={CACHE_V}">
</head>
<body>
<header class="top">
  <div class="wrap">
    <a class="brand" href="/"><span class="dot">ACT</span> ACT Party</a>
    <nav>
      <a href="/board.html">App board</a>
      <a href="/guides/">Guides</a>
      <a href="/console.html">My apps</a>
    </nav>
  </div>
</header>
<div class="wrap narrow" style="padding-top:28px">
  <h1 style="font-size:24px;margin:0 0 6px">Android apps on ACT Party</h1>
  <p class="muted" style="margin:0 0 18px">Developers list their app here to find the 12 closed testers Google Play asks for, by testing each other's apps.</p>
{sec('Looking for closed testers', '테스터를 찾는 앱', looking)}{sec('Released on Google Play', 'Google Play에 출시한 앱', released)}{sec('Other apps', '그 밖의 앱', other)}</div>
<footer class="bot"><div class="wrap"><p>
  <a href="/">ACT Party</a> · <a href="/guides/">Guides</a> ·
  <a href="/privacy.html">Privacy</a> · <a href="/terms.html">Terms</a></p></div></footer>
</body>
</html>
""")


BOARD_TEXT = {
    'ko': dict(
        path='/ko/test-pumasi.html', alt='/android-closed-testing.html', lang='ko',
        title='비공개 테스트 품앗이 — 테스터를 찾는 안드로이드 앱 보드 | ACT Party',
        desc='비공개 테스트 테스터 12명이 필요한 안드로이드 앱 {n}개. 하나 골라 테스트하면 그 개발자가 내 앱을 테스트해 줍니다.',
        h1='안드로이드 비공개 테스트 품앗이',
        sub='지금 테스터를 찾는 앱 {n}개 — 하나 테스트하면 그 개발자가 내 앱을 테스트해 줘요.',
        cta='ACT Party 받고 내 앱 올리기', how='비공개 테스트 하는 법', how_href='/ko/closed-testing-how.html',
        more='출시한 앱 · 전체 목록', other='English'),
    'en': dict(
        path='/android-closed-testing.html', alt='/ko/test-pumasi.html', lang='en',
        title='Android closed testing — apps looking for testers right now (free swap) | ACT Party',
        desc='{n} Android apps that need 12 closed testers. Test one and its developer tests yours back.',
        h1='Android closed testing',
        sub='{n} apps looking for closed testers now — test one and its developer tests yours back.',
        cta='Get ACT Party and list your app', how='How to swap closed tests', how_href='/guides/test-swap.html',
        more='Released apps · full list', other='한국어'),
}


def board_page(lang, listed):
    """검색해서 들어오면 바로 앱 보드가 보이는 페이지 (2026-11-27 사용자 "테스트잇처럼 앱보드가
    바로 나와야지, 뭔 글이 이렇게 많아"). 글은 how 페이지로 따로 뺐다."""
    e = html.escape
    t = BOARD_TEXT[lang]
    # 지금 실제로 돌아가는 앱만 — 7일 안에 주인이 들어왔고, 아직 12명이 안 찼고, 옵트인이 안 깨진 앱.
    # 모집 표시만 남은 앱까지 넣으면 565개가 되고, 신청해도 답이 없는 앱이 섞인다.
    cut = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=7)).strftime('%Y-%m-%dT%H:%M:%S')
    rec = [a for a in listed
           if a.get('recruiting') and not a.get('released_at') and not a.get('owner_left')
           and not a.get('optin_broken') and (a.get('last_seen_at') or '')[:19] >= cut
           and (a.get('current_testers') or 0) < (a.get('needed_testers') or 12)]
    rec.sort(key=lambda x: x.get('last_seen_at') or '', reverse=True)
    n = len(rec)
    cards = '\n'.join(
        f'''    <a class="mini" href="/a/{e(a['package_name'])}/">
      {f'<img src="{e(a["icon_url"])}" alt="" loading="lazy">' if a.get('icon_url')
       else f'<span class="ph">{e((a.get("name") or "?")[:1].upper())}</span>'}
      <span class="nm">{e(a.get('name') or a['package_name'])}</span>
      <span class="muted">{a.get('current_testers') or 0}/{a.get('needed_testers') or 12}</span>
    </a>''' for a in rec)
    other_lang = 'en' if lang == 'ko' else 'ko'
    shots = '\n'.join(f'    <img src="/img/kw/{lang}_{n}.jpg" alt="ACT Party" width="160" height="284" loading="lazy" style="flex:none;width:160px;height:auto;border-radius:12px">'
                       for n in ('01_board', '03_calendar', '04_today', '02_setup', '05_free'))
    kwl = ' · '.join(f'<a href="{u}">{e(x)}</a>' for u, x in kw_pages.links(lang))
    return f"""<!DOCTYPE html>
<html lang="{t['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(t['title'])}</title>
<meta name="description" content="{e(t['desc'].format(n=n))}">
<link rel="canonical" href="{SITE}{t['path']}">
<link rel="alternate" hreflang="{lang}" href="{SITE}{t['path']}">
<link rel="alternate" hreflang="{other_lang}" href="{SITE}{t['alt']}">
<link rel="alternate" hreflang="x-default" href="{SITE}/android-closed-testing.html">
<meta property="og:title" content="{e(t['h1'])} | ACT Party">
<meta property="og:description" content="{e(t['sub'].format(n=n))}">
<meta property="og:url" content="{SITE}{t['path']}">
<meta property="og:image" content="{SITE}/img/{'og-ko-pumasi' if lang == 'ko' else 'og-en-t4t'}.png">
<link rel="stylesheet" href="/assets/app.css?v={CACHE_V}">
</head>
<body>
<header class="top">
  <div class="wrap">
    <a class="brand" href="/"><span class="dot">ACT</span> ACT Party</a>
    <nav>
      <a href="{t['how_href']}">{e(t['how'])}</a>
      <a href="{t['alt']}" hreflang="{other_lang}">{e(t['other'])}</a>
    </nav>
  </div>
</header>
<div class="wrap" style="padding-top:22px">
  <h1 style="font-size:26px;margin:0 0 4px">{e(t['h1'])}</h1>
  <p class="muted" style="margin:0 0 14px">{e(t['sub'].format(n=n))}</p>
  <p style="margin:0 0 18px"><a class="btn" href="{ACT_STORE}" rel="noopener">{e(t['cta'])}</a></p>
  <div style="display:flex;gap:8px;overflow-x:auto;margin:0 0 18px">
{shots}
  </div>
  <div class="minis">
{cards}
  </div>
  <p style="margin:18px 0 0"><a href="/a/">{e(t['more'])}</a> · <a href="{t['how_href']}">{e(t['how'])}</a></p>
  <p class="muted" style="margin:10px 0 0;line-height:1.9">{kwl}</p>
</div>
<footer class="bot"><div class="wrap"><p>
  <a href="/">ACT Party</a> · <a href="/privacy.html">Privacy</a> · <a href="/terms.html">Terms</a></p></div></footer>
</body>
</html>
"""


def page(a, others=()):
    return add_ko(_page(a, others))


def _page(a, others=()):
    e = html.escape
    name = a.get('name') or ''
    pkg = a.get('package_name') or ''
    dev = a.get('developer_name') or 'Developer'
    desc = a.get('description') or ''
    cur = a.get('current_testers') or 0
    need = a.get('needed_testers') or 12
    icon = a.get('icon_url') or ''
    karma = a.get('owner_karma') or 0
    done = a.get('owner_completed') or 0
    # 비공개 테스트 중인 앱은 스토어 페이지가 공개적으로 404 다.
    # 출시 표시가 된 앱만 링크를 건다 — 깨진 링크는 안 거는 것만 못하다.
    store = (f'https://play.google.com/store/apps/details?id={pkg}'
             if pkg and a.get('released_at') else '')
    # 앱 주인이 쓴 긴 설명 — 페이지마다 다른 유일한 본문이라 검색에 보이게 싣는다
    long_desc = (a.get('long_description') or '').strip()[:3000]
    looking = bool(a.get('recruiting')) and not a.get('released_at')
    if a.get('_og_card'):
        og_image_tags = (f'<meta property="og:image" content="{SITE}/a/{e(pkg)}/og.png?v={a["_og_card"]}">\n'
                         '<meta property="og:image:width" content="1200">\n'
                         '<meta property="og:image:height" content="630">\n'
                         '<meta name="twitter:card" content="summary_large_image">')
    else:
        og_image_tags = (f'<meta property="og:image" content="{e(icon) if icon else SITE + "/img/og-en.png"}">\n'
                         '<meta name="twitter:card" content="summary">')
    # 네이버(한국어 검색)에 제목이 영어로만 나와서 한국어를 앞에 둔다 (11/27 사용자 요청)
    headline = (f'{name} — 비공개 테스터 모집 · closed testers' if looking
                else f'{name} — 안드로이드 앱 · Android app')
    robots = '' if is_rich(a) else '<meta name="robots" content="noindex,follow">\n'
    about_card = (f'''  <div class="card" style="margin-bottom:16px">
    <h2 style="font-size:17px;margin:0 0 8px">About {e(name)}</h2>
    <p style="white-space:pre-line;line-height:1.65;margin:0">{e(long_desc)}</p>
  </div>
''' if long_desc else '')

    # 테스트에 참여하는 길. 이 페이지는 앱에서 기록을 공유할 때 찍히는 QR 의
    # 도착지이기도 하다 (2026-09-21) — 스캔한 사람이 여기서 바로 가입하고
    # 옵트인하고 설치까지 갈 수 있어야 한다.
    group = (a.get('google_group_url') or '').strip()
    optin = (a.get('opt_in_url') or '').strip()
    # 비공개 테스트 앱의 스토어 주소는 옵트인 전에는 404 다. 그래도 적어 둔다 —
    # 옵트인을 마친 사람에게는 이 주소가 설치 경로다.
    test_store = f'https://play.google.com/store/apps/details?id={pkg}' if pkg else ''
    steps = []
    if a.get('released_at'):
        # 출시된 앱은 가입도 옵트인도 필요 없다 — 설치 하나뿐이다
        steps.append((test_store, 'Get it on Google Play',
                      'Released — anyone can install it.'))
    elif group:
        steps.append((group, '1. Join the Google Group',
                      'Membership is what lets Google show you the test build.'))
    if optin and not a.get('released_at'):
        steps.append((optin, f'{len(steps) + 1}. Opt in to the test',
                      'Use the same Google account you join with.'))
    if test_store and not a.get('released_at'):
        steps.append((test_store, f'{len(steps) + 1}. Install from Play',
                      'The link only opens after you are opted in.'))
    join_card = ''
    if steps:
        rows_html = '\n'.join(
            f'''      <li>
        <a class="btn{'' if i == 0 else ' ghost'}" href="{e(u)}" rel="nofollow noopener">{e(label)}</a>
        <a class="addr" href="{e(u)}" rel="nofollow noopener">{e(u.replace('https://', ''))}</a>
      </li>''' for i, (u, label, hint) in enumerate(steps))
        join_card = f'''  <div class="card" style="margin-bottom:16px">
    <h2 style="font-size:17px;margin:0 0 10px"><span data-ko="{e(name)} 테스트하기">Test {e(name)}</span></h2>
    <ul class="steps">
{rows_html}
    </ul>
  </div>
'''

    # 보드 미리보기. 여기까지 온 사람은 "테스터를 구하는 사람"일 때가 많다 —
    # 이 앱 하나만 보여 주고 끝내면 되돌아갈 데가 링크 한 줄뿐이다.
    board = ''
    if others:
        cards = '\n'.join(
            f'''      <a class="mini" href="/a/{e(o.get('package_name') or '')}/">
        {f'<img src="{e(o.get("icon_url") or "")}" alt="">' if o.get('icon_url')
         else f'<span class="ph">{e((o.get("name") or "?")[:1].upper())}</span>'}
        <span class="nm">{e(o.get('name') or '')}</span>
        <span class="muted">{o.get('current_testers') or 0}/{o.get('needed_testers') or 12}</span>
      </a>''' for o in others)
        board = f'''  <div class="card" style="margin-bottom:16px">
    <h2 style="font-size:17px;margin:0 0 4px">Apps looking for testers right now</h2>
    <p class="muted" style="font-size:13px;margin:0 0 12px">
      Test one of these and its developer tests yours back.</p>
    <div class="minis">
{cards}
    </div>
    <p style="margin:12px 0 0"><a href="/board.html">See the whole board →</a></p>
  </div>
'''

    # 이 앱 주인이 지금 테스트해 주는 앱 — 공유 이미지에 실리는 목록과 같다
    # (2026-09-22). 이미지를 받고 QR 로 들어왔는데 목록이 다르면 이상하다.
    # 숫자는 페이지를 열 때 서버에서 받는다(public_app_page) — 정적 페이지는
    # 하루 한 번만 다시 만들어져서 보드는 16/12 인데 여기는 10/12 였다.
    testing_card = f'''  <style>
  .testing .tlist {{ list-style: none; margin: 0; padding: 0; }}
  .testing .tlist li {{ padding: 10px 0; border-top: 1px solid var(--ink700, #1D242D); }}
  .testing .tlist .hd {{ display: flex; align-items: center; gap: 10px; }}
  .testing .strip {{ display: grid; grid-template-columns: repeat(14, 1fr); gap: 3px; margin-top: 8px; }}
  .testing .strip .c {{ display: flex; flex-direction: column; align-items: center; gap: 2px; }}
  .testing .strip i {{ font-style: normal; font-size: 9.5px; color: var(--ink300, #8A97A6); font-variant-numeric: tabular-nums; }}
  .testing .strip b {{ width: 100%; height: 16px; border-radius: 4px; background: #1A212B; color: #05261A;
    font-size: 10px; font-weight: 900; display: flex; align-items: center; justify-content: center; }}
  .testing .strip b.on {{ background: var(--mint, #3DDC97); }}
  .testing .strip b.fut {{ background: #141A22; }}
  .testing .strip b.tdy {{ box-shadow: inset 0 0 0 2px var(--mint, #3DDC97); }}
  .todaybig {{ display: block; margin-top: 10px; padding: 10px 14px; border-radius: 12px;
    background: #1A212B; color: var(--text, #EEF2F7); font-size: 16px; font-weight: 800; }}
  .todaybig.all {{ background: rgba(61,220,151,.14); color: var(--mint, #3DDC97); border: 1px solid rgba(61,220,151,.45); }}
  .testing .tlist li.sec {{ border-top: 0; padding: 14px 0 4px; }}
  .testing .tlist li.sec b {{ display: block; font-size: 13.5px; font-weight: 800; }}
  .testing .tlist li.sec i {{ display: block; font-style: normal; font-size: 11.5px; color: var(--ink300, #8A97A6); }}
  .testing .tlist li.sec + li {{ border-top: 0; }}
  .testing .tlist li:first-child {{ border-top: 0; }}
  .testing .tlist img, .testing .tlist .ph {{ width: 32px; height: 32px; border-radius: 9px; flex: none; object-fit: cover; }}
  .testing .tlist .ph {{ display: inline-flex; align-items: center; justify-content: center; background: var(--ink700, #1D242D); font-weight: 700; }}
  .testing .nm {{ flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-weight: 600; }}
  .testing .dd {{ flex: none; font-size: 12.5px; color: var(--ink300, #8A97A6); white-space: nowrap; font-variant-numeric: tabular-nums; }}
  .testing .dd.fin {{ color: var(--mint, #3DDC97); font-weight: 700; }}
  .testing .ok {{ flex: none; width: 22px; height: 22px; border-radius: 50%; background: var(--mint, #3DDC97); color: #05261A; font-size: 13px; font-weight: 900; display: inline-flex; align-items: center; justify-content: center; }}
  .testing .no {{ flex: none; width: 22px; height: 22px; border-radius: 50%; border: 2px solid var(--ink600, #2A333F); }}
</style>
  <div class="card testing" id="apTesting" hidden style="margin-bottom:16px">
    <h2 style="font-size:17px;margin:0 0 10px" id="apTestTitle"></h2>
    <ul class="tlist" id="apTestList"></ul>
  </div>
  <script>
  (function () {{
    var dev = {json.dumps(dev, ensure_ascii=False)};
    function esc(s) {{ return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {{
      return {{'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}}[c]; }}); }}
    fetch('https://eedqzvckdxfcuoyycivu.supabase.co/rest/v1/rpc/public_app_page', {{
      method: 'POST',
      headers: {{ 'apikey': 'sb_publishable_hF3_Mw-TybTPGxXPBx4M3Q_sPKe06UU',
                 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ p_package: {json.dumps(pkg)} }})
    }}).then(function (r) {{ return r.json(); }}).then(function (d) {{
      if (!d || typeof d !== 'object') return;
      // 한국어 전환 스크립트는 body 끝에서 돈다 — 답이 온 뒤에 본다
      var ko = document.documentElement.lang === 'ko';
      var list = d.testing || [];
      if (!list.length) return;
      var act = list.filter(function (t) {{ return t.status !== 'done'; }}).length;
      var cont = list.length - act;
      var today = list.filter(function (t) {{ return t.today; }}).length;
      // 공유 이미지의 '테스트 기록' 칸과 같은 제목
      document.getElementById('apTestTitle').textContent = ko
        ? dev + ' 님의 테스트 기록 ' + list.length + '개'
        : dev + "'s testing record (" + list.length + ')';
      // 공유 이미지 머리말과 같은 문장
      // 공유 이미지 머리말과 같은 문장. 완주 뒤 이어 가는 것을 따로 적어야
      // '진행' 숫자가 위의 ACT 인원과 나란히 읽힌다 (15 와 31 이 왜 다르냐).
      // 폰 폭에서 '오늘 / 31/31' 로 끊겼다 — 의미 단위로 직접 두 줄로 나눈다
      // 받는 사람이 묻는 건 "오늘 다 했어요?" 다 (2026-09-22) — 날짜를 박아
      // 크게 보여 준다. 나중에 열어 봐도 어느 날 기준인지 알 수 있게.
      var now = new Date(), md = (now.getMonth() + 1) + '/' + now.getDate();
      var all = today === list.length;
      document.getElementById('apTestSum').innerHTML =
        (ko ? '테스트 ' + list.length + '건 · 진행 ' + act + (cont ? ' · 완주 후 계속 ' + cont : '')
            : list.length + ' apps · ' + act + ' in progress' + (cont ? ' · ' + cont + ' kept after finishing' : '')) +
        '<span class="todaybig' + (all ? ' all' : '') + '">' +
        (all ? '✓ ' : '') +
        (ko ? md + ' 오늘 ' + (all ? list.length + '개 모두 열었어요' : today + '/' + list.length + '개 열었어요')
            : md + ' today · ' + (all ? 'opened all ' + list.length : today + ' of ' + list.length + ' opened')) +
        '</span>';
      // 공유 이미지의 날짜 띠와 같은 규칙: 기간 14일, 기간을 넘겨 이어 가면 최근 14일
      function ymd(d) {{ return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }}
      var todayKey = ymd(now);
      function strip(t) {{
        var days = t.days || 14, seen = {{}};
        (t.dates || []).forEach(function (x) {{ seen[x] = 1; }});
        var start = t.started ? new Date(t.started + 'T00:00:00') : new Date(now.getTime() - 13 * 864e5);
        var end = new Date(start.getTime() + (days - 1) * 864e5);
        var last = new Date(now.getFullYear(), now.getMonth(), now.getDate());
        if (last > end) start = new Date(last.getTime() - 13 * 864e5);
        var h = '<div class="strip">';
        for (var i = 0; i < 14; i++) {{
          var d = new Date(start.getTime() + i * 864e5), k = ymd(d);
          var cls = seen[k] ? 'on' : (k > todayKey ? 'fut' : '');
          if (k === todayKey) cls += ' tdy';
          h += '<span class="c"><i>' + d.getDate() + '</i><b class="' + cls + '">' + (seen[k] ? '✓' : '') + '</b></span>';
        }}
        return h + '</div>';
      }}
      function item(t) {{
        var days = t.days || 14, n = t.opened || 0;
        var lbl = (n > days ? days : n) + '/' + days + (ko ? '일' : ' days') + (n > days ? ' +' + (n - days) : '');
        var ic = t.icon ? '<img src="' + esc(t.icon) + '" alt="" loading="lazy">'
                        : '<span class="ph">' + esc((t.name || '?').charAt(0).toUpperCase()) + '</span>';
        return '<li><div class="hd">' + ic + '<span class="nm">' + esc(t.name) + '</span>' +
          '<span class="dd' + (t.status === 'done' ? ' fin' : '') + '">' + lbl + '</span>' +
          (t.today ? '<span class="ok" title="today">✓</span>' : '<span class="no"></span>') + '</div>' +
          strip(t) + '</li>';
      }}
      // 앱의 공유 이미지와 같은 기준으로 두 묶음 (2026-09-24). ACT 밖 앱은
      // 상대 기록이 없어서, 섞여 있으면 '상대가 안 해 준 것'처럼 읽힌다.
      var inAct = list.filter(function (t) {{ return t.act; }});
      var outAct = list.filter(function (t) {{ return !t.act; }});
      function section(title, sub, items) {{
        if (!items.length) return '';
        return '<li class="sec"><b>' + esc(title) + '</b><i>' + esc(sub) + '</i></li>' +
          items.map(item).join('');
      }}
      document.getElementById('apTestList').innerHTML = outAct.length
        ? section(ko ? 'ACT 유저 ' + inAct.length : inAct.length + ' with ACT Party users',
                  ko ? '서로 기록이 남아요' : 'both sides are recorded', inAct) +
          section(ko ? 'ACT 밖 ' + outAct.length : outAct.length + ' outside ACT Party',
                  ko ? '상대 기록이 없어서 이 기록만 있어요' : 'only this side is recorded', outAct)
        : list.map(item).join('');
      document.getElementById('apTesting').hidden = false;
    }}).catch(function () {{}});
  }})();
  </script>
'''

    # 가이드로 가는 고정 링크 (2026-11-27). 서치 콘솔에서 가이드가 '크롤링됨 - 색인 안 됨'
    # 으로 빠져 있는데, 가이드로 들어오는 링크가 홈의 /guides/ 하나뿐이었다. 앱 페이지
    # 수백 개가 상황에 맞는 가이드를 가리키면 구글이 가이드를 중요한 페이지로 본다.
    picks = GUIDES_RELEASED if a.get('released_at') else GUIDES_TESTING
    guides_card = '  <div class="card" style="margin-bottom:16px">\n' + \
        '    <h2 style="font-size:17px;margin:0 0 8px"><span data-ko="비공개 테스트 가이드">Closed testing guides</span></h2>\n' + \
        '    <ul style="margin:0;padding-left:18px;line-height:1.9">\n' + \
        ''.join(f'      <li><a href="{u}">{e(t)}</a></li>\n' for u, t in picks) + \
        '    </ul>\n  </div>\n'

    # 검색 결과에 뜨는 한 줄. 설명이 없으면 상태로 대신한다.
    status = (f'{cur} of {need} testers so far. ' if cur < need
              else f'{cur} testers joined, more than the {need} Google asks for. ')
    ko_status = (f'{cur}/{need}명. ' if cur < need else f'{cur}명 참여. ')
    meta_desc = ((f'{name} 비공개 테스트 테스터 모집 중, {ko_status}{name} by {dev} is looking for closed testers on ACT Party. {status}' if looking
                  else f'{name}: ACT Party에 올라온 안드로이드 앱. {name} by {dev}, an Android app tested on ACT Party. ')
                 + (desc or long_desc[:200]))[:300]

    ld = {
        '@context': 'https://schema.org',
        '@type': 'SoftwareApplication',
        'name': name,
        'operatingSystem': 'Android',
        'applicationCategory': 'MobileApplication',
        'author': {'@type': 'Person', 'name': dev},
    }
    if desc:
        ld['description'] = desc
    if icon:
        ld['image'] = icon
    if store:
        ld['url'] = store

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(headline)} | ACT Party</title>
<meta name="description" content="{e(meta_desc)}">
<link rel="canonical" href="{SITE}/a/{e(pkg)}/">
{robots}
<!-- 2026-11-29: 큰 카드(og.png, og_card.py)가 있으면 summary_large_image 로 바꾼다.
     디스코드에서 작은 아이콘 칸으로만 나와서 — 그림 속 주인공은 여전히 그 앱이다. -->
<!-- 공유 미리보기 카드 (2026-09-21). 앱에서 [모집 글 공유]를 누르면 이
     주소 하나만 나간다 — 카톡·디스코드가 이 태그로 카드를 만든다. 우리 홍보가
     아니라 그 앱이 주인공이어야 해서 제목은 앱 이름, 썸네일은 앱 아이콘이다.
     받는 사람 대부분이 한국어 카톡방이라 설명은 한국어를 앞에 둔다. -->
<meta property="og:type" content="website">
<meta property="og:site_name" content="ACT Party">
<meta property="og:url" content="{SITE}/a/{e(pkg)}/">
<meta property="og:title" content="{e(name)}">
<meta property="og:description" content="비공개 테스트 참여 · 그룹 가입 → 옵트인 → 설치 | Join the closed test">
{og_image_tags}
<link rel="stylesheet" href="/assets/app.css?v={CACHE_V}">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body>

<header class="top">
  <div class="wrap">
    <a class="brand" href="/"><span class="dot">ACT</span> ACT Party</a>
    <nav>
      <a href="/board.html">App board</a>
      <a href="/guides/">Guides</a>
      <a href="/console.html">My apps</a>
    </nav>
  </div>
</header>

<div class="wrap narrow" style="padding-top:28px">
  <div class="card app-card" style="margin-bottom:16px">
    {f'<img class="app-icon" src="{e(icon)}" alt="">' if icon
      else f'<div class="app-icon ph">{e(name[:1].upper())}</div>'}
    <div style="min-width:0;flex:1">
      <h1 class="app-name" style="font-size:22px">{e(name)}</h1>
      <p class="muted">{e(dev)}</p>
      {f'<p class="desc">{e(desc)}</p>' if desc else ''}
      <!-- 공유 이미지의 앱 카드와 같은 한 줄 (2026-09-22). 예전엔 여기 이 앱의
           테스터 수(15/12)가 있어서, 이미지를 보고 들어온 사람이 아래 31과
           맞춰 보다 헷갈렸다 — 이미지에 없는 숫자는 싣지 않는다. -->
      <p class="count" id="apTestSum" style="color:var(--mint,#3DDC97);font-weight:700"></p>
    </div>
  </div>

{about_card}{join_card}{testing_card}  <!-- 예전에는 패키지·카르마·완료 수 카드와 ACT 소개 두 문단, 버튼 세 개가
       더 있었다. QR 로 들어온 사람에게 필요한 건 참여 링크뿐이라 너무 많이
       늘어놓는다는 말이 나왔다 (2026-09-22) — 우리 소개는 한 줄로 줄인다. -->
  <!-- ACT 배너 — 한 줄 띠가 너무 작다는 말에 예전 배너(actparty-banner-en,
       2026-09-17) 모양으로 되돌린다 (2026-09-22). 이미지 대신 HTML 이라 한국어
       기기에서는 한국어로 나오고 글자가 선명하다. -->
  <style>
    .act-banner {{ display: flex; align-items: center; gap: 16px; margin-bottom: 16px;
      padding: 22px 20px; background: linear-gradient(135deg, #0F1A16 0%, #0C1014 70%);
      border: 1px solid rgba(61,220,151,.35); border-radius: 18px; color: inherit; }}
    .act-banner:hover {{ text-decoration: none; border-color: var(--mint, #3DDC97); }}
    .act-banner .tx {{ flex: 1; min-width: 0; }}
    .act-banner .k {{ color: var(--mint, #3DDC97); font-weight: 800; font-size: 14px; }}
    .act-banner b {{ display: block; margin-top: 6px; font-size: 19px; line-height: 1.3; font-weight: 800; letter-spacing: -0.02em; }}
    .act-banner small {{ display: block; margin-top: 6px; color: var(--ink300, #8A97A6); font-size: 13px; }}
    .act-banner .cta {{ display: inline-block; margin-top: 12px; padding: 9px 16px; border-radius: 999px;
      background: var(--mint, #3DDC97); color: #05261A; font-weight: 800; font-size: 14px; }}
    .act-banner .logo {{ flex: none; width: 76px; height: 76px; border-radius: 18px; background: #0E6B4E;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      color: #fff; font-weight: 900; font-size: 22px; line-height: 1; letter-spacing: -0.02em; }}
    .act-banner .logo i {{ font-style: normal; font-size: 10px; color: #7FE8D0; margin-top: 4px; letter-spacing: .08em; }}
  </style>
  <a class="card act-banner" href="{ACT_STORE}" rel="noopener">
    <div class="tx">
      <div class="k">ACT Party</div>
      <b><span data-ko="비공개 테스트 12명,">12 testers for your closed test,</span><br><span data-ko="서로 테스트해서 채워요">found by testing each other</span></b>
      <small><span data-ko="안드로이드 개발자를 위한 무료 앱">Free app for Android developers</span></small>
      <span class="cta"><span data-ko="Google Play에서 받기">Get it on Google Play</span></span>
    </div>
    <div class="logo">ACT<i>PARTY</i></div>
  </a>

{board}{guides_card}</div>

<footer class="bot"><div class="wrap"><p>
  <a href="/">ACT Party</a> · <a href="/guides/">Guides</a> · <a href="/a/">All apps</a> ·
  <a href="/privacy.html">Privacy</a> · <a href="/terms.html">Terms</a></p></div></footer>
</body>
</html>
"""


def posts():
    """게시판 글.

    게시판 화면이 부르는 것과 같은 RPC 다 (assets/api.js posts()). 표를 직접
    읽으면 글쓴이 이름이 안 따라오고, 무엇보다 두 곳이 서로 다른 글 목록을
    보게 될 수 있다.
    """
    # 목록 RPC 는 본문을 300자에서 자른다 — 미리보기 두 줄에 쓰는 값이라 그렇다.
    # 그대로 구우면 페이지마다 첫 문단만 남아서, 검색에 걸리게 하려던 본문이
    # 통째로 빠진다. 예전엔 글마다 community_post 를 한 번씩(200번) 불렀다 —
    # 빌드가 하루 150번 돌아 하루 2.2만 호출이었다(2026-12-22). 이제 한 번에 받는다(v2_253).
    try:
        full = _rpc('community_posts_full', {})
        if isinstance(full, list):
            return [r for r in full if r]
    except Exception:
        pass
    rows = _rpc('community_list', {})
    return [_rpc('community_post', {'p_id': r['id']}) or r for r in rows]


def _rpc(name, body):
    req = urllib.request.Request(
        f'{SUPABASE_URL}/rest/v1/rpc/{name}',
        data=json.dumps(body).encode(),
        headers={
            'apikey': SUPABASE_KEY,
            'Authorization': f'Bearer {SUPABASE_KEY}',
            'Content-Type': 'application/json',
        })
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode())


# 게시판 글 중 둘은 웹 가이드와 같은 내용을 다룬다 — ⑤ 신청서, ⑥ 구글 그룹.
# 글을 구워 놓으면 그 둘이 같은 검색어를 놓고 우리 페이지끼리 경쟁한다.
# 가이드 쪽이 더 길고 언어판도 다섯이라, 그쪽을 정본으로 지목한다.
#
# 글은 그대로 둔다 — 게시판을 넘기다 읽는 사람에게는 이 길이가 맞다.
SAME_AS = {
    'b7aa6295': ('production-form', 'ko'),   # ⑤ 마지막 관문
    '57e82241': ('production-form', 'en'),   # ⑤ The last gate
    'e72b05ad': ('google-group', 'ko'),      # ⑥ 구글 그룹
    '6532aa58': ('google-group', 'en'),      # ⑥ Google Group
    '25b49497': ('blocked-screens', 'ko'),        # ⑦ 막히는 화면
    '1066dd26': ('blocked-screens', 'en'),        # ⑦ five screens
    '6907dbd1': ('why-testers-drop', 'ko'),       # ⑧ 왜 사라지나
    'c72632ae': ('why-testers-drop', 'en'),       # ⑧ why disappear
    'f62b52a2': ('country-availability', 'ko'),   # ⑨ 배포 국가
    '48ae70f7': ('country-availability', 'en'),   # ⑨ all countries
    '96c19d4b': ('what-google-checks', 'ko'),     # ⑩ 구글이 보는 것
    'a9e52539': ('what-google-checks', 'en'),     # ⑩ what Google checks
    '4abb2978': ('daily-opens-data', 'ko'),       # ⑪ 14일 내내
    'cf0dcf78': ('daily-opens-data', 'en'),       # ⑪ nobody opens
}


def same_as(row):
    """이 글의 정본이 따로 있으면 그 주소, 없으면 None."""
    hit = SAME_AS.get(row['id'][:8])
    if not hit:
        return None
    slug, lang = hit
    prefix = '' if lang == 'en' else '/' + lang
    return f'{prefix}/guides/{slug}.html'


# 주소는 /p/<id 앞 8자>.html 이다.
#
# 제목을 slug 로 쓰면 한국어·일본어 글은 URL 이 통째로 퍼센트 인코딩되고,
# 제목을 고치면 주소가 바뀌어 이미 나간 링크가 죽는다. 검색에서 slug 가 주는
# 이득은 제목·본문에 비하면 작아서, 안 변하는 쪽을 골랐다.
def post_path(row):
    return '/p/' + row['id'][:8] + '.html'


def linkify(escaped):
    """본문에 그냥 적힌 주소를 누를 수 있게 만든다.

    escape 를 거친 문자열만 넣는다 — 주소가 아닌 부분이 태그로 살아나면 안 된다.
    끝의 문장부호는 주소에서 뺀다 ("...html." 의 마침표까지 넣으면 404 다).
    게시판 화면(community.html linkify)과 같은 규칙이다.
    """
    def one(m):
        u = m.group(0)
        tail = ''
        while u and u[-1] in '.,;:)]':
            tail = u[-1] + tail
            u = u[:-1]
        return f'<a href="{u}" rel="noopener">{u}</a>{tail}'
    return re.sub(r'https?://[^\s<]+', one, escaped)


def post_body(content, images):
    """본문의 [imgN] 자리에 그 번호의 사진을 끼운다.

    앱(community_screen.dart _bodyWithImages)·웹(community.html
    bodyWithImages)과 같은 규칙이어야 한 글이 세 곳에서 다르게 보이지 않는다.
    """
    e = html.escape
    imgs = images or []
    text = content or ''
    used = set()
    out = []
    cursor = 0
    for m in re.finditer(r'\[img(\d+)\]', text):
        i = int(m.group(1)) - 1
        before = text[cursor:m.start()].strip()
        if before:
            out.append(f'<p class="desc pre">{linkify(e(before))}</p>')
        if 0 <= i < len(imgs):
            out.append(f'<img class="shot" src="{e(imgs[i])}" alt="">')
            used.add(i)
        cursor = m.end()
    rest = text[cursor:].strip()
    if rest:
        out.append(f'<p class="desc pre">{linkify(e(rest))}</p>')
    for i, u in enumerate(imgs):
        if i not in used:
            out.append(f'<img class="shot" src="{e(u)}" alt="">')
    return '\n  '.join(out)


# 게시판 글도 앱 페이지와 같은 기준 (2026-11-30). 사이트맵 159개 중 절반이 본문 몇 줄이라
# 사이트 전체가 얇아 보인다 — 색인 21 / 크롤링됨-색인 안 됨 140. 짧은 글은 noindex,follow 로 두고
# 사이트맵에서 뺀다. 주소·링크는 그대로라 게시판에서는 똑같이 열린다.
POST_RICH_MIN = 300


def post_rich(row):
    plain = re.sub(r'\[img\d+\]', ' ', row.get('content') or '')
    return len(re.sub(r'\s+', ' ', plain).strip()) >= POST_RICH_MIN


def post_page(row):
    e = html.escape
    title = row.get('title') or ''
    content = row.get('content') or ''
    lang = (row.get('lang') or 'en').split('-')[0]
    imgs = row.get('images') or []
    author = row.get('author_name') or 'A developer'
    day = (row.get('created_at') or '')[:10]

    plain = re.sub(r'\[img\d+\]', ' ', content)
    plain = re.sub(r'\s+', ' ', plain).strip()
    desc = plain[:280]

    canon = same_as(row) or post_path(row)
    ld = {
        '@context': 'https://schema.org',
        '@type': 'DiscussionForumPosting',
        'headline': title,
        'datePublished': row.get('created_at'),
        'author': {'@type': 'Person', 'name': author},
        'url': SITE + post_path(row),
    }
    if desc:
        ld['articleBody'] = desc
    if imgs:
        ld['image'] = imgs[0]

    og_img = f'<meta property="og:image" content="{e(imgs[0])}">' if imgs else ''
    return f"""<!DOCTYPE html>
<html lang="{e(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} | ACT Party</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{SITE}{canon}">
{'' if post_rich(row) else '<meta name="robots" content="noindex,follow">'}
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
{og_img}
<link rel="stylesheet" href="/assets/app.css?v={CACHE_V}">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body>

<header class="top">
  <div class="wrap">
    <a class="brand" href="/"><span class="dot">ACT</span> ACT Party</a>
    <nav>
      <a href="/community.html">Board</a>
      <a href="/guides/">Guides</a>
      <a href="/board.html">App board</a>
    </nav>
  </div>
</header>

<article class="wrap narrow" style="padding-top:28px">
  <div class="card">
    <h1 class="app-name" style="font-size:22px;margin:0 0 6px">{e(title)}</h1>
    <p class="muted">{e(author)}{f' &middot; {e(day)}' if day else ''}</p>
  {post_body(content, imgs)}
  </div>

  <p style="margin:22px 0 0">
    <a href="/community.html#post={e(row['id'])}">Read replies on the board &rarr;</a>
  </p>
  <p style="margin:8px 0 0"><a href="/community.html">&larr; All posts</a></p>
</article>

<footer class="bot"><div class="wrap"><p>
  <a href="/">ACT Party</a> &middot; <a href="/guides/">Guides</a> &middot;
  <a href="/privacy.html">Privacy</a> · <a href="/terms.html">Terms</a></p></div></footer>
</body>
</html>
"""


def prune_apps(live):
    """목록에서 빠진 앱의 페이지를 지운다.

    여기서 굽기만 하고 안 지웠더니 141개 폴더 중 29개가 이미 없는 앱이었다.
    사이트맵에는 안 올라가지만 예전에 색인된 주소라 사람이 눌러 들어올 수 있고,
    그 페이지는 "N명 모집 중"이라고 거짓말을 한다 (2026-09-15).

    한 번에 다 날리는 사고를 막는다: 목록을 못 받아 왔거나 절반 넘게 사라진
    것처럼 보이면 손대지 않고 넘어간다. 앱이 다시 목록에 들어오면 다음
    실행에서 페이지도 다시 생긴다.
    """
    root = os.path.join(BASE, 'a')
    if not os.path.isdir(root):
        return
    have = {d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))}
    gone = have - live
    # 기준은 둘 중 큰 쪽 — 오래 안 돌리면 옛 폴더 대부분이 내려간 앱이라 현재 목록이
    # 멀쩡한데도 매번 건너뛰었다 (2026-11-12, 173개 중 142개)
    if len(live) < 20 or len(gone) > max(len(have), len(live)) * 0.4:
        print(f'  ! 앱 목록이 이상하다 (현재 {len(live)}, 지울 것 {len(gone)}) '
              f'— 지우지 않고 넘어간다')
        return
    for d in sorted(gone):
        shutil.rmtree(os.path.join(root, d))
    if gone:
        print(f'  내려간 앱 페이지 {len(gone)}개 삭제')


def main():
    apps = public_apps()
    listed = [a for a in apps if a.get('package_name')]
    urls = [f'{SITE}{p}' for p, _ in STATIC_PAGES]
    # 언어별 가이드 (i18n_build.py 가 만든다). 없으면 영어만 올라간다.
    i18n = os.path.join(BASE, 'i18n_pages.json')
    if os.path.exists(i18n):
        urls += [f'{SITE}{p}' for p in json.load(open(i18n, encoding='utf-8'))]
    # 검색어 랜딩 페이지 (landing_build.py 가 만든다)
    landing = os.path.join(BASE, 'landing_pages.json')
    if os.path.exists(landing):
        urls += [f'{SITE}{p}' for p in json.load(open(landing, encoding='utf-8'))]

    # 게시판 글. 앱 상세와 달리 글마다 내용이 다 달라서 읽히는 페이지 쪽
    # 사이트맵에 넣는다.
    rows = posts()
    os.makedirs(os.path.join(BASE, 'p'), exist_ok=True)
    for row in rows:
        with open(os.path.join(BASE, 'p', row['id'][:8] + '.html'), 'w',
                  encoding='utf-8', newline='') as f:
            f.write(post_page(row))
    # 정본이 가이드 쪽인 글은 사이트맵에 안 올린다 — 올려 두고 canonical 로
    # 다른 데를 가리키면 구글에 앞뒤가 안 맞는 말을 하는 셈이다.
    urls += [f'{SITE}{post_path(r)}' for r in rows if not same_as(r) and post_rich(r)]

    app_urls = []
    prune_apps({a['package_name'] for a in listed})
    # 보드 미리보기 후보 — 아직 모집 중이고 인원이 덜 찬 앱을 앞에 둔다
    recruiting = [a for a in listed
                  if a.get('recruiting') and not a.get('released_at')]
    recruiting.sort(key=lambda x: (x.get('current_testers') or 0))
    for a in listed:
        pkg = a['package_name']
        d = os.path.join(BASE, 'a', pkg)
        os.makedirs(d, exist_ok=True)
        others = [o for o in recruiting if o.get('package_name') != pkg][:4]
        mode = ('released' if a.get('released_at')
                else 'join' if a.get('recruiting') else 'tested')
        if og_card.make_card(a.get('icon_url') or '', a.get('name') or '', d, mode):
            # 카드 내용이 바뀌면 주소도 바뀌게 — 디스코드는 그림을 오래 캐시한다
            kp = os.path.join(d, 'og.key')
            a['_og_card'] = open(kp).read()[:8] if os.path.exists(kp) else '1'
        with open(os.path.join(d, 'index.html'), 'w', encoding='utf-8',
                  newline='') as f:
            f.write(page(a, others))
        if is_rich(a):
            app_urls.append(f'{SITE}/a/{pkg}/')
    with open(os.path.join(BASE, 'a', 'index.html'), 'w', encoding='utf-8', newline='') as f:
        f.write(apps_index(listed))
    urls += [f'{SITE}{p}' for p in kw_pages.write_all(BASE)]
    # 옛 영어 보드 주소 — 새 주소로 보낸다 (색인 요청을 이미 했다)
    with open(os.path.join(BASE, 'test-for-test.html'), 'w', encoding='utf-8', newline='') as f:
        f.write('<!DOCTYPE html><html><head><meta charset="utf-8">'
                f'<link rel="canonical" href="{SITE}/android-closed-testing.html">'
                '<meta http-equiv="refresh" content="0; url=/android-closed-testing.html">'
                '<meta name="robots" content="noindex"></head><body></body></html>\n')
    for lang in ('ko', 'en'):
        with open(os.path.join(BASE, *BOARD_TEXT[lang]['path'].strip('/').split('/')), 'w',
                  encoding='utf-8', newline='') as f:
            f.write(board_page(lang, listed))

    # 사이트맵을 둘로 나눈다.
    #
    # 하나에 다 넣었더니 앱 상세 107개가 전체의 63% 를 차지했다. 서로 비슷하고
    # 얇은 페이지 뭉치라 구글이 뒤로 미루는데, 그 줄에 한국어 가이드·랜딩이
    # 같이 밀려 크롤링조차 안 됐다 (색인 10 / 미색인 80, 2026-09-13).
    #
    # 읽히길 바라는 페이지와 목록용 페이지를 갈라 두면 중요한 쪽이 먼저 처리된다.
    def write_sitemap(name, items):
        body = '\n'.join(f'  <url><loc>{u}</loc></url>' for u in items)
        with open(os.path.join(BASE, name), 'w', encoding='utf-8',
                  newline='') as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                    f'{body}\n</urlset>\n')

    write_sitemap('sitemap-pages.xml', urls)
    write_sitemap('sitemap-apps.xml', app_urls)

    # 색인 파일 — 구글에는 이 하나만 제출하면 아래 둘을 같이 읽는다
    with open(os.path.join(BASE, 'sitemap.xml'), 'w', encoding='utf-8',
              newline='') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                f'  <sitemap><loc>{SITE}/sitemap-pages.xml</loc></sitemap>\n'
                f'  <sitemap><loc>{SITE}/sitemap-apps.xml</loc></sitemap>\n'
                '</sitemapindex>\n')
    urls = urls + app_urls

    with open(os.path.join(BASE, 'robots.txt'), 'w', encoding='utf-8',
              newline='') as f:
        f.write('User-agent: *\nAllow: /\n'
                'Disallow: /console.html\n'
                # app.html?p=패키지 는 /a/패키지/ 의 JS 판이고 noindex 다. robots 로 막으면
                # 구글이 noindex 를 못 읽어 이미 색인된 주소가 안 빠진다(11/27 site: 검색에
                # 'Trip_Super_J … actparty.app › app' 남음) → 막지 않는다
                f'Sitemap: {SITE}/sitemap.xml\n')

    print(f'앱 페이지 {len(listed)}개, 글 페이지 {len(rows)}개, 사이트맵 {len(urls)}개 URL')


if __name__ == '__main__':
    sys.exit(main())
