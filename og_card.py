"""앱 공유 카드 그림 (1200x630) — 디스코드·카톡·레딧이 링크를 큰 카드로 펼친다.

2026-11-29: 앱의 [공유] 버튼은 actparty.app/a/<앱>/ 하나를 보낸다. 예전 미리보기는
twitter:card=summary + 앱 아이콘이라 디스코드에서 작은 아이콘 칸으로만 나왔다.
주인공은 그대로 그 앱(아이콘·이름)이고, ACT Party 는 아래 띠 한 줄로만 들어간다.

    python og_card.py <아이콘 URL> "<앱 이름>" out.png     # 한 장 시험
    build.py 가 make_card() 를 앱마다 부른다. 아이콘·이름이 그대로면 다시 안 그린다.
"""
import hashlib
import io
import os
import sys
import urllib.request

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # 그림 없이도 빌드는 돈다 — 그때는 예전처럼 아이콘 카드
    Image = None

W, H = 1200, 630
BG1, BG2 = (15, 26, 22), (12, 16, 20)      # 사이트 배너와 같은 어두운 초록 → 남색
MINT = (61, 220, 151)
INK = (244, 247, 250)
GRAY = (138, 151, 166)
CARD_V = '1'   # 디자인을 바꾸면 올린다 → 모든 카드를 다시 그림

# 맥·윈도우·리눅스 순서로 찾는다. 앞쪽이 한글·라틴, 뒤쪽은 그 밖의 글자 대비.
FONTS_BOLD = [
    ('/System/Library/Fonts/AppleSDGothicNeo.ttc', 6),
    ('C:/Windows/Fonts/malgunbd.ttf', 0),
    ('/usr/share/opentype/noto/NotoSansCJK-Bold.ttc', 1),    # GitHub Actions: fonts-noto-cjk
    ('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc', 1),
]
FONTS_REG = [
    ('/System/Library/Fonts/AppleSDGothicNeo.ttc', 2),
    ('C:/Windows/Fonts/malgun.ttf', 0),
    ('/usr/share/opentype/noto/NotoSansCJK-Regular.ttc', 1),
    ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 1),
]
FONTS_FALLBACK = [
    ('/Library/Fonts/Arial Unicode.ttf', 0),
    ('/System/Library/Fonts/Hiragino Sans GB.ttc', 0),
    ('C:/Windows/Fonts/arialuni.ttf', 0),
    ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 0),
]


def _font(cands, size):
    for p, i in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size, index=i)
            except OSError:
                pass
    return None


def _has(font, ch):
    """글리프가 없으면 '없는 글자' 상자와 똑같이 그려진다 — 그걸로 판별."""
    try:
        return font.getmask(ch).getbbox() != font.getmask('\U0010FFFD').getbbox() or ch.isspace()
    except Exception:
        return False


def _clean(name, main, fb):
    """주 글꼴·대비 글꼴 둘 다 없는 글자(이모지 등)는 빼고, 쓸 글꼴을 고른다."""
    if all(_has(main, c) for c in name):
        return name, main
    if fb and all(_has(fb, c) for c in name):
        return name, fb
    kept = ''.join(c for c in name if _has(main, c))
    return ' '.join(kept.split()), main


def _fit(draw, text, cands, start, minimum, width):
    """한 줄에 들어갈 때까지 글자를 줄인다. 그래도 넘치면 말줄임."""
    size = start
    while size >= minimum:
        f = _font(cands, size)
        if draw.textlength(text, font=f) <= width:
            return text, f
        size -= 4
    f = _font(cands, minimum)
    while text and draw.textlength(text + '…', font=f) > width:
        text = text[:-1]
    return text.rstrip() + '…', f


def _icon(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'actparty-build'})
    with urllib.request.urlopen(req, timeout=20) as r:
        im = Image.open(io.BytesIO(r.read())).convert('RGBA')
    return im


def _rounded(im, size, radius):
    im = im.resize((size, size), Image.LANCZOS)
    mask = Image.new('L', (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius * 4, fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    out = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


# 상태마다 한 줄. 출시된 앱에 "참여해 주세요"를 붙이면 거짓말이 된다.
LINES = {
    'join': ('Join the closed test', '비공개 테스트에 참여해 주세요'),
    'released': ('Now on Google Play', 'Google Play에 출시된 앱'),
    'tested': ('Tested on ACT Party', 'ACT Party에서 테스트한 앱'),
}


def render(icon_url, name, mode='join'):
    img = Image.new('RGB', (W, H), BG2)
    # 위(초록 기운) → 아래(남색) 은은한 그라데이션
    grad = Image.linear_gradient('L').resize((W, H))   # 위 → 아래
    img = Image.composite(Image.new('RGB', (W, H), BG2), Image.new('RGB', (W, H), BG1), grad)
    d = ImageDraw.Draw(img)

    # 앱 아이콘 (주인공)
    S, X, Y = 300, 90, 120
    try:
        ic = _rounded(_icon(icon_url), S, 66) if icon_url else None
    except Exception:
        ic = None
    if ic:
        img.paste(ic, (X, Y), ic)
    else:
        d.rounded_rectangle((X, Y, X + S, Y + S), 66, fill=(14, 107, 78))
        f = _font(FONTS_BOLD, 150)
        ch = (name or '?')[:1].upper()
        d.text((X + S / 2, Y + S / 2), ch, font=f, fill=INK, anchor='mm')

    # 오른쪽 글자
    TX, TW = X + S + 70, W - (X + S + 70) - 80
    main = _font(FONTS_BOLD, 76)
    fb = _font(FONTS_FALLBACK, 76)
    nm, which = _clean(name or 'Android app', main, fb)
    cands = FONTS_BOLD if which is main else FONTS_FALLBACK
    nm, f_name = _fit(d, nm, cands, 76, 44, TW)
    d.text((TX, Y + 70), nm, font=f_name, fill=INK, anchor='ls')

    f1 = _font(FONTS_BOLD, 46)
    l1, l2 = LINES.get(mode, LINES['join'])
    d.text((TX, Y + 170), l1, font=f1, fill=MINT, anchor='ls')
    f2 = _font(FONTS_REG, 34)
    d.text((TX, Y + 230), l2, font=f2, fill=GRAY, anchor='ls')

    # 아래 띠: ACT Party 한 줄
    by = H - 110
    d.line((0, by, W, by), fill=(30, 42, 40), width=2)
    lx, ly, ls = 90, by + 25, 60
    d.rounded_rectangle((lx, ly, lx + ls, ly + ls), 16, fill=(14, 107, 78))
    d.text((lx + ls / 2, ly + ls / 2 + 2), 'ACT', font=_font(FONTS_BOLD, 22), fill=INK, anchor='mm')
    d.text((lx + ls + 22, ly + ls / 2 + 2), 'ACT Party', font=_font(FONTS_BOLD, 32), fill=INK, anchor='lm')
    tag = 'Free tester swap for Android devs · actparty.app'
    d.text((W - 80, ly + ls / 2 + 2), tag, font=_font(FONTS_REG, 26), fill=GRAY, anchor='rm')
    return img


def make_card(icon_url, name, out_dir, mode='join'):
    """out_dir/og.png 를 만든다. 성공하면 True. 같은 입력이면 다시 그리지 않는다."""
    key = hashlib.sha1(f'{CARD_V}|{icon_url}|{name}|{mode}'.encode()).hexdigest()
    kp, op = os.path.join(out_dir, 'og.key'), os.path.join(out_dir, 'og.png')
    if os.path.exists(op) and os.path.exists(kp) and open(kp).read().strip() == key:
        return True
    # 그릴 수 없는 환경이면 옛 카드(다른 상태·이름)를 내보내지 않고 아이콘 카드로 돌아간다
    if Image is None or _font(FONTS_BOLD, 20) is None:
        return False
    try:
        img = render(icon_url, name, mode)
    except Exception as ex:
        print('  og card 실패', out_dir, ex)
        return False
    # 색 수가 적은 그림이라 팔레트로 줄이면 크기가 크게 준다
    img.convert('P', palette=Image.ADAPTIVE, colors=256).save(op, optimize=True)
    with open(kp, 'w') as f:
        f.write(key)
    return True


if __name__ == '__main__':
    url, name, out = sys.argv[1], sys.argv[2], sys.argv[3]
    render(url, name, sys.argv[4] if len(sys.argv) > 4 else 'join').save(out)
    print(out, os.path.getsize(out))
