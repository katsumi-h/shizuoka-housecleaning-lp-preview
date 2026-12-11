#!/usr/bin/env python3
"""静岡のハウスクリーニングLP（おうちピカっと 静岡）に「場所ごとのブロック」を入れた見本を作る。

GitHub Pages 用の index.html を、このリポジトリの一番上に書き出す。Python 3 の標準の部品だけで動く。

使い方:
  python3 -I scripts/build.py
      → source/live_stripped.html（本番の写しから計測を外したもの）・Vault の lp-body.php・
        Vault の原稿から index.html を作り直す。
  python3 -I scripts/build.py --live <本番を curl で取った html>
      → source/live_stripped.html も作り直す（本番の写しから計測を外し直す）。

正本はどれも Vault 側（下の「材料」）。ここにあるのは写しと、写しから作ったもの。
本番のサイト・WordPress・プラグインのファイルには書き込まない（読むだけ）。

見本は「新しい節」のほかにも本番との違いを持つ（1画面目の金額・実績の節を消す・「料金はこちら」のボタンなど）。
lp-body.php は本番の正本なので書き換えず、違いはすべて下の OUTSIDE_EDITS（節の外の直し）の一覧に持つ。
1画面目だけ 9,900円にしている。料金表に 9,900円のメニューはない（本人に確認中）。

止める条件を1つでも満たさないときは、何も書かずに止める。
source/live_stripped.html・images/ のお風呂とトイレ・index.html は、検査が全部通ってから置き換えるので、
止まったときはどれも前のまま残る。
"""
import argparse
import hashlib
import html
from collections import Counter
from html.parser import HTMLParser
import os
import re
import shutil
import struct
import sys

# ============================================================
# 材料（Vault 側が正本。読むだけ）
# ============================================================
VAULT_HC = os.path.join(os.path.expanduser('~'), 'AIエージェント作業用/メインフォルダ/03_プロジェクト/05_ハウスクリーニング')
LP_BODY_PATH = VAULT_HC + '/静岡/ouchi-pikatto-shizuoka-lp/templates/lp-body.php'   # プラグインの本文
GENKOU_PATH = VAULT_HC + '/2026-12-10_静岡LP_場所別ブロック_原稿.md'                 # 場所ごとのブロックの原稿
IMG_VAULT = os.path.join(os.path.expanduser('~'), 'AIエージェント作業用/20_画像素材/01_ハウスクリーニング/'
                         '2026-12-10_浴室・トイレ_在来タイル/04_LP用_加工済み')
# そのまま写す比較画像（中身は変えない）。エアコンは scripts/make_ba_aircon.py が作る
COPY_IMAGES = {
    'bath_ba.jpg': IMG_VAULT + '/組1_浴槽_上から_比較.jpg',
    'toilet_ba.jpg': IMG_VAULT + '/組3_トイレ_正面から_比較.jpg',
}

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE_STRIPPED_PATH = os.path.join(REPO, 'source', 'live_stripped.html')
OUT_PATH = os.path.join(REPO, 'index.html')
IMAGES_DIR = os.path.join(REPO, 'images')

# ============================================================
# 決まった値
# ============================================================
SITE = 'https://shizuoka-ouchi-pikatto.com/'
FORM_URL = 'https://shizuoka-ouchi-pikatto.com/contact'   # 今のLPの申し込みの帯と同じ行き先
TEL_URL = 'tel:090-2162-6510'
# ボタンの HTML は今のLPの申し込みの帯と同じ（文字も <wbr> の位置も同じ）
BTN_FORM = f'<a class="szlp-btn szlp-btn--form" href="{FORM_URL}">お問い合わせ<wbr>フォーム</a>'
BTN_TEL = f'<a class="szlp-btn szlp-btn--tel" href="{TEL_URL}">お電話は<wbr>こちらを<wbr>タップ</a>'

# 差し込む場所の目印（「こんなお悩みはありませんか？」の節の </section> のすぐ後）
MARKER = '<!-- 3. そのお悩みにこうお答えします -->'
SECTION_COMMENT = '<!-- 2-2. 気になる場所はどこですか（場所ごとのブロック。原稿は Vault の 2026-12-10_静岡LP_場所別ブロック_原稿.md） -->'
CSS_COMMENT = '/* ===== 2-2. 気になる場所はどこですか（場所ごとのブロック。見本で足した分。ここから下はすべて .szlp .szlp-basho で始まる） ===== */'

# 計測を外す（--live のとき）
GTM_PREFETCH = "<link rel='dns-prefetch' href='//www.googletagmanager.com' />"
TRACKING_WORDS = ['googletagmanager', 'GTM-', 'AW-', 'gtag(', 'googlesitekit', '<script']

# ページ全体の差し替え
ROBOTS_OLD = "<meta name='robots' content='max-image-preview:large' />"
ROBOTS_NEW = '<meta name="robots" content="noindex, nofollow">'
TITLE_OLD = '<title>'
TITLE_NEW = '<title>【見本】'
# 確認用だと分かる帯（前回の確認用ページと同じ見た目）
BANNER = ('\n<div style="background:#333;color:#fff;font-size:12px;text-align:center;padding:4px 8px;">'
          '確認用のページです（本番：https://shizuoka-ouchi-pikatto.com/ ）</div>')

# ============================================================
# 節の外の直し（本番との違い）
#   lp-body.php は本番の正本なので書き換えない。見本だけの違いは、すべてこの一覧に持つ。
#   新しい節と CSS を差し込んだあとの本文に、上から順に掛ける。止める条件では逆に戻して本番の写しと比べる。
#   ('rep',  何の直しか, 旧, 新, 見込みの件数)
#        … 旧をちょうど見込みの件数だけ新に置き換える。件数が違えば止める（見本_10オフ/見本を作る.py の rep() と同じ考え）
#   ('drop', 何の直しか, 消す節の頭のコメント, 次の節の頭のコメント)
#        … 頭のコメントから、次の節のコメントの直前までを消す（節1つ分。2つ以上かかるときは止める）
#   直しを足すときはここに1行足し、README の「本番との違い」にも書く。
#   例：('drop', 'メニューの節を消す', '<!-- 8. メニュー -->', '<!-- 9. 先にお伝えしていること -->')
# ============================================================
RYOKIN_ID = 'szlp-ryokin'   # 料金の節の飛び先
# 1画面目のすぐ下の申し込みの帯（4つの帯は同じ HTML なので、頭のコメントまで含めてちょうど1件に当てる）
CTA_1_2 = ('<!-- 1-2. 申し込み（1画面目のすぐ下） -->\n'
           '  <section class="szlp-cta">\n'
           '    <div class="szlp-container">\n'
           '      <h2 class="szlp-cta__title"><span class="szlp-cta__limit">今月末まで初回限定</span><strong>全メニュー<span class="szlp-nowrap">10％オフ</span></strong></h2>\n'
           '      <div class="szlp-actions">\n'
           '        <a class="szlp-btn szlp-btn--form" href="https://shizuoka-ouchi-pikatto.com/contact">お問い合わせ<wbr>フォーム</a>\n'
           '        <a class="szlp-btn szlp-btn--tel" href="tel:090-2162-6510">お電話は<wbr>こちらを<wbr>タップ</a>\n'
           '      </div>\n')
RYOKIN_BTN = f'      <p class="szlp-basho-ryokin"><a class="szlp-basho-ryokin-btn" href="#{RYOKIN_ID}">料金はこちら</a></p>\n'
OUTSIDE_EDITS = [
    # 1画面目の金額（本人の指示）。料金表とブロックの金額は 13,000円のまま。
    # 1画面目だけ 9,900円で、料金表に 9,900円のメニューはない（本人に確認中）
    ('rep', '1画面目の金額を 9,900円に',
     '<span class="szlp-hero__yen szlp-nowrap">13,000円（税込）〜</span>',
     '<span class="szlp-hero__yen szlp-nowrap">9,900円（税込）〜</span>', 1),
    # 本人「実績は削除して」
    ('drop', '「当店の実績」の節を消す', '<!-- 当店の実績 -->', '<!-- 7. 申し込み -->'),
    # 「料金はこちら」の飛び先
    ('rep', '料金の節に飛び先の id を付ける',
     '<!-- 11. 料金 -->\n  <section class="szlp-section">',
     f'<!-- 11. 料金 -->\n  <section class="szlp-section" id="{RYOKIN_ID}">', 1),
    # 1画面目のすぐ下の申し込みの帯だけに、控えめな「料金はこちら」のボタン（ほかの3つの帯には足さない）
    ('rep', '1画面目のすぐ下の申し込みの帯に「料金はこちら」のボタンを足す', CTA_1_2, CTA_1_2 + RYOKIN_BTN, 1),
    # 本人の選択（2026-12-11）：流れは「こんなお悩み → 気になる場所 → お任せいただくと」にする（講座の型の 共感→解決方法の提示→ベネフィット）。
    # 「そのお悩みにこうお答えします」は解決方法の提示が2回目になるので消す
    ('drop', '「そのお悩みにこうお答えします」の節を消す',
     '<!-- 3. そのお悩みにこうお答えします -->', '<!-- 4. お任せいただくとこうなります'),
    # 本人の選択（2026-12-11）：メニューは新しい節と重なるので消す。メニューにしか無かった窓・サッシ・網戸とベランダは料金の節の注に足す
    ('drop', 'メニューの節を消す', '<!-- 8. メニュー -->', '<!-- 9. 先にお伝えしていること -->'),
    ('rep', '料金の節の注に窓・サッシ・網戸とベランダを足す',
     '<p class="szlp-note">その他気になる箇所の清掃や引越し後、退去前のお家のクリーニングも賜りますのでご相談ください</p>',
     '<p class="szlp-note">窓・サッシ・網戸やベランダなどその他気になる箇所の清掃や引越し後、退去前のお家のクリーニングも賜りますのでご相談ください</p>', 1),
    # ⬜ 金額：本人は全メニューの金額を直す予定（2026-12-11）。トイレは 9,900円にするつもり。
    #    新しい料金の一覧が来たら、料金の節・ブロックの料金・パックとの差額の一言（2,500円・4,000円・38,300円）をまとめて直す
]

# 原稿の形（見込み）
SECTION_HEADING = '節の見出しと頭の一言'
PLACES = ['エアコン', 'キッチン', 'トイレ', 'お風呂', '換気扇']      # 原稿の「## 1. エアコン」〜「## 5. 換気扇」
SECTION_LABELS = ['節の見出し', '節の頭の一言', '5つのブロックの後ろの注']
BLOCK_LABELS = ['見出し', 'チェック', 'そのままにすると', 'おうちピカっと 静岡では', '料金', 'ボタンの上の一言']
SUB_LABELS = ['そのままにすると', 'おうちピカっと 静岡では']        # LPでも小見出しとして見せるラベル

# 場所ごとの決まり（飛び先の id・写真・写真の alt・料金の節の行の名前）
PLACE_INFO = {
    'エアコン': dict(id='aircon', img='aircon_ba.jpg', alt='エアコンの吹き出し口の清掃前と清掃後', price_row='エアコン'),
    'キッチン': dict(id='kitchen', img=None, alt=None, price_row='キッチン'),
    'トイレ': dict(id='toilet', img='toilet_ba.jpg', alt='トイレの便器の清掃前と清掃後', price_row='トイレ'),
    'お風呂': dict(id='bath', img='bath_ba.jpg', alt='浴槽の清掃前と清掃後', price_row='浴室'),
    '換気扇': dict(id='kankisen', img=None, alt=None, price_row='換気扇'),
}
# 料金の5つの金額（原稿・料金の節の両方とこれが同じであること）
EXPECTED_YEN = ['13,200円', '25,300円', '13,000円', '25,300円', '13,000円']

# 見出しだけ、言葉の途中で折れないよう <wbr> を入れる（今のLPと同じ工夫。文字は変えない）。
# 原稿の見出しがここに無い形に変わったら、<wbr> なしでそのまま出す（文字は原稿どおり）。
HEADING_WBR = {
    '気になる場所はどこですか': '気になる<wbr><strong>場所</strong>は<wbr>どこですか',
    'エアコンの風がにおう': 'エアコンの<wbr>風が<wbr>におう',
    'キッチンのベタつきが取れない': 'キッチンの<wbr>ベタつきが<wbr>取れない',
    'トイレの黄ばみと黒ずみ': 'トイレの<wbr>黄ばみと<wbr>黒ずみ',
    'お風呂の黒い点と鏡のくもり': 'お風呂の<wbr>黒い点と<wbr>鏡のくもり',
    'コンロの上の換気扇がベタつく': 'コンロの上の<wbr>換気扇が<wbr>ベタつく',
}

# 新しい節に入れてはいけない言葉（今のLPの本文にはもともとあるものもある。そこは変えない。数えるのは新しい節だけ）
BANNED_WORDS = ['整える', '最適な', '丁寧に', 'しっかり', '徹底的に', '専門的な', '高品質な', '作業範囲', '概算',
                '間取り', '手が止まる', '激安', '最安値', '追加料金なし', '出張費無料', '盗難', '贅沢']

# 足す CSS（すべて .szlp .szlp-basho で始まる。今のLPの変数・型を使う）
CSS_RULES = r'''
.szlp .szlp-basho__lead { max-width: 720px; margin: -8px auto 32px; text-align: center; }
.szlp .szlp-basho__list { display: grid; gap: 28px; }
.szlp .szlp-basho-card { scroll-margin-top: 16px; padding: 28px 32px 32px; border-radius: 12px; background: #fff; box-shadow: var(--szlp-shadow); }
.szlp .szlp-basho-card__title { margin: 0 0 16px; padding-left: 14px; border-left: 5px solid var(--szlp-red); color: var(--szlp-head); font-size: clamp(1.2rem, 3.6vw, 1.4rem); font-weight: 900; line-height: 1.45; }
.szlp .szlp-basho-card__checks { display: grid; gap: 8px; margin: 0; padding: 14px 16px; border-radius: 10px; background: var(--szlp-pink); }
.szlp .szlp-basho-card__checks > li { position: relative; padding-left: 30px; color: var(--szlp-head); font-weight: 700; line-height: 1.6; }
.szlp .szlp-basho-card__checks > li::before { content: ""; position: absolute; top: calc((1.6em - 18px) / 2); left: 2px; width: 18px; height: 18px; border: 2px solid var(--szlp-red); border-radius: 3px; background: #fff; }
.szlp .szlp-basho-card__sub { display: flex; align-items: center; gap: 8px; margin: 24px 0 8px; color: var(--szlp-blue); font-size: 1.02rem; font-weight: 800; line-height: 1.5; }
.szlp .szlp-basho-card__sub::before { content: ""; flex: 0 0 auto; width: 4px; height: 1.1em; border-radius: 2px; background: var(--szlp-blue); }
.szlp .szlp-basho-card__img { width: 100%; margin: 20px 0 0; border: 1px solid var(--szlp-line); border-radius: 8px; }
.szlp .szlp-basho-card__price { margin: 22px 0 0; padding: 12px 18px; border: 1px solid var(--szlp-line); border-top: 4px solid var(--szlp-red); border-radius: 10px; background: #fff; }
.szlp .szlp-basho-card__price p { color: var(--szlp-head); font-weight: 700; line-height: 1.5; }
.szlp .szlp-basho-card__price p + p { margin-top: 6px; padding-top: 6px; border-top: 1px dashed var(--szlp-line); }
.szlp .szlp-basho-card__yen { display: inline-block; color: var(--szlp-red-dark); font-size: 1.4rem; font-weight: 900; white-space: nowrap; }
.szlp .szlp-basho-card__lead { margin: 24px 0 12px; color: var(--szlp-head); font-weight: 700; text-align: center; }
.szlp .szlp-basho-card__actions { justify-content: center; }
.szlp .szlp-basho__note { margin: 24px 0 0; color: #666; font-size: .85rem; line-height: 1.7; }
.szlp .szlp-basho__lead p, .szlp .szlp-basho-card__text p, .szlp .szlp-basho__note { text-wrap: pretty; }
.szlp .szlp-basho-card__checks > li, .szlp .szlp-basho-card__lead { text-wrap: balance; }
/* 1画面目のすぐ下の申し込みの帯の、料金の節へ飛ぶボタン（フォーム・電話より目立たない白地の小さなボタン。下向きの印は線で描く） */
.szlp .szlp-basho-ryokin { margin: 18px 0 0; text-align: center; }
.szlp .szlp-basho-ryokin-btn { display: inline-flex; align-items: center; gap: 10px; min-height: 44px; padding: 8px 22px 8px 26px; border: 2px solid #1565c0; border-radius: 999px; background: #fff; color: #1565c0; font-size: .95rem; font-weight: 700; line-height: 1.3; text-decoration: none; }
.szlp .szlp-basho-ryokin-btn::after { content: ""; width: 7px; height: 7px; margin-top: -4px; border-right: 2px solid currentColor; border-bottom: 2px solid currentColor; transform: rotate(45deg); }
.szlp .szlp-basho-ryokin-btn:hover { background: #e3f2fd; color: #1565c0; text-decoration: none; }
/* 飛んだ先（料金の節。新しい節より後ろにある兄弟の節）の見出しが画面の端に付かないように */
.szlp .szlp-basho ~ #szlp-ryokin { scroll-margin-top: 16px; }
@media (min-width: 641px) {
  .szlp .szlp-basho-card__actions .szlp-btn { flex: 1 1 0; }
}
@media (max-width: 640px) {
  .szlp .szlp-basho__lead { text-align: left; }
  .szlp .szlp-basho-card { padding: 22px 16px 24px; }
  .szlp .szlp-basho-card__checks { padding: 12px 10px; }
  .szlp .szlp-basho-card__checks > li { padding-left: 25px; font-size: .92rem; }
  .szlp .szlp-basho-card__checks > li::before { left: 0; }
  .szlp .szlp-basho-card__yen { font-size: 1.3rem; }
  .szlp .szlp-basho-card__lead { font-size: .95rem; }
}
'''.strip('\n')


# ============================================================
# 道具
# ============================================================
def die(msg):
    print('止めました：' + msg, file=sys.stderr)
    sys.exit(1)


def read_text(path):
    if not os.path.isfile(path):
        die('ファイルがありません：' + path)
    # newline='' で、改行（\r\n と \n が混ざっている）を元のまま保つ
    with open(path, encoding='utf-8', newline='') as f:
        return f.read()


def write_text_atomic(path, text):
    """一時ファイルに書いてから置き換える（途中で失敗しても前のファイルを壊さない）"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    os.replace(tmp, path)


def md5_of(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def jpeg_size(path):
    """JPEG の幅と高さを、ファイルの頭の情報（SOF）から読む"""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:2] != b'\xff\xd8':
        die('JPEG ではありません：' + path)
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            die('JPEG の中身が読めません：' + path)
        while i < len(data) and data[i] == 0xFF:
            i += 1
        marker = data[i]
        i += 1
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        seg_len = struct.unpack('>H', data[i:i + 2])[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack('>HH', data[i + 3:i + 7])
            return w, h
        i += seg_len
    die('JPEG の大きさが見つかりません：' + path)


def count_once(text, sub, what):
    n = text.count(sub)
    if n != 1:
        die(f'{what}：見込み1件・実際{n}件')


def esc(s):
    return html.escape(s, quote=False)


def visible_lines(fragment):
    """HTML の切れはしから、画面に出る文字を行ごとに取り出す。
    文の中に入れるタグ（wbr・strong・span）は外してつなげ、それ以外のタグは行の区切りにする"""
    s = re.sub(r'<!--.*?-->', '', fragment, flags=re.S)
    s = re.sub(r'<style\b.*?</style>', '\n', s, flags=re.S)
    s = re.sub(r'<wbr\s*/?>', '', s)
    s = re.sub(r'</?(?:strong|span)\b[^>]*>', '', s)
    s = re.sub(r'<[^>]+>', '\n', s)
    s = html.unescape(s)
    return [ln.strip() for ln in s.split('\n') if ln.strip()]


class HtmlTree(HTMLParser):
    """HTML の切れはしを木にする（組み立てとは別の道で、出来上がりの部品の並びを読むため）。
    どの部品も tag・cls（class の値）・id・attrs・kids（子の部品）・text（中の文字を全部つなげたもの）を持つ"""
    VOID = {'img', 'wbr', 'br', 'hr', 'meta', 'link', 'input', 'source'}

    def __init__(self, fragment):
        super().__init__(convert_charrefs=True)
        self.root = dict(tag='#root', cls='', id='', attrs={}, kids=[], text='')
        self.stack = [self.root]
        self.feed(fragment)
        self.close()
        if len(self.stack) != 1:
            die('新しい節の HTML に閉じていないタグがあります：<' + self.stack[-1]['tag'] + '>')

    def _node(self, tag, attrs):
        a = dict(attrs)
        node = dict(tag=tag, cls=a.get('class') or '', id=a.get('id') or '', attrs=a, kids=[], text='')
        self.stack[-1]['kids'].append(node)
        return node

    def handle_starttag(self, tag, attrs):
        node = self._node(tag, attrs)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self._node(tag, attrs)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if len(self.stack) < 2 or self.stack[-1]['tag'] != tag:
            die(f'新しい節の HTML の閉じタグの対応が合いません：</{tag}>')
        self.stack.pop()

    def handle_data(self, data):
        for n in self.stack:
            n['text'] += data


def has_cls(node, c):
    return c in node['cls'].split()


def tag_cls(node):
    return f"{node['tag']}.{'.'.join(node['cls'].split())}" if node['cls'] else node['tag']


def apply_outside_edit(text, e):
    """節の外の直しを1つ掛ける（件数・範囲が見込みと違えば止める）"""
    kind, what = e[0], e[1]
    if kind == 'rep':
        _, _, old, new, n = e
        k = text.count(old)
        if k != n:
            die(f'節の外の直し「{what}」：見込み{n}件・実際{k}件')
        if old in new and text.count(new) != 0:
            die(f'節の外の直し「{what}」：直したあとの文字がもうあります')
        return text.replace(old, new)
    if kind == 'drop':
        _, _, start, end = e
        count_once(text, start, f'節の外の直し「{what}」の頭のコメント')
        count_once(text, end, f'節の外の直し「{what}」の次の節のコメント')
        i, j = text.index(start), text.index(end)
        chunk = text[i:j]
        if not i < j or chunk.count('<section') != 1 or chunk.count('</section>') != 1:
            die(f'節の外の直し「{what}」：消す範囲が節1つ分ではありません')
        return text[:i] + text[j:]
    die(f'節の外の直しの種類が分かりません：{kind}')


def revert_outside_edit(text, e, live):
    """節の外の直しを1つ逆に戻す（止める条件で使う。消した節は本番の写しから取ってくる）"""
    kind, what = e[0], e[1]
    if kind == 'rep':
        _, _, old, new, n = e
        k = text.count(new)
        if k != n:
            die(f'戻すときの節の外の直し「{what}」：見込み{n}件・実際{k}件')
        return text.replace(new, old)
    _, _, start, end = e
    if start in text:
        die(f'戻すときの節の外の直し「{what}」：消したはずの節が残っています')
    count_once(text, end, f'戻すときの節の外の直し「{what}」の次の節のコメント')
    chunk = live[live.index(start):live.index(end)]
    j = text.index(end)
    return text[:j] + chunk + text[j:]


# ============================================================
# 1. 本番の写しから計測を外す（--live のとき）
# ============================================================
def get_body(lp_body_path):
    php = read_text(lp_body_path)
    first, rest = php.split('\n', 1)
    if not first.startswith('<?php defined'):
        die('lp-body.php の1行目が見込みと違います：' + first[:60])
    return rest.strip()


def strip_live(live, body):
    count_once(live, body, '本番の写しの中の、プラグインの本文')
    page, ns = re.subn(r'<script\b.*?</script>', '', live, flags=re.S | re.I)
    page, nn = re.subn(r'<noscript\b.*?</noscript>', '', page, flags=re.S | re.I)
    count_once(page, GTM_PREFETCH, 'googletagmanager の dns-prefetch')
    page = page.replace(GTM_PREFETCH, '')
    for w in TRACKING_WORDS + ['<noscript']:
        if w.lower() in page.lower():
            die(f'計測の「{w}」が残っています')
    count_once(page, body, '計測を外したあとの、プラグインの本文')
    return page, ns, nn


# ============================================================
# 2. 原稿を読む
# ============================================================
def parse_genkou(md):
    """原稿の ```text の囲みを読む。返すもの：[(見出し, [(ラベル, [行…]), …]), …]"""
    if '\r' in md:
        md = md.replace('\r\n', '\n')
    blocks = []
    for m in re.finditer(r'^```text\n(.*?)^```[ \t]*$', md, flags=re.M | re.S):
        before = md[:m.start()]
        heads = re.findall(r'^## (.+?)[ \t]*$', before, flags=re.M)
        if not heads:
            die('原稿：囲みの前に「## 」の見出しがありません')
        body = m.group(1).rstrip('\n')
        items = []
        for line in body.split('\n'):
            lab = re.fullmatch(r'【(.+)】', line)
            if lab:
                items.append((lab.group(1), []))
                continue
            if line.strip() == '':
                die(f'原稿：「{heads[-1]}」の囲みに空の行があります')
            if not items:
                die(f'原稿：「{heads[-1]}」の囲みで、ラベルより前に文があります：{line}')
            items[-1][1].append(line)
        blocks.append((heads[-1], items))
    if len(blocks) != 6:
        die(f'原稿：```text の囲みが見込み6つ・実際{len(blocks)}つ')

    head0, items0 = blocks[0]
    if head0 != SECTION_HEADING:
        die(f'原稿：1つ目の囲みの見出しが「{head0}」（見込み「{SECTION_HEADING}」）')
    if [k for k, _ in items0] != SECTION_LABELS:
        die(f'原稿：節の囲みのラベルが見込みと違います：{[k for k, _ in items0]}')
    sec = dict(items0)
    if len(sec['節の見出し']) != 1 or len(sec['5つのブロックの後ろの注']) != 1 or not sec['節の頭の一言']:
        die('原稿：節の見出し・頭の一言・後ろの注の行の数が見込みと違います')

    places = []
    for n, (head, items) in enumerate(blocks[1:], start=1):
        m = re.fullmatch(r'([0-9])\. (.+)', head)
        if not m or int(m.group(1)) != n:
            die(f'原稿：{n}つ目の場所の見出しが「{head}」（見込み「{n}. ○○」）')
        name = m.group(2)
        if [k for k, _ in items] != BLOCK_LABELS:
            die(f'原稿：「{head}」のラベルが見込みと違います：{[k for k, _ in items]}')
        d = dict(items)
        if any(not v for v in d.values()):
            die(f'原稿：「{head}」に中身の無いラベルがあります')
        if len(d['見出し']) != 1 or len(d['ボタンの上の一言']) != 1:
            die(f'原稿：「{head}」の見出し・ボタンの上の一言は1行の見込み')
        if len(d['チェック']) != 3 or not all(x.startswith('□ ') for x in d['チェック']):
            die(f'原稿：「{head}」のチェックが「□ 」で始まる3行になっていません')
        if not 1 <= len(d['料金']) <= 2:
            die(f'原稿：「{head}」の料金の行の数が見込みと違います（{len(d["料金"])}行）')
        places.append((name, d))
    names = [p for p, _ in places]
    if names != PLACES:
        die(f'原稿：場所の並びが見込みと違います：{names}')
    return sec, places


def split_price(line, place):
    """料金の行を「名前」と「金額」に分ける（あいだの半角の空白はそのまま残す）"""
    m = re.fullmatch(r'(.*\S) ([0-9]{1,3}(?:,[0-9]{3})*円.*)', line)
    if not m:
        die(f'原稿：「{place}」の料金の行の形が見込みと違います：{line}')
    return m.group(1), m.group(2)


# ============================================================
# 3. 新しい節を組む
# ============================================================
def heading_html(text):
    w = HEADING_WBR.get(text)
    if w is None:
        print(f'お知らせ：見出し「{text}」は <wbr> の表に無いので、そのまま出しました')
        return esc(text)
    if re.sub(r'<[^>]+>', '', w) != text:
        die(f'見出しの <wbr> の表の文字が原稿と違います：{text}')
    return w


def build_section(sec, places, img_sizes):
    i1, i2, i3 = '    ', '      ', '        '
    out = []
    out.append(SECTION_COMMENT)
    out.append('  <section class="szlp-section szlp-section--cream szlp-basho" id="szlp-basho">')
    out.append(i1 + '<div class="szlp-container">')
    out.append(i2 + f'<h2 class="szlp-title">{heading_html(sec["節の見出し"][0])}</h2>')
    out.append(i2 + '<div class="szlp-basho__lead">' + ''.join(f'<p>{esc(x)}</p>' for x in sec['節の頭の一言']) + '</div>')
    out.append(i2 + '<div class="szlp-basho__list">')
    for name, d in places:
        info = PLACE_INFO[name]
        c = []
        c.append(f'<article class="szlp-basho-card" id="szlp-basho-{info["id"]}">')
        c.append(f'  <h3 class="szlp-basho-card__title">{heading_html(d["見出し"][0])}</h3>')
        c.append('  <ul class="szlp-basho-card__checks">'
                 + ''.join(f'<li>{esc(x[2:])}</li>' for x in d['チェック']) + '</ul>')
        c.append(f'  <h4 class="szlp-basho-card__sub">{esc(SUB_LABELS[0])}</h4>')
        c.append('  <div class="szlp-basho-card__text">' + ''.join(f'<p>{esc(x)}</p>' for x in d['そのままにすると']) + '</div>')
        if info['img']:
            w, h = img_sizes[info['img']]
            c.append(f'  <img class="szlp-basho-card__img" src="./images/{info["img"]}" alt="{esc(info["alt"])}"'
                     f' width="{w}" height="{h}" loading="lazy" decoding="async">')
        c.append(f'  <h4 class="szlp-basho-card__sub">{esc(SUB_LABELS[1])}</h4>')
        c.append('  <div class="szlp-basho-card__text">' + ''.join(f'<p>{esc(x)}</p>' for x in d['おうちピカっと 静岡では']) + '</div>')
        prices = []
        for line in d['料金']:
            label, yen = split_price(line, name)
            prices.append(f'<p>{esc(label)} <span class="szlp-basho-card__yen">{esc(yen)}</span></p>')
        c.append('  <div class="szlp-basho-card__price">' + ''.join(prices) + '</div>')
        c.append(f'  <p class="szlp-basho-card__lead">{esc(d["ボタンの上の一言"][0])}</p>')
        c.append('  <div class="szlp-actions szlp-basho-card__actions">')
        c.append('    ' + BTN_FORM)
        c.append('    ' + BTN_TEL)
        c.append('  </div>')
        c.append('</article>')
        out.extend(i3 + x for x in c)
    out.append(i2 + '</div>')
    out.append(i2 + f'<p class="szlp-basho__note">{esc(sec["5つのブロックの後ろの注"][0])}</p>')
    out.append(i1 + '</div>')
    out.append('  </section>')
    return '\n'.join(out)


# ============================================================
# 4. 止める条件（書き出す最終の文字列に掛ける）
# ============================================================
def genkou_lines_raw(md):
    """原稿の囲みの中の文を、ラベルの形を使わずに素直に取り出す（組み立てとは別の道で読む）"""
    md = md.replace('\r\n', '\n')
    lines, tail = [], []
    for m in re.finditer(r'^```text\n(.*?)^```[ \t]*$', md, flags=re.M | re.S):
        to = lines
        for line in m.group(1).split('\n'):
            lab = re.fullmatch(r'【(.+)】', line)
            if lab:
                # 「5つのブロックの後ろの注」は、ラベルの名前どおりページでは5つのブロックの後ろに置く
                to = tail if lab.group(1) == '5つのブロックの後ろの注' else lines
                continue
            if not line.strip():
                continue
            to.append(line[2:] if line.startswith('□ ') else line)   # □ は四角の印に置き換えた
    return lines + tail


def yen_int(s):
    m = re.fullmatch(r'([0-9]{1,3}(?:,[0-9]{3})*)円', s)
    if not m:
        die(f'金額の形が読めません：{s}')
    return int(m.group(1).replace(',', ''))


def price_rows(ul_html):
    rows = []
    for li in re.findall(r'<li>(.*?)</li>', ul_html, flags=re.S):
        nm = re.search(r'<div class="szlp-price__name[^"]*">(.*?)</div>', li, flags=re.S)
        yn = re.search(r'<div class="szlp-price__yen">(.*?)</div>', li, flags=re.S)
        if not nm or not yn:
            die('料金の節の行の形が見込みと違います')
        name = ''.join(visible_lines(nm.group(1)))
        ym = re.match(r'([0-9]{1,3}(?:,[0-9]{3})*円)', ''.join(visible_lines(yn.group(1))))
        if not ym:
            die(f'料金の節の金額が読めません：{name}')
        rows.append((name, ym.group(1)))
    return rows


def check_all(page, live_stripped, body, md, sec, places, section_html, css_add, img_sizes, img_files):
    """img_files：images/ の名前 → 検査に使うファイル（お風呂・トイレはまだ置き換える前の一時ファイル）"""
    results = []

    # --- 新しい節を、書き出す最終の文字列から取り出す ---
    count_once(page, SECTION_COMMENT, '新しい節の目印')
    s0 = page.index(SECTION_COMMENT)
    sect = page[s0:s0 + len(section_html)]
    if sect != section_html or not sect.endswith('</section>') or not page[s0 + len(sect):].startswith('\n\n  <!-- '):
        die('書き出す文字列の中の新しい節が、組んだものと違います')
    if '<!-- 2. こんなお悩みはありませんか？ -->' in page and page.index('<!-- 2. こんなお悩みはありませんか？ -->') > s0:
        die('新しい節が「こんなお悩みはありませんか？」の節より前にあります')
    vis = visible_lines(sect)

    # (1) 原稿の囲みの文が、新しい節にすべて入っている（1行ずつ・1文ずつ・原稿の順）
    want = genkou_lines_raw(md)
    pos = 0
    for line in want:
        try:
            pos = vis.index(line, pos) + 1
        except ValueError:
            die(f'原稿の文が新しい節に（この順で）ありません：{line}')
    joined = '\n'.join(vis)
    n_sent = 0
    for line in want:
        for sent in re.findall(r'[^。]+。?', line):
            n_sent += 1
            if sent not in joined:
                die(f'原稿の文が新しい節にありません：{sent}')
    results.append(f'原稿の囲みの文 {len(want)}行（{n_sent}文）が、新しい節に原稿の順ですべて入っている')

    # (1b) 原稿に無い文字を足していない（画面に出る文字 ＝ 原稿の文・小見出し・ボタンの文字 だけ）
    allowed = set(want) | set(SUB_LABELS) | {'お問い合わせフォーム', 'お電話はこちらをタップ'}
    extra = [v for v in vis if v not in allowed]
    if extra:
        die(f'原稿に無い文字が新しい節に出ています：{extra}')
    alts = re.findall(r'<img [^>]*alt="([^"]*)"', sect)
    # 道具の中の PLACE_INFO と比べると自分で自分を照合することになるので、依頼文の3つをここに別に書いて比べる
    want_alts = ['エアコンの吹き出し口の清掃前と清掃後', 'トイレの便器の清掃前と清掃後', '浴槽の清掃前と清掃後']
    if alts != want_alts:
        die(f'写真の alt が見込みと違います：{alts}')
    results.append(f'画面に出る文字 {len(vis)}行は、原稿の文・小見出し・ボタンの文字だけ（写真の下の説明文なし）。alt は3つとも指示どおり')

    # (1c) 原稿の各行が、新しい節にちょうど1回ずつ出ている（2回出していない）
    tree = HtmlTree(sect)

    def walk(n):
        yield n
        for k in n['kids']:
            yield from walk(k)
    cv = Counter(vis)
    for line, n in Counter(want).items():
        if cv[line] != n:
            die(f'原稿の行が新しい節に{cv[line]}回出ています（原稿では{n}回）：{line}')
    results.append('原稿の各行が新しい節にちょうど1回ずつ出ている')

    # (1d) 部品の並び。見込みはここに別に書く（組み立ての道具の中の値とは比べない）
    # 節の頭の場所のボタンは本人の指示で外した（2026-12-11）。ブロックの id は残す
    want_top = ['h2.szlp-title', 'div.szlp-basho__lead', 'div.szlp-basho__list', 'p.szlp-basho__note']
    want_ids = ['szlp-basho-aircon', 'szlp-basho-kitchen', 'szlp-basho-toilet', 'szlp-basho-bath', 'szlp-basho-kankisen']
    want_names = ['エアコン', 'キッチン', 'トイレ', 'お風呂', '換気扇']   # 原稿の場所の並び
    want_photo = {'szlp-basho-aircon': ('aircon_ba.jpg', 'エアコンの吹き出し口の清掃前と清掃後'),
                  'szlp-basho-toilet': ('toilet_ba.jpg', 'トイレの便器の清掃前と清掃後'),
                  'szlp-basho-bath': ('bath_ba.jpg', '浴槽の清掃前と清掃後')}
    # 写真のあるブロックは、1つ目の本文のすぐ後ろ（4つ目の後ろ）に「写真」が入る
    want_parts = ['見出し', 'チェック', '小見出し「そのままにすると」', '本文',
                  '小見出し「おうちピカっと 静岡では」', '本文', '料金', 'ボタンの上の一言', 'ボタン']

    def kid_texts(n, child_tag, what):
        bad = [tag_cls(k) for k in n['kids'] if k['tag'] != child_tag]
        if bad:
            die(f'{what}の中に見込みと違う部品があります：{bad}')
        return [k['text'].strip() for k in n['kids']]

    tops = tree.root['kids']
    if [tag_cls(n) for n in tops] != ['section.szlp-section.szlp-section--cream.szlp-basho'] or tops[0]['id'] != 'szlp-basho':
        die(f'新しい節の外側が見込みと違います：{[tag_cls(n) for n in tops]}')
    conts = tops[0]['kids']
    if [tag_cls(n) for n in conts] != ['div.szlp-container']:
        die(f'新しい節の szlp-container が見込みと違います：{[tag_cls(n) for n in conts]}')
    top = conts[0]['kids']
    if [tag_cls(n) for n in top] != want_top:
        die(f'節の部品の並びが見込みと違います：{" → ".join(tag_cls(n) for n in top)}')
    h2, lead, lst, note = top
    if h2['text'].strip() != sec['節の見出し'][0]:
        die(f'節の見出しが原稿と違います：{h2["text"].strip()}')
    if kid_texts(lead, 'p', '節の頭の一言') != sec['節の頭の一言']:
        die('節の頭の一言が原稿と違います')
    if note['text'].strip() != sec['5つのブロックの後ろの注'][0]:
        die(f'5つのブロックの後ろの注が原稿と違います：{note["text"].strip()}')
    cards = lst['kids']
    if [tag_cls(c) for c in cards] != ['article.szlp-basho-card'] * 5 or [c['id'] for c in cards] != want_ids:
        die(f'5つのブロックの並びが見込みと違います：{[(tag_cls(c), c["id"]) for c in cards]}')
    if [nm for nm, _ in places] != want_names:
        die(f'原稿の場所の並びが見込みと違います：{[nm for nm, _ in places]}')
    for card, (name, d) in zip(cards, places):
        parts = []
        for k in card['kids']:
            if k['tag'] == 'h3' and has_cls(k, 'szlp-basho-card__title'):
                parts.append('見出し')
            elif k['tag'] == 'ul' and has_cls(k, 'szlp-basho-card__checks'):
                parts.append('チェック')
            elif k['tag'] == 'h4' and has_cls(k, 'szlp-basho-card__sub'):
                parts.append(f'小見出し「{k["text"].strip()}」')
            elif k['tag'] == 'div' and has_cls(k, 'szlp-basho-card__text'):
                parts.append('本文')
            elif k['tag'] == 'img' and has_cls(k, 'szlp-basho-card__img'):
                parts.append('写真')
            elif k['tag'] == 'div' and has_cls(k, 'szlp-basho-card__price'):
                parts.append('料金')
            elif k['tag'] == 'p' and has_cls(k, 'szlp-basho-card__lead'):
                parts.append('ボタンの上の一言')
            elif k['tag'] == 'div' and has_cls(k, 'szlp-actions'):
                parts.append('ボタン')
            else:
                parts.append(f'知らない部品（{tag_cls(k)}）')
        has_photo = card['id'] in want_photo
        wp = want_parts[:4] + (['写真'] if has_photo else []) + want_parts[4:]
        if parts != wp:
            die(f'「{name}」のブロックの部品の並びが見込みと違います：{" → ".join(parts)}')
        k = card['kids']
        off = 1 if has_photo else 0
        if has_photo:
            fn, alt = want_photo[card['id']]
            if (k[4]['attrs'].get('src'), k[4]['attrs'].get('alt')) != ('./images/' + fn, alt):
                die(f'「{name}」の写真が見込みと違います：{k[4]["attrs"]}')
        got = {
            '見出し': [k[0]['text'].strip()],
            'チェック': kid_texts(k[1], 'li', f'「{name}」のチェック'),
            'そのままにすると': kid_texts(k[3], 'p', f'「{name}」の本文'),
            'おうちピカっと 静岡では': kid_texts(k[5 + off], 'p', f'「{name}」の本文'),
            '料金': kid_texts(k[6 + off], 'p', f'「{name}」の料金'),
            'ボタンの上の一言': [k[7 + off]['text'].strip()],
        }
        exp = {lab: (d[lab] if lab != 'チェック' else [x[2:] for x in d[lab]]) for lab in got}
        for lab in got:
            if got[lab] != exp[lab]:
                die(f'「{name}」の「{lab}」が原稿と違います：{got[lab]}（原稿 {exp[lab]}）')
        if [tag_cls(a) for a in k[8 + off]['kids']] != ['a.szlp-btn.szlp-btn--form', 'a.szlp-btn.szlp-btn--tel']:
            die(f'「{name}」のボタンの並びが見込みと違います')
    results.append('5つのブロックの部品の並びが、見出し → チェック → 小見出し「そのままにすると」→ 本文 → [写真] → '
                   '小見出し「おうちピカっと 静岡では」→ 本文 → 料金 → ボタンの上の一言 → ボタン（フォーム・電話）。'
                   '写真はエアコン・トイレ・お風呂の3つだけ。部品の中身は原稿のその場所・そのラベルの行と同じ')

    # (2) 新しい節に入れてはいけない言葉が0（生の HTML・画面の文字・空白を詰めた文字・足した CSS のどれにも無い）
    flat = re.sub(r'\s+', '', ''.join(vis))
    for w in BANNED_WORDS:
        for where, text in (('HTML', sect), ('画面の文字', joined), ('空白を詰めた文字', flat), ('足した CSS', css_add)):
            if w in text:
                die(f'新しい節（{where}）に「{w}」があります')
    results.append(f'入れてはいけない言葉 {len(BANNED_WORDS)}語が、新しい節と足した CSS に0件')

    # (3) 料金の5つの金額が、lp-body.php の料金の節（<!-- 11. 料金 --> から）の同じ場所の行と同じ
    count_once(body, '<!-- 11. 料金 -->', '料金の節の目印')
    p0 = body.index('<!-- 11. 料金 -->')
    p1 = body.index('<!-- 12.', p0)
    uls = re.findall(r'<ul class="szlp-price">(.*?)</ul>', body[p0:p1], flags=re.S)
    if len(uls) != 2:
        die(f'料金の節の表が見込み2つ・実際{len(uls)}つ')
    single, packs = price_rows(uls[0]), price_rows(uls[1])
    got = []
    row_yen = {}
    for name, d in places:
        _, yen = split_price(d['料金'][0], name)
        amount = re.match(r'[0-9,]+円', yen).group(0)
        got.append(amount)
        key = PLACE_INFO[name]['price_row']
        hits = [y for n, y in single if n.startswith(key)]
        if len(hits) != 1:
            die(f'料金の節に「{key}」で始まる行が見込み1つ・実際{len(hits)}つ')
        if hits[0] != amount:
            die(f'「{name}」の金額が原稿 {amount}・料金の節 {hits[0]} で違います')
        row_yen[key] = yen_int(hits[0])
    if got != EXPECTED_YEN:
        die(f'料金の5つの金額が見込みと違います：{got}')
    results.append('料金の5つの金額 ' + '・'.join(got) + ' が、料金の節の同じ場所の行（エアコン・キッチン・トイレ・浴室・換気扇）と同じ')

    # (3b) 原稿の中の計算で出した金額（38,300円・2,500円・4,000円）が、料金の節の金額から計算して合う
    def pack_yen(*parts):
        hits = [y for n, y in packs if all(p in n for p in parts) and n.count('＋') == len(parts) - 1]
        if len(hits) != 1:
            die(f'パックの行（{"＋".join(parts)}）が見込み1つ・実際{len(hits)}つ')
        return yen_int(hits[0])
    notes = []
    for name, d in places:
        for line in d['料金'][1:]:
            if name == 'キッチン' and line.startswith('換気扇も一緒なら'):
                v = yen_int(re.search(r'[0-9,]+円', split_price(line, name)[1]).group(0))
                if v != row_yen['キッチン'] + row_yen['換気扇']:
                    die(f'キッチンの2行目の金額 {v} が、キッチン＋換気扇の計算と合いません')
                notes.append(f'キッチン＋換気扇＝{v:,}円')
            else:
                die(f'「{name}」の料金の2行目の確かめ方が決まっていません：{line}')
        m = re.search(r'([0-9,]+円)お得', d['ボタンの上の一言'][0])
        if m:
            v = yen_int(m.group(1))
            parts = {'トイレ': ('浴室', 'トイレ'), 'お風呂': ('浴室', 'トイレ'), '換気扇': ('浴室', 'キッチン', '換気扇')}.get(name)
            if parts is None:
                die(f'「{name}」のお得の金額の確かめ方が決まっていません')
            calc = sum(row_yen[p] for p in parts) - pack_yen(*parts)
            if v != calc:
                die(f'「{name}」の「{m.group(1)}お得」が、料金の節からの計算 {calc:,}円 と合いません')
            notes.append(f'{name}の一言 {v:,}円お得＝{"＋".join(parts)}の合計−パック')
    results.append('原稿の中の計算の金額も料金の節と合う：' + '／'.join(notes))

    # (4) 計測のタグが index.html に0
    low = page.lower()
    for w in ['<script', '</script', '<noscript', 'googletagmanager', 'gtag(', 'googlesitekit']:
        if w in low:
            die(f'計測の「{w}」が index.html に残っています')
    for w in ['GTM-', 'AW-']:
        if w in page:
            die(f'計測の「{w}」が index.html に残っています')
    results.append('計測のタグ（script・noscript・googletagmanager・GTM-・AW-・gtag(・googlesitekit）が index.html に0件')

    # (5) 確認用の帯・robots・題名・節の外の直し（一覧を逆の順に）・足した CSS・新しい節を戻すと、
    #     live_stripped.html と1文字も違わない（一覧にない違いが1つでもあれば止まる。消した節は本番の写しから戻す）
    back = page
    for new, old, what in ((BANNER, '', '確認用の帯'), (ROBOTS_NEW, ROBOTS_OLD, 'robots'), (TITLE_NEW, TITLE_OLD, '題名')):
        count_once(back, new, f'戻すときの「{what}」')
        back = back.replace(new, old)
    for e in reversed(OUTSIDE_EDITS):
        back = revert_outside_edit(back, e, live_stripped)
    for new, old, what in ((css_add + '</style>', '</style>', '足した CSS'), (section_html + '\n\n  ', '', '新しい節')):
        count_once(back, new, f'戻すときの「{what}」')
        back = back.replace(new, old)
    if back != live_stripped:
        k = next((i for i, (a, b) in enumerate(zip(back, live_stripped)) if a != b), min(len(back), len(live_stripped)))
        die(f'戻した文字列が live_stripped.html と違います（{k}文字目：{back[k:k + 40]!r} / {live_stripped[k:k + 40]!r}）')
    results.append(f'確認用の帯・robots・題名・節の外の直し {len(OUTSIDE_EDITS)}件・足した CSS・新しい節を戻すと、'
                   'live_stripped.html と1文字も違わない（一覧にない違いは0）')

    # (5b) 足した CSS のセレクタは全部 .szlp .szlp-basho で始まる
    sels = []
    for m in re.finditer(r'([^{}]+)\{', css_add):
        head = re.sub(r'/\*.*?\*/', '', m.group(1), flags=re.S).strip()
        if head.startswith('@media'):
            continue
        sels.extend(x.strip() for x in head.split(','))
    bad = [x for x in sels if not x.startswith('.szlp .szlp-basho')]
    if bad or not sels:
        die(f'足した CSS に .szlp .szlp-basho で始まらないセレクタがあります：{bad}')
    if css_add.count('{') != css_add.count('}'):
        die('足した CSS の { と } の数が合いません')
    results.append(f'足した CSS のセレクタ {len(sels)}個はすべて .szlp .szlp-basho で始まる（既存の CSS は戻すと同じ）')

    # (5c) ブロックの id（場所のボタンは外したが id は残す）・電話とフォームのボタン
    ids = re.findall(r'<article class="szlp-basho-card" id="([^"]+)"', sect)
    if len(ids) != 5 or len(set(ids)) != 5 or page.count('id="szlp-basho-') != 5:
        die(f'ブロックの id が見込みと違います：{ids}')
    if sect.count(BTN_FORM) != 5 or sect.count(BTN_TEL) != 5:
        die('電話とフォームのボタンが5組ありません')
    # ボタンは本番の写しにある申し込みの帯のボタンと1文字も違わないこと（道具の中の値どうしで比べない）
    btn_re = r'<a class="szlp-btn szlp-btn--(?:form|tel)"[^>]*>.*?</a>'
    live_btns = set(re.findall(btn_re, live_stripped, flags=re.S))
    sect_btns = re.findall(btn_re, sect, flags=re.S)
    if len(sect_btns) != 10 or not live_btns or any(b not in live_btns for b in sect_btns):
        die(f'電話とフォームのボタンが、本番の申し込みの帯のボタンと違います：{sorted(set(sect_btns) - live_btns)}')
    # 節の中のリンクは、本番の帯にある行き先だけ
    live_hrefs = set(re.findall(r'href="([^"#][^"]*)"', ''.join(live_btns)))
    odd = [h for h in re.findall(r'href="([^"]*)"', sect) if h not in live_hrefs]
    if odd:
        die(f'節の中に、本番の帯に無い行き先のリンクがあります：{odd}')
    results.append('ブロックの id は5つ。電話とフォームのボタン5組は、本番の写しの申し込みの帯のボタンと1文字も違わない（本番の番号・本番の問い合わせページ）。節の中のリンクはこの2つの行き先だけ')

    # (5d) 節の外の直しが、出来上がりで見込みどおり（見込みは一覧とは別にここに書く）
    def region(start, end_comment_prefix):
        count_once(page, start, f'「{start}」')
        i = page.index(start)
        return page[i:page.index(end_comment_prefix, i + len(start))]
    hero = region('<!-- 1. 1画面目 -->', '<!-- 1-2.')
    if hero.count('9,900円（税込）〜') != 1 or hero.count('13,000円（税込）〜') != 0:
        die(f'1画面目の金額が見込みと違います：9,900円 {hero.count("9,900円（税込）〜")}件・13,000円 {hero.count("13,000円（税込）〜")}件')
    if page.count('9,900円') != 1:
        die(f'「9,900円」が1画面目のほかにもあります（{page.count("9,900円")}件）')
    if any('当店の実績' in v for v in visible_lines(page)) or '<!-- 当店の実績 -->' in page:
        die('「当店の実績」の節が残っています')
    band = region('<!-- 1-2. 申し込み（1画面目のすぐ下） -->', '<!-- 2.')
    if page.count('料金はこちら') != 1 or band.count('料金はこちら') != 1:
        die(f'「料金はこちら」が1画面目のすぐ下の帯にちょうど1件ではありません（全体で{page.count("料金はこちら")}件）')
    to = re.findall(r'<a [^>]*href="#([^"]+)"[^>]*>料金はこちら</a>', band)
    if len(to) != 1 or page.count(f'id="{to[0]}"') != 1:
        die(f'「料金はこちら」の飛び先の id が1件ではありません：{to}')
    price_sec = re.search(r'<!-- 11\. 料金 -->\s*<section\b([^>]*)>', page)
    if not price_sec or f'id="{to[0]}"' not in price_sec.group(1):
        die('「料金はこちら」の飛び先が料金の節ではありません')
    results.append('節の外の直し：1画面目は 9,900円（税込）〜 が1件で 13,000円 は0件／「当店の実績」は0件／'
                   f'「料金はこちら」は1画面目のすぐ下の帯に1件で、飛び先 #{to[0]} は料金の節に1件だけ')

    # (6) images/ の3枚があり、index.html から参照している画像がすべてある（写した2枚は元と同じ中身）
    #     お風呂・トイレは、置き換える前の一時ファイルで確かめる
    for fn in ['aircon_ba.jpg', 'bath_ba.jpg', 'toilet_ba.jpg']:
        if not os.path.isfile(img_files.get(fn, '')):
            die(f'images/{fn} がありません')
    refs = re.findall(r'(?:src|href|srcset)="\./([^"]+)"', page)
    for r in refs:
        fn = r[len('images/'):] if r.startswith('images/') else None
        path = img_files[fn] if fn in img_files else os.path.join(REPO, r)
        if not os.path.isfile(path):
            die(f'index.html が参照している {r} がありません')
    for fn in ['aircon_ba.jpg', 'bath_ba.jpg', 'toilet_ba.jpg']:
        if f'images/{fn}' not in refs:
            die(f'images/{fn} が index.html から参照されていません')
    for fn, src in COPY_IMAGES.items():
        if md5_of(img_files[fn]) != md5_of(src):
            die(f'images/{fn} の中身が元の画像と違います')
    for fn, (w, h) in img_sizes.items():
        if f'src="./images/{fn}"' in sect and f'width="{w}" height="{h}"' not in sect:
            die(f'images/{fn} の width・height が実物と違います')
    results.append('images/ の3枚があり、参照している画像 ' + str(len(refs)) + '件がすべてある。お風呂・トイレは元と同じ md5。width・height は実物どおり')
    return results


# ============================================================
# 本体
# ============================================================
def main():
    ap = argparse.ArgumentParser(description='静岡LPの見本（index.html）を作る')
    ap.add_argument('--live', help='本番を curl で取った html。渡すと source/live_stripped.html を作り直す')
    ap.add_argument('--lp-body', default=LP_BODY_PATH, help='プラグインの本文（ふだんは Vault の正本）')
    ap.add_argument('--genkou', default=GENKOU_PATH, help='原稿の md（ふだんは Vault の正本）')
    args = ap.parse_args()

    # images/ の中の一時ファイル（検査が全部通ったら本物と置き換える。止まったときは消す）
    staged = {}
    try:
        build(args, staged)
    finally:
        for tmp in staged.values():
            if os.path.exists(tmp):
                os.remove(tmp)


def build(args, staged):
    """組み立てて検査し、全部通ったときだけ書き出す。
    書き出すもの（source/live_stripped.html・images/ のお風呂とトイレ・index.html）は、検査に落ちたら前のまま残る"""
    body = get_body(args.lp_body)

    # 1) 本番の写しから計測を外す（--live のときだけ。ふだんは source/live_stripped.html を使う）
    #    --live のときも、ファイルに書くのは検査が全部通ってから
    if args.live:
        live_stripped, ns, nn = strip_live(read_text(args.live), body)
    else:
        live_stripped = read_text(LIVE_STRIPPED_PATH)
    for w in TRACKING_WORDS + ['<noscript']:
        if w.lower() in live_stripped.lower():
            die(f'live_stripped.html に計測の「{w}」が残っています')
    count_once(live_stripped, body, 'live_stripped.html の中の、プラグインの本文')
    for s in (ROBOTS_NEW, TITLE_NEW, BANNER.strip(), SECTION_COMMENT, CSS_COMMENT):
        if s in live_stripped:
            die(f'live_stripped.html に、見本で足すはずの文字がもうあります：{s[:40]}')

    # 2) 原稿を読む
    md = read_text(args.genkou)
    sec, places = parse_genkou(md)

    # 3) 画像：お風呂・トイレは images/ の中の一時ファイルに写す（本物の置き換えは検査のあと）
    #    エアコンは make_ba_aircon.py が作った images/aircon_ba.jpg を使う
    os.makedirs(IMAGES_DIR, exist_ok=True)
    img_files = {'aircon_ba.jpg': os.path.join(IMAGES_DIR, 'aircon_ba.jpg')}
    for fn, src in COPY_IMAGES.items():
        if not os.path.isfile(src):
            die('元の画像がありません：' + src)
        tmp = os.path.join(IMAGES_DIR, f'.{fn}.staging-{os.getpid()}')
        staged[fn] = tmp
        shutil.copyfile(src, tmp)
        img_files[fn] = tmp
    img_sizes = {}
    for fn in ['aircon_ba.jpg', 'bath_ba.jpg', 'toilet_ba.jpg']:
        if not os.path.isfile(img_files[fn]):
            die(f'images/{fn} がありません（エアコンは先に python3 -I scripts/make_ba_aircon.py）')
        img_sizes[fn] = jpeg_size(img_files[fn])

    # 4) 新しい節を組み、本文の目印の前に差し込む。CSS は本文の <style> の最後に足す
    section_html = build_section(sec, places, img_sizes)
    count_once(body, MARKER, '本文の中の「そのお悩みにこうお答えします」の目印')
    head, tail = body.split(MARKER)
    if not head.rstrip().endswith('</section>'):
        die('目印の直前が </section> ではありません')
    if 'ありませんか？' not in head[head.rindex('<section'):]:
        die('目印の直前の節が「こんなお悩みはありませんか？」ではありません')
    new_body = head + section_html + '\n\n  ' + MARKER + tail
    css_add = CSS_COMMENT + '\n' + CSS_RULES + '\n'
    count_once(new_body, '</style>', '本文の中の </style>')
    new_body = new_body.replace('</style>', css_add + '</style>')
    for e in OUTSIDE_EDITS:
        new_body = apply_outside_edit(new_body, e)

    # 5) ページ全体：本文の差し替え・題名・robots・確認用の帯
    page = live_stripped.replace(body, new_body)
    count_once(page, TITLE_OLD, '<title>')
    page = page.replace(TITLE_OLD, TITLE_NEW)
    count_once(page, ROBOTS_OLD, "robots の meta（max-image-preview:large）")
    page = page.replace(ROBOTS_OLD, ROBOTS_NEW)
    if len(re.findall(r'<body\b', page)) != 1:
        die('<body が1つではありません')
    page = re.sub(r'(<body\b[^>]*>)', lambda m: m.group(1) + BANNER, page, count=1)

    # 6) 止める条件（書き出す最終の文字列と、置き換える前の画像に掛ける）
    results = check_all(page, live_stripped, body, md, sec, places, section_html, css_add, img_sizes, img_files)

    # 7) 全部通った → ここで初めて書き出す（live_stripped → 画像 → index.html の順）
    if args.live:
        write_text_atomic(LIVE_STRIPPED_PATH, live_stripped)
        print(f'source/live_stripped.html を作り直した：script {ns}件・noscript {nn}件・dns-prefetch 1件を外した')
    for fn, tmp in list(staged.items()):
        os.replace(tmp, os.path.join(IMAGES_DIR, fn))
        del staged[fn]
    write_text_atomic(OUT_PATH, page)
    if read_text(OUT_PATH) != page:
        die('書き出した index.html を読み直すと中身が違います')
    for r in results:
        print('通った：' + r)
    print(f'書き出し：{OUT_PATH}（{len(page):,}文字）')

if __name__ == '__main__':
    main()
