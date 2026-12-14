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

見本は「新しい節」のほかにも本番との違いを持つ（1画面目の金額・実績の節を消す・「料金はこちら」のボタン・
料金の節の新しい料金とパックなど）。
lp-body.php は本番の正本なので書き換えず、違いはすべて下の OUTSIDE_EDITS（節の外の直し）の一覧に持つ。
1画面目の 9,900円（税込）〜 はトイレの 9,900円と同じ。料金の節とブロックの金額は 2026-12-13 の本人の決定。
パック（キッチン＋レンジフードパック・浴室＋キッチン＋レンジフードパック。2026-12-15 に名前の「換気扇」を「レンジフード」に）は 2026-12-13 夜の本人の決定と 2026-12-14 に本人がOKした文案
（パックの額 ＝ 単品の合計〔キッチンは単身サイズ〕− 2か所 2,500円・3か所 4,000円。止める条件(3a)で料金の節の金額から計算し直す）。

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
LP_BODY_PATH = VAULT_HC + '/静岡/ouchi-pikatto-shizuoka-lp/templates/lp-body.php'   # プラグインの本文（正本・今の本番）
# 2026-12-15 本番を 1.1.16 にしたので、見本の元は 1.1.15 の本文（戻し用 zip の中）にする。
# 正本の lp-body.php は 1.1.16（この道具の直しを掛けたあと）なので、元にすると直しが二重になって止まる。
# 「zip の場所!zip の中の名前」の形で渡すと zip の中を読む。指紋の頭16文字が違えば止める
LP_BODY_BASE = VAULT_HC + '/静岡/ouchi-pikatto-shizuoka-lp_1.1.15_戻し用.zip!ouchi-pikatto-shizuoka-lp/templates/lp-body.php'
LP_BODY_BASE_HEAD = '945e76cb1e985b85'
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
# 新しい節のブロックには電話・フォームのボタンを置かない（2026-12-15 本人の指示で外した）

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
# 「料金はこちら」のボタン（2026-12-15 本人の選択）：1画面目の10％オフの枠の下と、場所の節の最後（5つのブロックの後ろの注の下）の2つ。
# 申し込みの帯には置かない（本人「問い合わせをもらうための場所なので、料金を押してしまう可能性が高くなる」）
def ryokin_btn(mod):
    return f'<p class="szlp-basho-ryokin szlp-basho-ryokin--{mod}"><a class="szlp-basho-ryokin-btn" href="#{RYOKIN_ID}">料金はこちら</a></p>'
HERO_OFFER_END = ('<strong>全メニュー<span class="szlp-nowrap">10％オフ</span></strong></p>\n'
                  '      </div>\n'
                  '      <ul class="szlp-promises">')

# 料金の節の行（2026-12-13 本人の決定・本人がOKした文案）。旧は lp-body.php の行そのまま（1文字でも違えば件数が0になって止まる）
PRICE_LI = '        <li>'   # 料金の節の行の頭（字下げ8つ）
PRICE_BATH_OLD = ('<li><div class="szlp-price__name szlp-kw">浴室<wbr>クリーニング</div><div class="szlp-price__yen">25,300円〜（税込）</div>'
                  '<div class="szlp-price__desc">しつこい黒カビ・水垢を徹底的にキレイに。排水溝もきれいにします。</div></li>')
PRICE_BATH_NEW = ('<li><div class="szlp-price__name szlp-kw">浴室<wbr>クリーニング</div><div class="szlp-price__yen">16,800円〜（税込）</div>'
                  '<div class="szlp-price__desc">しつこい黒カビ・水垢を徹底的にキレイに。排水溝もきれいにします。'
                  '<br><small class="szlp-price__small">※ 浴室の換気扇と乾燥暖房機は表面のホコリを取ります。</small></div></li>\n'
                  + PRICE_LI +
                  # 浴室の換気扇の中はオプション。決まった額なので「〜」を付けない（講座の決まり A18）
                  '<div class="szlp-price__name szlp-kw">浴室の<wbr>換気扇の中<wbr><span class="szlp-nowrap">（オプション）</span></div>'
                  # 2026-12-15 本人「※ 乾燥暖房機の中はお受けしていません。→削除」：名前と料金だけの行
                  '<div class="szlp-price__yen">6,500円（税込）</div></li>')
PRICE_KITCHEN_OLD = ('<li><div class="szlp-price__name szlp-kw">キッチン<wbr>クリーニング</div><div class="szlp-price__yen">25,300円〜（税込）</div>'
                     '<div class="szlp-price__desc">シンク・蛇口の水アカなどの頑固な汚れやコンロの焦付きも丁寧にクリーニング。<br>料理が楽しくなる清潔空間へ。<br>'
                     '<small class="szlp-price__small">※ キッチンクリーニングの内容はキッチン台・シンク・コンロ・魚焼きグリルです。</small></div></li>')
# キッチンの3行に同じ説明文（※を付けない・小さい注の形にしない）。※の注は「対面やL型」の行にだけ付ける
KITCHEN_DESC = ('シンク・蛇口の水アカなどの頑固な汚れやコンロの焦付きも丁寧にクリーニング。<br>料理が楽しくなる清潔空間へ。<br>'
                'キッチンクリーニングの内容はキッチン台・シンク・コンロです。')
# 2026-12-15 本人「同じ説明が3か所はちょっと煩わしい」「キッチンクリーニングの真下に書けないかな」：
# 見出しの行「キッチンクリーニング」のすぐ下に説明を1回だけ書き、その下に3つのサイズの行（名前と料金）を少し字下げして並べる。
# ※の注（台の横幅で決める など）は「対面やL型」の行のまま
PRICE_GROUP_CLS = 'szlp-basho-price-group'
PRICE_SIZE_CLS = 'szlp-basho-price-size'
PRICE_SIZE_LAST_CLS = 'szlp-basho-price-size szlp-basho-price-size--last'
def kitchen_size_li(cls, name_html, yen, desc=''):
    return (f'<li class="{cls}"><div class="szlp-price__name szlp-kw">{name_html}</div>'
            f'<div class="szlp-price__yen">{yen}</div>' + (f'<div class="szlp-price__desc">{desc}</div>' if desc else '') + '</li>')
PRICE_KITCHEN_NEW = (
    f'<li class="{PRICE_GROUP_CLS}"><div class="szlp-price__name szlp-kw">キッチン<wbr>クリーニング</div>'
    '<div class="szlp-price__desc">' + KITCHEN_DESC + '</div></li>\n'
    # 段の名前の括弧は、スマホ幅では1行に入らないので、括弧の中にも折れてよい所（wbr）を置く。「〜」は行の頭に来ないよう「（1.5m超〜」のあとで折る
    + PRICE_LI[:-len('<li>')] + kitchen_size_li(PRICE_SIZE_CLS,
        '<span class="szlp-nowrap">単身サイズ</span><wbr><span class="szlp-nowrap">（横幅</span><wbr><span class="szlp-nowrap">1.5mまで）</span>',
        '12,500円〜（税込）') + '\n'
    + PRICE_LI[:-len('<li>')] + kitchen_size_li(PRICE_SIZE_CLS,
        '<span class="szlp-nowrap">標準サイズ</span><wbr><span class="szlp-nowrap">（1.5m超〜</span><wbr><span class="szlp-nowrap">3mまで）</span>',
        '16,500円〜（税込）') + '\n'
    + PRICE_LI[:-len('<li>')] + kitchen_size_li(PRICE_SIZE_LAST_CLS,
        '<span class="szlp-nowrap">対面やL型</span><wbr><span class="szlp-nowrap">（3m超）</span>',
        '21,500円〜（税込）',
        '<small class="szlp-price__small">※ 形は問わず台の横幅で決めます。L型・コの字・2列は台の長さを全部足します。'
        'ご予約の時に横幅か写真で確かめます。段が変わるときは作業の前にお伝えします。</small>'))
# パック（2026-12-13 夜 本人の決定・2026-12-14 本人がOKした文案）。見出し「パックプランで<wbr>さらにお得」と表は本番のまま残し、
# 表の2行だけを置き換える。行の形は本番のパックの行と同じ（名前 → 説明 → 料金の順の div）。
# 旧は lp-body.php の行そのまま（1文字でも違えば件数が0になって止まる）。見出しと表の頭・表の終わりを旧と新の両方に含めて、ちょうど1件に当てる
PRICE_PACK_HEAD = ('      <h3 class="szlp-price-sub">パックプランで<wbr>さらにお得</h3>\n'
                   '      <ul class="szlp-price">\n')
PRICE_PACK_OLD = (
    PRICE_PACK_HEAD
    + PRICE_LI + '<div class="szlp-price__name szlp-kw"><span class="szlp-nowrap">浴室＋</span><wbr><span class="szlp-nowrap">トイレパック</span></div>'
    '<div class="szlp-price__desc">浴室とトイレの水回りを掃除できるお得なパック</div><div class="szlp-price__yen">35,800円〜（税込）</div></li>\n'
    + PRICE_LI + '<div class="szlp-price__name szlp-kw"><span class="szlp-nowrap">浴室＋</span><wbr><span class="szlp-nowrap">キッチン＋</span><wbr>'
    '<span class="szlp-nowrap">換気扇パック</span></div><div class="szlp-price__desc">浴室、キッチン周り、換気扇をまとめて掃除できるお得なパック</div>'
    '<div class="szlp-price__yen">59,600円〜（税込）</div></li>\n'
    '      </ul>\n')
# 2つのパックの説明の後ろに付ける小さい注（本番と同じ <br><small class="szlp-price__small">…</small> の形）
PACK_NOTE = '<br><small class="szlp-price__small">※ キッチンは単身サイズの料金です。標準サイズは＋4,000円・対面やL型は＋9,000円です。</small>'
PRICE_PACK_NEW = (
    PRICE_PACK_HEAD
    # キッチン＋レンジフードパック（新しく作る。2026-12-15 本人の選択で「換気扇」→「レンジフード」。浴室の換気扇と取り違えないように）
    + PRICE_LI + '<div class="szlp-price__name szlp-kw"><span class="szlp-nowrap">キッチン＋</span><wbr><span class="szlp-nowrap">レンジフード</span><wbr><span class="szlp-nowrap">パック</span></div>'
    '<div class="szlp-price__desc">1か所ずつ頼むより2,500円お得です。' + PACK_NOTE + '</div><div class="szlp-price__yen">24,900円〜（税込）</div></li>\n'
    # 浴室＋キッチン＋レンジフードパック（2026-12-15 本人の選択で名前の「換気扇」を「レンジフード」に）
    + PRICE_LI + '<div class="szlp-price__name szlp-kw"><span class="szlp-nowrap">浴室＋</span><wbr><span class="szlp-nowrap">キッチン＋</span><wbr><span class="szlp-nowrap">レンジフード</span><wbr><span class="szlp-nowrap">パック</span></div>'
    '<div class="szlp-price__desc">1か所ずつ頼むより4,000円お得です。' + PACK_NOTE + '</div><div class="szlp-price__yen">40,200円〜（税込）</div></li>\n'
    '      </ul>\n')

OUTSIDE_EDITS = [
    # 1画面目の金額（本人の指示）。9,900円はトイレの金額（2026-12-13 に料金の節とブロックのトイレも 9,900円にした）
    ('rep', '1画面目の金額を 9,900円に',
     '<span class="szlp-hero__yen szlp-nowrap">13,000円（税込）〜</span>',
     '<span class="szlp-hero__yen szlp-nowrap">9,900円（税込）〜</span>', 1),
    # 本人「実績は削除して」
    ('drop', '「当店の実績」の節を消す', '<!-- 当店の実績 -->', '<!-- 7. 申し込み -->'),
    # 「料金はこちら」の飛び先
    ('rep', '料金の節に飛び先の id を付ける',
     '<!-- 11. 料金 -->\n  <section class="szlp-section">',
     f'<!-- 11. 料金 -->\n  <section class="szlp-section" id="{RYOKIN_ID}">', 1),
    # 1画面目の10％オフの枠のすぐ下に、控えめな「料金はこちら」のボタン（2026-12-15 本人の選択。前は1画面目のすぐ下の申し込みの帯にあったが、
    # 本人「申し込みの帯は問い合わせをもらうための場所」なので帯からは外した）
    ('rep', '1画面目の10％オフの枠のすぐ下に「料金はこちら」のボタンを足す',
     HERO_OFFER_END,
     HERO_OFFER_END.replace('</p>\n      </div>', '</p>\n        ' + ryokin_btn('hero') + '\n      </div>'), 1),
    # 本人の選択（2026-12-11）：流れは「こんなお悩み → 気になる場所 → お任せいただくと」にする（講座の型の 共感→解決方法の提示→ベネフィット）。
    # 「そのお悩みにこうお答えします」は解決方法の提示が2回目になるので消す
    ('drop', '「そのお悩みにこうお答えします」の節を消す',
     '<!-- 3. そのお悩みにこうお答えします -->', '<!-- 4. お任せいただくとこうなります'),
    # 本人の選択（2026-12-11）：メニューは新しい節と重なるので消す。メニューにしか無かった窓・サッシ・網戸とベランダは料金の節の注に足す
    ('drop', 'メニューの節を消す', '<!-- 8. メニュー -->', '<!-- 9. 先にお伝えしていること -->'),
    ('rep', '料金の節の注に窓・サッシ・網戸とベランダを足す',
     '<p class="szlp-note">その他気になる箇所の清掃や引越し後、退去前のお家のクリーニングも賜りますのでご相談ください</p>',
     '<p class="szlp-note">窓・サッシ・網戸やベランダなどその他気になる箇所の清掃や引越し後、退去前のお家のクリーニングも賜りますのでご相談ください</p>', 1),
    # 料金の節の金額（2026-12-13 本人の決定・すべて税込）。文は本人がOKした文案のとおり。
    # 並び：浴室 → 浴室の換気扇の中（オプション）→ キッチン3行 → 換気扇・レンジフード → トイレ → エアコン
    # 表の書き方は本番の料金の節のまま「円〜（税込）」。ブロックの金額は原稿の囲みから作る（「円（税込）〜」）
    ('rep', '料金の節の浴室を 16,800円にし、表面のホコリの注と「浴室の換気扇の中（オプション）」の行を足す',
     PRICE_BATH_OLD, PRICE_BATH_NEW, 1),
    ('rep', '料金の節のキッチンを台の横幅の3段にする（魚焼きグリルと※を外す。※の注は「対面やL型」の行だけ）',
     PRICE_KITCHEN_OLD, PRICE_KITCHEN_NEW, 1),
    ('rep', '料金の節の換気扇・レンジフードを 14,900円に',
     '換気扇・<wbr>レンジフード<wbr>クリーニング</div><div class="szlp-price__yen">13,000円〜（税込）</div>',
     '換気扇・<wbr>レンジフード<wbr>クリーニング</div><div class="szlp-price__yen">14,900円〜（税込）</div>', 1),
    ('rep', '料金の節のトイレを 9,900円に',
     'トイレ<wbr>クリーニング</div><div class="szlp-price__yen">13,000円〜（税込）</div>',
     'トイレ<wbr>クリーニング</div><div class="szlp-price__yen">9,900円〜（税込）</div>', 1),
    ('rep', '料金の節のエアコンを 12,500円に',
     '<span class="szlp-nowrap">（1台）</span></div><div class="szlp-price__yen">13,200円〜（税込）</div>',
     '<span class="szlp-nowrap">（1台）</span></div><div class="szlp-price__yen">12,500円〜（税込）</div>', 1),
    # パック（2026-12-13 夜 本人の決定・2026-12-14 本人がOKした文案）。見出しと表は本番のまま残し、表の2行を置き換える。
    # 並び：キッチン＋レンジフードパック → 浴室＋キッチン＋レンジフードパック。浴室＋トイレパック（35,800円）の行と本番の2つの説明は出さない
    ('rep', 'パックの表の2行を キッチン＋レンジフードパック 24,900円〜・浴室＋キッチン＋レンジフードパック 40,200円〜 にする',
     PRICE_PACK_OLD, PRICE_PACK_NEW, 1),
    # 2026-12-15 本人「静岡県全域対応！あなたの街にも伺います。→静岡県全域対応！/あなたの街にも伺います。」
    ('rep', '対応エリアの見出しを「静岡県全域対応！」のあとで改行する',
     '<h2 class="szlp-title">静岡県全域対応！<wbr>あなたの街にも<wbr>伺います。</h2>',
     '<h2 class="szlp-title">静岡県全域対応！<br>あなたの街にも<wbr>伺います。</h2>', 1),
    # 2026-12-15 本人「ご依頼の流れのお問い合わせの、フォームの文字と電話番号はリンク（青い文字）に」。
    # フォームは電話番号と並ぶ所の1つだけ（本人の選択）。行き先は申し込みの帯のボタンと同じ
    ('rep', 'ご依頼の流れのお問い合わせの電話番号と「フォーム」を青い文字のリンクにする',
     '<br>電話 <span class="szlp-nowrap">090-2162-6510</span>（9:00〜17:00・年中無休）／フォームは24時間受け付けています。',
     '<br>電話 <a class="szlp-basho-link" href="tel:090-2162-6510"><span class="szlp-nowrap">090-2162-6510</span></a>'
     '（9:00〜17:00・年中無休）／<a class="szlp-basho-link" href="https://shizuoka-ouchi-pikatto.com/contact">フォーム</a>は24時間受け付けています。', 1),
    # 2026-12-15 本人の決定（選択形式）と本人がOKした文案。本番に入れる前に、Codex が見つけた前からの文3つと10％オフの期限を直す
    # 10％オフの期限を外す（「今月末まで」を毎月続ける有利誤認のおそれを無くす）：1画面目の赤い枠1・申し込みの帯4。
    ('rep', '10％オフの期限を外す（「今月末まで初回限定」→「初回のご依頼限定」）',
     '今月末まで初回限定</span>', '初回のご依頼限定</span>', 5),
    # 1画面目の3つの約束の2つ目：言い切りをやめ、お風呂のブロックと同じ中身にする
    ('rep', '1画面目の「どんな油汚れや黒カビも一網打尽」を「落としきれない汚れは作業の前にお伝えします」に',
     '<li>どんな<wbr>油汚れや<wbr>黒カビも<br class="szlp-br-sp"><wbr>一網打尽</li>',
     '<li>落としきれない<wbr>汚れは<br class="szlp-br-sp"><wbr>作業の前に<wbr>お伝えします</li>', 1),
    # 料金の節の換気扇：根拠のない「換気効率が復活します」を外し、作業の中身（羽根も外して洗う＝2026-12-13 の記録）にする
    ('rep', '料金の節の換気扇の説明から「換気効率が復活します」を外す',
     '<div class="szlp-price__desc">換気扇の油汚れやホコリを取り除き換気効率が復活します。</div>',
     '<div class="szlp-price__desc">換気扇の油汚れやホコリを取り除きます。羽根も外して洗います。</div>', 1),
]

# 原稿の形（見込み）
SECTION_HEADING = '節の見出しと頭の一言'
PLACES = ['キッチン', 'トイレ', 'お風呂', '換気扇', 'エアコン']      # 原稿の「## 1. キッチン」〜「## 5. エアコン」（2026-12-15 本人「エアコンは1番下に」）
SECTION_LABELS = ['節の見出し', '節の頭の一言', '5つのブロックの後ろの注']
BLOCK_LABELS = ['見出し', 'チェック', 'そのままにすると', 'おうちピカっと 静岡では', '料金', 'ボタンの上の一言']
SUB_LABELS = ['そのままにすると', 'おうちピカっと 静岡では']        # LPでも小見出しとして見せるラベル

# 場所ごとの決まり（飛び先の id・写真・写真の alt）
PLACE_INFO = {
    'エアコン': dict(id='aircon', img='aircon_ba.jpg', alt='エアコンの吹き出し口の清掃前と清掃後'),
    'キッチン': dict(id='kitchen', img=None, alt=None),
    'トイレ': dict(id='toilet', img='toilet_ba.jpg', alt='トイレの便器の清掃前と清掃後'),
    'お風呂': dict(id='bath', img='bath_ba.jpg', alt='浴槽の清掃前と清掃後'),
    '換気扇': dict(id='kankisen', img=None, alt=None),
}
# 各場所の料金の1行目の金額（2026-12-13 本人の決定。原稿・料金の節の両方とこれが同じであること）
EXPECTED_YEN = ['12,500円', '9,900円', '16,800円', '14,900円', '12,500円']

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
.szlp .szlp-basho-card__lead { margin: 20px 0 0; color: var(--szlp-head); font-weight: 700; text-align: center; }
.szlp .szlp-basho__note { margin: 24px 0 0; color: #666; font-size: .85rem; line-height: 1.7; }
.szlp .szlp-basho__lead p, .szlp .szlp-basho-card__text p, .szlp .szlp-basho__note { text-wrap: pretty; }
.szlp .szlp-basho-card__checks > li, .szlp .szlp-basho-card__lead { text-wrap: balance; }
/* 1画面目のすぐ下の申し込みの帯の、料金の節へ飛ぶボタン（フォーム・電話より目立たない白地の小さなボタン。下向きの印は線で描く） */
.szlp .szlp-basho-ryokin { margin: 18px 0 0; text-align: center; }
.szlp .szlp-basho-ryokin--hero { margin: 14px 0 0; }
.szlp .szlp-basho-ryokin--end { margin: 32px 0 0; }
.szlp .szlp-basho-ryokin-btn { display: inline-flex; align-items: center; gap: 10px; min-height: 44px; padding: 8px 22px 8px 26px; border: 2px solid #1565c0; border-radius: 999px; background: #fff; color: #1565c0; font-size: .95rem; font-weight: 700; line-height: 1.3; text-decoration: none; }
.szlp .szlp-basho-ryokin-btn::after { content: ""; width: 7px; height: 7px; margin-top: -4px; border-right: 2px solid currentColor; border-bottom: 2px solid currentColor; transform: rotate(45deg); }
.szlp .szlp-basho-ryokin-btn:hover { background: #e3f2fd; color: #1565c0; text-decoration: none; }
/* 飛んだ先（料金の節。新しい節より後ろにある兄弟の節）の見出しが画面の端に付かないように */
.szlp .szlp-basho ~ #szlp-ryokin { scroll-margin-top: 16px; }
/* 料金の節のキッチン（2026-12-15）：見出しの行と3つのサイズの行をひとまとまりに見せる。サイズの行は字下げし、間の線を点線に */
.szlp .szlp-basho ~ #szlp-ryokin .szlp-price > li.szlp-basho-price-group { padding-bottom: 6px; border-bottom: 0; }
.szlp .szlp-basho ~ #szlp-ryokin .szlp-price > li.szlp-basho-price-size { padding-top: 10px; padding-bottom: 10px; padding-left: 36px; border-bottom: 1px dashed var(--szlp-line); }
.szlp .szlp-basho ~ #szlp-ryokin .szlp-price > li.szlp-basho-price-size--last { padding-bottom: 16px; border-bottom: 1px solid var(--szlp-line); }
.szlp .szlp-basho ~ #szlp-ryokin .szlp-price > li.szlp-basho-price-size .szlp-price__name { font-weight: 600; }
/* ご依頼の流れの電話番号とフォームの文字（2026-12-15）：青い文字のリンク */
.szlp .szlp-basho-link, .szlp .szlp-basho-link:visited { color: #1565c0; font-weight: 700; text-decoration: underline; text-underline-offset: 3px; }
/* パソコン幅（901px〜）の1画面目は文と10％オフの枠が左寄せなので、ボタンも左寄せにして枠の左端にそろえる */
@media (min-width: 901px) {
  .szlp .szlp-basho-ryokin--hero { text-align: left; }
}
@media (max-width: 640px) {
  /* スマホ幅ではサイズの名前が料金と横に並ぶと3行に折れるので、名前の下に料金を置く */
  .szlp .szlp-basho ~ #szlp-ryokin .szlp-price > li.szlp-basho-price-size { grid-template-columns: minmax(0, 1fr); grid-template-areas: "name" "yen" "desc"; row-gap: 2px; padding-left: 22px; }
  .szlp .szlp-basho ~ #szlp-ryokin .szlp-price > li.szlp-basho-price-size .szlp-price__yen { text-align: left; }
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
    if '.zip!' in path:
        import io, zipfile
        zpath, member = path.split('!', 1)
        if not os.path.isfile(zpath):
            die('ファイルがありません：' + zpath)
        with zipfile.ZipFile(zpath) as z:
            if member not in z.namelist():
                die(f'zip の中に {member} がありません：{zpath}')
            data = z.read(member)
        if path == LP_BODY_BASE and not hashlib.sha256(data).hexdigest().startswith(LP_BODY_BASE_HEAD):
            die('1.1.15 の本文（戻し用 zip の中）の指紋が見込みと違います')
        return io.TextIOWrapper(io.BytesIO(data), encoding='utf-8', newline='').read()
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
    return get_body_from_text(read_text(lp_body_path))


def get_body_from_text(php):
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
        # キッチンは台の横幅の3段で3行（場所ごとの行の数は、止める条件(3)で見込みの表と1行ずつ比べる）
        if not 1 <= len(d['料金']) <= 3:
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
        # 電話・フォームのボタンは置かない（2026-12-15 本人「各料金の下のボタンはちょっと鬱陶しいので全部外して」）。
        # 一言（原稿のラベル名は「ボタンの上の一言」のまま）は残す。問い合わせは画面下の固定ボタンと申し込みの帯で受ける
        c.append('</article>')
        out.extend(i3 + x for x in c)
    out.append(i2 + '</div>')
    out.append(i2 + f'<p class="szlp-basho__note">{esc(sec["5つのブロックの後ろの注"][0])}</p>')
    out.append(i2 + ryokin_btn('end'))   # 2026-12-15 本人の選択：場所を読み終えた所から料金の節へ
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


def count_yen(text, amount):
    """金額を数える。前が数字かカンマの所は数えない
    （「16,500円」の中の「6,500円」や「12,500円」の中の「2,500円」を数えないため）"""
    return len(re.findall(r'(?<![0-9,])' + re.escape(amount), text))


def yen_amount(s, what):
    """「12,500円（税込）〜」などの頭の金額（「12,500円」）を取り出す"""
    m = re.match(r'[0-9]{1,3}(?:,[0-9]{3})*円', s)
    if not m:
        die(f'{what}の金額が読めません：{s}')
    return m.group(0)


def price_section(page, what):
    """料金の節（<!-- 11. 料金 --> から <!-- 12. の前まで）を取り出す"""
    count_once(page, '<!-- 11. 料金 -->', f'{what}の料金の節の目印')
    p0 = page.index('<!-- 11. 料金 -->')
    return page[p0:page.index('<!-- 12.', p0)]


# 欄の中身は、隣の欄の div に入り込まない（2026-12-15 名前と料金だけの行を足したので、1つの行が2つの形に当てはまらないようにする）
_PRICE_IN = r'(?:(?!</?div\b).)*?'
PRICE_NAME_RE = r'<div class="szlp-price__name szlp-kw">(?P<name>' + _PRICE_IN + r')</div>'
PRICE_YEN_RE = r'<div class="szlp-price__yen">(?P<yen>' + _PRICE_IN + r')</div>'
PRICE_DESC_RE = r'<div class="szlp-price__desc">(?P<desc>' + _PRICE_IN + r')</div>'
# 料金の表の行の並びは4つだけ読む：単品の行（名前 → 料金 → 説明）・本番のパックの行（名前 → 説明 → 料金）・名前と料金だけ・名前と説明だけ
PRICE_ORDERS = {'名前→料金→説明': PRICE_NAME_RE + PRICE_YEN_RE + PRICE_DESC_RE,
                '名前→説明→料金': PRICE_NAME_RE + PRICE_DESC_RE + PRICE_YEN_RE,
                # 2026-12-15：キッチンのサイズの行・浴室の換気扇の中（名前と料金だけ）と、キッチンの見出しの行（名前と説明だけ）
                '名前→料金': PRICE_NAME_RE + PRICE_YEN_RE,
                '名前→説明': PRICE_NAME_RE + PRICE_DESC_RE}


def price_rows(ul_html):
    """料金の表の行を読む。返すもの：行ごとの dict
      names（名前の画面の行[…]）・yen（金額の画面の文字）・desc（説明の画面の行[…]）・order（並び）・
      name_html・desc_html（名前と説明の生の HTML）
    説明の中の <small class="szlp-price__small"> の小さい注は、頭に「small:」を付けてふつうの文と分ける"""
    rows = []
    for cls, li in re.findall(r'<li(?: class="([^"]*)")?>(.*?)</li>', ul_html, flags=re.S):
        hits = [(order, m) for order, pat in PRICE_ORDERS.items() for m in [re.fullmatch(pat, li, flags=re.S)] if m]
        if len(hits) != 1:
            die(f'料金の節の行の形が見込みと違います：{li[:80]}')
        order, m = hits[0]
        g = m.groupdict()
        raw_desc, raw_yen = g.get('desc') or '', g.get('yen') or ''
        desc = re.sub(r'<small class="szlp-price__small">(.*?)</small>', lambda s: '<p>small:' + s.group(1) + '</p>',
                      raw_desc, flags=re.S)
        if '<small' in desc or 'small:' in raw_desc:
            die(f'料金の節の説明の小さい注の形が見込みと違います：{raw_desc[:80]}')
        rows.append(dict(names=visible_lines(m.group('name')), yen=''.join(visible_lines(raw_yen)) if raw_yen else '',
                         desc=visible_lines(desc) if raw_desc else [], order=order, cls=cls or '',
                         name_html=m.group('name'), desc_html=raw_desc))
    return rows


def yen_int(s, what):
    """「24,900円〜（税込）」などの頭の金額を数にする（24900）"""
    return int(yen_amount(s, what)[:-1].replace(',', ''))


def check_all(page, live_stripped, md, sec, places, section_html, css_add, img_sizes, img_files):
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
    allowed = set(want) | set(SUB_LABELS) | {'料金はこちら'}
    if vis.count('料金はこちら') != 1:
        die(f'新しい節の「料金はこちら」が1つではありません：{vis.count("料金はこちら")}件')
    extra = [v for v in vis if v not in allowed]
    if extra:
        die(f'原稿に無い文字が新しい節に出ています：{extra}')
    alts = re.findall(r'<img [^>]*alt="([^"]*)"', sect)
    # 道具の中の PLACE_INFO と比べると自分で自分を照合することになるので、依頼文の3つをここに別に書いて比べる
    want_alts = ['トイレの便器の清掃前と清掃後', '浴槽の清掃前と清掃後', 'エアコンの吹き出し口の清掃前と清掃後']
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
    want_top = ['h2.szlp-title', 'div.szlp-basho__lead', 'div.szlp-basho__list', 'p.szlp-basho__note',
                'p.szlp-basho-ryokin.szlp-basho-ryokin--end']   # 最後は「料金はこちら」（2026-12-15）
    want_ids = ['szlp-basho-kitchen', 'szlp-basho-toilet', 'szlp-basho-bath', 'szlp-basho-kankisen', 'szlp-basho-aircon']
    want_names = ['キッチン', 'トイレ', 'お風呂', '換気扇', 'エアコン']   # 原稿の場所の並び（2026-12-15 エアコンを最後に）
    want_photo = {'szlp-basho-aircon': ('aircon_ba.jpg', 'エアコンの吹き出し口の清掃前と清掃後'),
                  'szlp-basho-toilet': ('toilet_ba.jpg', 'トイレの便器の清掃前と清掃後'),
                  'szlp-basho-bath': ('bath_ba.jpg', '浴槽の清掃前と清掃後')}
    # 写真のあるブロックは、1つ目の本文のすぐ後ろ（4つ目の後ろ）に「写真」が入る
    want_parts = ['見出し', 'チェック', '小見出し「そのままにすると」', '本文',
                  '小見出し「おうちピカっと 静岡では」', '本文', '料金', 'ボタンの上の一言']   # 電話・フォームのボタンは外した（2026-12-15）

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
    h2, lead, lst, note, rbtn = top
    if rbtn['text'].strip() != '料金はこちら' or len(rbtn['kids']) != 1 or rbtn['kids'][0]['tag'] != 'a':
        die(f'節の最後の「料金はこちら」が見込みと違います：{rbtn["text"].strip()}')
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
    results.append('5つのブロックの部品の並びが、見出し → チェック → 小見出し「そのままにすると」→ 本文 → [写真] → '
                   '小見出し「おうちピカっと 静岡では」→ 本文 → 料金 → ボタンの上の一言（電話・フォームのボタンは無し）。'
                   '写真はエアコン・トイレ・お風呂の3つだけ。部品の中身は原稿のその場所・そのラベルの行と同じ')

    # (2) 新しい節に入れてはいけない言葉が0（生の HTML・画面の文字・空白を詰めた文字・足した CSS のどれにも無い）
    flat = re.sub(r'\s+', '', ''.join(vis))
    for w in BANNED_WORDS:
        for where, text in (('HTML', sect), ('画面の文字', joined), ('空白を詰めた文字', flat), ('足した CSS', css_add)):
            if w in text:
                die(f'新しい節（{where}）に「{w}」があります')
    results.append(f'入れてはいけない言葉 {len(BANNED_WORDS)}語が、新しい節と足した CSS に0件')

    # (3) 料金：原稿の【料金】の行と、見本の料金の節（節の外の直しを掛けたあと＝書き出す文字列の料金の節）の行が、
    #     見込みの表と1行ずつ同じ。見込みは 2026-12-13 の本人の決定と本人がOKした文案から、ここに別に書く
    #     （節の外の直しの一覧の値とは比べない。比べると自分で自分を照合することになる）
    want_block_price = [
        ('キッチン', ['単身サイズ（横幅1.5mまで） 12,500円（税込）〜',
                    '標準サイズ（1.5m超〜3mまで） 16,500円（税込）〜',
                    '対面やL型（3m超） 21,500円（税込）〜']),
        ('トイレ', ['トイレクリーニング 9,900円（税込）〜']),
        ('お風呂', ['浴室クリーニング 16,800円（税込）〜', '浴室の換気扇の中（オプション） 6,500円（税込）']),
        ('換気扇', ['換気扇・レンジフードクリーニング 14,900円（税込）〜']),
        ('エアコン', ['エアコンクリーニング（1台） 12,500円（税込）〜']),   # 2026-12-15 エアコンを最後に
    ]
    got_block = [(nm, d['料金']) for nm, d in places]
    if got_block != want_block_price:
        die(f'原稿の【料金】の行が見込みと違います：{got_block}')
    kd = ['シンク・蛇口の水アカなどの頑固な汚れやコンロの焦付きも丁寧にクリーニング。',
          '料理が楽しくなる清潔空間へ。',
          'キッチンクリーニングの内容はキッチン台・シンク・コンロです。']
    # (名前の画面の行, 金額の画面の文字〔見出しの行は空〕, 説明の画面の行（「small:」は小さい注。None は本番の写しの同じ名前の行のまま）,
    #  原稿の料金の行（場所, 何行目。見出しの行は None）, 行の class, 行の形)
    G, S, SL = 'szlp-basho-price-group', 'szlp-basho-price-size', 'szlp-basho-price-size szlp-basho-price-size--last'
    want_rows = [
        (['浴室クリーニング'], '16,800円〜（税込）',
         ['しつこい黒カビ・水垢を徹底的にキレイに。排水溝もきれいにします。',
          'small:※ 浴室の換気扇と乾燥暖房機は表面のホコリを取ります。'], ('お風呂', 0), '', '名前→料金→説明'),
        # 2026-12-15 本人「※ 乾燥暖房機の中はお受けしていません。→削除」
        (['浴室の換気扇の中（オプション）'], '6,500円（税込）', [], ('お風呂', 1), '', '名前→料金'),
        # 2026-12-15 本人：説明は「キッチンクリーニング」の真下に1回だけ。サイズの行は名前と料金だけ（※の注は対面やL型だけ）
        (['キッチンクリーニング'], '', kd, None, G, '名前→説明'),
        (['単身サイズ（横幅1.5mまで）'], '12,500円〜（税込）', [], ('キッチン', 0), S, '名前→料金'),
        (['標準サイズ（1.5m超〜3mまで）'], '16,500円〜（税込）', [], ('キッチン', 1), S, '名前→料金'),
        (['対面やL型（3m超）'], '21,500円〜（税込）',
         ['small:※ 形は問わず台の横幅で決めます。L型・コの字・2列は台の長さを全部足します。'
          'ご予約の時に横幅か写真で確かめます。段が変わるときは作業の前にお伝えします。'], ('キッチン', 2), SL, '名前→料金→説明'),
        # 2026-12-15 本人がOKした文案（「換気効率が復活します」を外した）
        (['換気扇・レンジフードクリーニング'], '14,900円〜（税込）', ['換気扇の油汚れやホコリを取り除きます。羽根も外して洗います。'], ('換気扇', 0), '', '名前→料金→説明'),
        (['トイレクリーニング'], '9,900円〜（税込）', None, ('トイレ', 0), '', '名前→料金→説明'),
        (['エアコンクリーニング（1台）'], '12,500円〜（税込）', None, ('エアコン', 0), '', '名前→料金→説明'),
    ]
    psec = price_section(page, 'index.html')
    uls = re.findall(r'<ul class="szlp-price">(.*?)</ul>', psec, flags=re.S)
    if len(uls) != 2:
        die(f'料金の節の表が見込み2つ（単品とパック）・実際{len(uls)}つ')
    rows = price_rows(uls[0])
    live_psec = price_section(live_stripped, '本番の写し')
    live_uls = re.findall(r'<ul class="szlp-price">(.*?)</ul>', live_psec, flags=re.S)
    if len(live_uls) != 2:
        die(f'本番の写しの料金の節の表が見込み2つ（単品とパック）・実際{len(live_uls)}つ')
    live_desc = {tuple(r['names']): r['desc'] for r in price_rows(live_uls[0])}
    if [r['names'] for r in rows] != [w[0] for w in want_rows]:
        die(f'料金の節の行の並びが見込みと違います：{[r["names"] for r in rows]}')
    if [(r['order'], r['cls']) for r in rows] != [(w[5], w[4]) for w in want_rows]:
        die(f'料金の節の単品の行の形と class が見込みと違います：{[(r["order"], r["cls"]) for r in rows]}')
    block = dict(places)
    for r, (wn, wy, wd, pair, _, _) in zip(rows, want_rows):
        names, yen, desc = r['names'], r['yen'], r['desc']
        what = '／'.join(names)
        if yen != wy:
            die(f'料金の節「{what}」の金額が {yen}（見込み {wy}）')
        exp = wd if wd is not None else live_desc.get(tuple(wn))
        if exp is None:
            die(f'本番の写しの料金の節に「{what}」の行がありません')
        if desc != exp:
            die(f'料金の節「{what}」の説明が見込みと違います：{desc}（見込み {exp}）')
        if pair is None:
            continue
        place, k = pair
        # 原稿のその行と、金額と「〜」の有無が同じ（ブロックは「円（税込）〜」・料金の節は「円〜（税込）」の書き方）
        _, byen = split_price(block[place]['料金'][k], place)
        if yen_amount(byen, f'「{place}」の原稿の料金') != yen_amount(yen, f'料金の節「{what}」'):
            die(f'「{place}」の料金の{k + 1}行目 {byen} と、料金の節「{what}」の {yen} の金額が違います')
        if ('〜' in byen) != ('〜' in yen):
            die(f'「{place}」の料金の{k + 1}行目 {byen} と、料金の節「{what}」の {yen} で「〜」の有無が違います')
    pairs = sorted(w[3] for w in want_rows if w[3] is not None)
    if pairs != sorted((nm, i) for nm, d in places for i in range(len(d['料金']))) or len(set(pairs)) != len(pairs):
        die('原稿の料金の行と料金の節の行が1行ずつ組になっていません')
    # キッチンの説明は料金の節に1回だけ（2026-12-15）。※の注は「対面やL型」の行にだけある。乾燥暖房機の中の注・割引の前の一言は無い
    flat_psec = ''.join(visible_lines(psec))
    if any(flat_psec.count(x) != 1 for x in kd) or flat_psec.count('台の横幅で決めます') != 1:
        die('料金の節のキッチンの説明か※の注が1回ではありません')
    for w in ('乾燥暖房機の中はお受けしていません', '初回10％オフを引く前の料金です', 'szlp-basho-ryokin-note'):
        if w in page:
            die(f'消したはずの文が残っています：{w}')
    for s in ['<p class="szlp-note">窓・サッシ・網戸やベランダなどその他気になる箇所の清掃や引越し後、退去前のお家のクリーニングも賜りますのでご相談ください</p>',
              '<p class="szlp-price-attention">汚れの状態・作業範囲により料金が変わる場合があります。正式な金額は事前のお見積もりでご案内し、ご納得いただいてから作業します。</p>']:
        count_once(psec, s, '料金の節の注と注意書き')
    got = [yen_amount(split_price(d['料金'][0], nm)[1], f'「{nm}」の原稿の料金') for nm, d in places]
    if got != EXPECTED_YEN:
        die(f'各場所の料金の1行目の金額が見込みと違います：{got}')
    results.append('原稿の【料金】8行（キッチン3・トイレ1・お風呂2・換気扇1・エアコン1。1行目は ' + '・'.join(got) + '）が見込みどおりで、'
                   '料金の節（節の外の直しを掛けたあと）の単品の表の8行（浴室 → 浴室の換気扇の中 → キッチン3行 → 換気扇・レンジフード → トイレ → エアコン）と'
                   '1行ずつ金額と「〜」の有無が同じ。料金の節の名前・金額・説明も見込みどおり（換気扇は2026-12-15 の文案・トイレ・エアコンの説明は本番のまま）。'
                   'キッチンは見出しの行「キッチンクリーニング」に説明が1回だけで、その下に3つのサイズの行（※の注は「対面やL型」だけ）。'
                   '乾燥暖房機の中の注と割引の前の一言は無い。窓・サッシの注と注意書きは残っている')

    # (3p) パックの見出しと表（2026-12-13 夜 本人の決定・2026-12-14 本人がOKした文案）。
    #      見込みはここに別に書く（節の外の直しの一覧の値とは比べない）。見出しは本番の写しと比べる
    pack_note = 'small:※ キッチンは単身サイズの料金です。標準サイズは＋4,000円・対面やL型は＋9,000円です。'
    want_packs = [
        (['キッチン＋レンジフードパック'], '24,900円〜（税込）', ['1か所ずつ頼むより2,500円お得です。', pack_note]),
        (['浴室＋キッチン＋レンジフードパック'], '40,200円〜（税込）', ['1か所ずつ頼むより4,000円お得です。', pack_note]),
    ]
    want_h3 = '<h3 class="szlp-price-sub">パックプランで<wbr>さらにお得</h3>'
    h3_re = r'<h3\b[^>]*>.*?</h3>'
    if re.findall(h3_re, psec, flags=re.S) != [want_h3] or re.findall(h3_re, live_psec, flags=re.S) != [want_h3]:
        die(f'料金の節のパックの見出しが、本番のままの1つではありません：{re.findall(h3_re, psec, flags=re.S)}')
    # 料金の節の部品の並び：見出し「料金」→（2026-12-15 足した）割引の前の料金の一言 → 単品の表 → 窓・サッシ…の注
    #   → パックの見出し → パックの表 → 注意書き。本番の写しは一言の無い形
    sec_parts = re.findall(r'^      <(h2|ul|p|h3)\b[^>]*>', psec, flags=re.M)
    live_parts = re.findall(r'^      <(h2|ul|p|h3)\b[^>]*>', live_psec, flags=re.M)
    if sec_parts != ['h2', 'ul', 'p', 'h3', 'ul', 'p'] or live_parts != sec_parts:
        die(f'料金の節の部品の並びが見込みと違います：{sec_parts}（本番の写し {live_parts}）')
    packs = price_rows(uls[1])
    live_packs = price_rows(live_uls[1])
    got_packs = [(r['names'], r['yen'], r['desc']) for r in packs]
    if got_packs != want_packs:
        die(f'料金の節のパックの行が見込みと違います：{got_packs}')
    # 行の形は本番のパックの行と同じ（名前 → 説明 → 料金）
    if [r['order'] for r in packs] != ['名前→説明→料金'] * 2 or [r['order'] for r in live_packs] != ['名前→説明→料金'] * 2:
        die(f'パックの行の形が本番のパックの行（名前→説明→料金）と違います：{[r["order"] for r in packs]}')
    # 名前の HTML（2026-12-15 本人の選択で「換気扇」→「レンジフード」。「レンジフード」と「パック」の間で折れてよい）
    want_name0 = '<span class="szlp-nowrap">キッチン＋</span><wbr><span class="szlp-nowrap">レンジフード</span><wbr><span class="szlp-nowrap">パック</span>'
    want_name1 = '<span class="szlp-nowrap">浴室＋</span><wbr><span class="szlp-nowrap">キッチン＋</span><wbr><span class="szlp-nowrap">レンジフード</span><wbr><span class="szlp-nowrap">パック</span>'
    if packs[0]['name_html'] != want_name0 or packs[1]['name_html'] != want_name1:
        die(f'パックの名前の HTML が見込みと違います：{[r["name_html"] for r in packs]}')
    # 小さい注は、説明の文のすぐ後ろに <br><small class="szlp-price__small">…</small> の形で付く
    for r, (_, _, wd) in zip(packs, want_packs):
        want_desc_html = wd[0] + '<br><small class="szlp-price__small">' + wd[1][len('small:'):] + '</small>'
        if r['desc_html'] != want_desc_html:
            die(f'パック「{"".join(r["names"])}」の説明の HTML が見込みと違います：{r["desc_html"]}')
    # 足したパックの行の文にも、入れてはいけない言葉が無い（料金の節の本番の文は数えない）
    pack_text = re.sub(r'\s+', '', ''.join(''.join(r['names']) + r['yen'] + ''.join(r['desc']) for r in packs))
    for w in BANNED_WORDS:
        if w in pack_text:
            die(f'料金の節のパックの行に「{w}」があります')
    results.append('料金の節のパック：見出し「パックプランでさらにお得」は本番のまま1つで、単品の表 → 窓・サッシ…の注 → 見出し → パックの表 → 注意書き の順。'
                   'パックの表は キッチン＋レンジフードパック 24,900円〜（税込）→ 浴室＋キッチン＋レンジフードパック 40,200円〜（税込）の2行で、'
                   '名前・説明・小さい注・金額が見込みどおり。行の形は本番のパックの行と同じ（名前→説明→料金）。'
                   '名前の HTML は見込みどおり（「換気扇」でなく「レンジフード」）。入れてはいけない言葉は0')

    # (3a) パックの額・「◯円お得」・注の「＋◯円」を、料金の節の画面の金額から計算し直して確かめる。
    #      単品の額もパックの額も、料金の節の画面の文字から読む。引く額だけは本人の決定（2026-12-13 夜：2か所 2,500円・3か所 4,000円）としてここに書く
    decided_off = {2: 2500, 3: 4000}
    single = {tuple(r['names']): yen_int(r['yen'], '料金の節「' + '／'.join(r['names']) + '」') for r in rows if r['yen']}
    # パックの名前を「＋」で分けた1つずつを、料金の節の単品の行に当てる（キッチンは単身サイズ）
    part_row = {'浴室': ('浴室クリーニング',),
                'キッチン': ('単身サイズ（横幅1.5mまで）',),
                'レンジフード': ('換気扇・レンジフードクリーニング',)}
    pack_diff = {}
    calc = []
    for r in packs:
        name = ''.join(r['names'])
        parts = name[:-len('パック')].split('＋') if name.endswith('パック') else []
        if not parts or any(p not in part_row or part_row[p] not in single for p in parts) or len(set(parts)) != len(parts):
            die(f'パック「{name}」の中身が、料金の節の単品の行に当たりません')
        total = sum(single[part_row[p]] for p in parts)
        price = yen_int(r['yen'], f'パック「{name}」')
        off = decided_off.get(len(parts))
        if off is None or price != total - off:
            off_s = f'{off:,}円' if off is not None else f'（{len(parts)}か所の引く額は決まっていない）'
            die(f'パック「{name}」の額 {price:,}円 が、単品の合計 {total:,}円 − 引く額 {off_s} と合いません')
        if '〜' not in r['yen']:
            die(f'パック「{name}」の額に「〜」が付いていません（キッチンは単身サイズの額なので「〜」）：{r["yen"]}')
        said = re.fullmatch(r'1か所ずつ頼むより([0-9]{1,3}(?:,[0-9]{3})*円)お得です。', r['desc'][0])
        if not said or yen_int(said.group(1), f'パック「{name}」の説明') != total - price:
            die(f'パック「{name}」の説明の「◯円お得」が、単品の合計 {total:,}円 − パックの額 {price:,}円 と合いません：{r["desc"][0]}')
        pack_diff[frozenset(parts)] = total - price
        calc.append('＋'.join(f'{single[part_row[p]]:,}' for p in parts) + f'＝{total:,} − {total - price:,} ＝ {price:,}円')
    # 注の「＋◯円」＝料金の節のキッチンの段の差（標準 − 単身・対面やL型 − 単身）
    k1, k2, k3 = (single[(s,)] for s in
                  ('単身サイズ（横幅1.5mまで）', '標準サイズ（1.5m超〜3mまで）', '対面やL型（3m超）'))
    for r in packs:
        notes = [x for x in r['desc'] if x.startswith('small:')]
        m = re.fullmatch(r'small:※ キッチンは単身サイズの料金です。標準サイズは＋([0-9]{1,3}(?:,[0-9]{3})*円)'
                         r'・対面やL型は＋([0-9]{1,3}(?:,[0-9]{3})*円)です。', notes[0]) if len(notes) == 1 else None
        if not m or yen_int(m.group(1), '注の標準サイズ') != k2 - k1 or yen_int(m.group(2), '注の対面やL型') != k3 - k1:
            die(f'パック「{"".join(r["names"])}」の注の「＋◯円」が、キッチンの段の差（{k2 - k1:,}円・{k3 - k1:,}円）と合いません：{notes}')
    # ブロックの一言の「◯円お得」：一言の「（場所）も一緒なら」とそのブロックの場所の組み合わせのパックの差と同じ
    block_part = {'キッチン': 'キッチン', '換気扇': 'レンジフード', 'お風呂': '浴室'}
    word_part = {'換気扇': 'レンジフード'}   # キッチンのブロックの一言「換気扇も一緒なら」の換気扇はレンジフード（キッチンの話の中なので取り違えない）
    lead_ok = []
    for nm, d in places:
        lead = d['ボタンの上の一言'][0]
        if 'お得' not in lead:
            continue
        m = re.fullmatch(r'(.+)も一緒なら([0-9]{1,3}(?:,[0-9]{3})*円)お得です', lead)
        if not m or nm not in block_part:
            die(f'「{nm}」のボタンの上の一言の「お得」の形が見込みと違います：{lead}')
        others = [word_part.get(o, o) for o in m.group(1).split('と')]
        combo = frozenset([block_part[nm]] + others)
        if len(combo) != len(others) + 1 or combo not in pack_diff:
            die(f'「{nm}」のボタンの上の一言の組み合わせ（{"・".join(sorted(combo))}）のパックが料金の節にありません：{lead}')
        if yen_int(m.group(2), f'「{nm}」のボタンの上の一言') != pack_diff[combo]:
            die(f'「{nm}」のボタンの上の一言の {m.group(2)} が、料金の節のパックの差 {pack_diff[combo]:,}円 と合いません')
        lead_ok.append(f'{nm} {m.group(2)}')
    results.append('パックの額を料金の節の単品から計算し直すと合う：' + '／'.join(calc) +
                   f'。説明の「◯円お得」も同じ差。注の「＋{k2 - k1:,}円」「＋{k3 - k1:,}円」はキッチンの段の差（{k2:,}−{k1:,}・{k3:,}−{k1:,}）と合う。'
                   'ブロックの一言の「◯円お得」（' + '・'.join(lead_ok) + '）も、同じ組み合わせのパックの差と合う')

    # (3b) 「お得」「パック」と新しい金額は、決まった数と場所だけ（2026-12-14）。古い金額・古いパック・魚焼きグリルは0
    #      生の HTML と、画面の文字（タグを外してつなげたもの。「浴室＋</span>…トイレパック」も1つの文になる）の両方で数える
    flat_page = ''.join(visible_lines(page))
    cards = {c: sect[sect.index(f'id="szlp-basho-{c}"'):] for c in ['aircon', 'kitchen', 'toilet', 'bath', 'kankisen']}
    cards = {c: s[:s.index('</article>')] for c, s in cards.items()}
    leads = {c: ''.join(re.findall(r'<p class="szlp-basho-card__lead">(.*?)</p>', s)) for c, s in cards.items()}
    want_otoku_cards = {'aircon': 0, 'kitchen': 1, 'toilet': 0, 'bath': 1, 'kankisen': 1}
    got_otoku_cards = {c: s.count('お得') for c, s in cards.items()}
    if got_otoku_cards != want_otoku_cards or {c: s.count('お得') for c, s in leads.items()} != want_otoku_cards:
        die(f'ブロックの「お得」の場所が見込みと違います（キッチン・お風呂・換気扇のボタンの上の一言に1件ずつ）：{got_otoku_cards}')
    n_otoku = {'ページ全体': page.count('お得'), '画面の文字': flat_page.count('お得'), '新しい節': sect.count('お得'),
               '料金の節': psec.count('お得'), 'パックの見出し': want_h3.count('お得'), 'パックの表': uls[1].count('お得')}
    if list(n_otoku.values()) != [6, 6, 3, 3, 1, 2]:
        die(f'「お得」の数が見込み（全体6＝新しい節3＋料金の節3〔見出し1・パックの表2〕）と違います：{n_otoku}')
    n_pack = {'ページ全体': page.count('パック'), '画面の文字': flat_page.count('パック'), '新しい節': sect.count('パック'),
              '料金の節': psec.count('パック'), 'パックの見出し': want_h3.count('パック'), 'パックの表': uls[1].count('パック')}
    if list(n_pack.values()) != [3, 3, 0, 3, 1, 2]:
        die(f'「パック」の数が見込み（全体3＝料金の節の見出し1・パックの名前2）と違います：{n_pack}')
    zero_words = ['魚焼きグリル', '浴室＋トイレ', 'トイレパック', '浴室とトイレの水回りを掃除できるお得なパック',
                  '浴室、キッチン周り、換気扇をまとめて掃除できるお得なパック']
    for w in zero_words:
        if w in page or w in flat_page:
            die(f'「{w}」が index.html に{max(page.count(w), flat_page.count(w))}件あります')
    old_yen = ['25,300円', '13,000円', '13,200円', '35,800円', '59,600円', '38,300円']
    for y in old_yen:
        n = count_yen(page, y)
        if n:
            die(f'古い金額「{y}」が index.html に{n}件あります')
    # 新しい金額の数と場所（前が数字かカンマの所は数えない）：(新しい節, 料金の節) の見込み。ほかの場所には無いこと
    want_new_yen = {'24,900円': (0, 1), '40,200円': (0, 1), '2,500円': (2, 1), '4,000円': (1, 3), '9,000円': (0, 2)}
    for y, (ws, wp) in want_new_yen.items():
        got_y = (count_yen(sect, y), count_yen(psec, y), count_yen(page, y))
        if got_y != (ws, wp, ws + wp):
            die(f'「{y}」の数が見込み（新しい節{ws}・料金の節{wp}・全体{ws + wp}）と違います：新しい節{got_y[0]}・料金の節{got_y[1]}・全体{got_y[2]}')
    if count_yen(uls[1], '24,900円') != 1 or count_yen(uls[1], '40,200円') != 1:
        die('24,900円・40,200円がパックの表にありません')
    results.append('「お得」は全体6件＝ブロック3（キッチン・お風呂・換気扇のボタンの上の一言に1件ずつ）＋料金の節3（見出し1・パックの説明2）。'
                   '「パック」は全体3件＝料金の節だけ（見出し1・名前2）。'
                   '24,900円・40,200円はパックの表に1件ずつ。2,500円は3件（ブロック2・料金の節1）・4,000円は4件（ブロック1・料金の節3）・'
                   '9,000円は2件（料金の節の注）。' + '・'.join(zero_words[:3]) + '・本番の2つのパックの説明は0件。古い金額 ' +
                   '・'.join(old_yen) + ' も0件（前が数字かカンマの所は数えない。12,500円の中の 2,500円など）')

    # (3c) 決まった額のオプション 6,500円には「〜」が付いていない（ブロックのお風呂に1件・料金の節に1件）
    six = [m.end() for m in re.finditer(r'(?<![0-9,])6,500円', page)]
    if len(six) != 2 or count_yen(sect, '6,500円') != 1 or count_yen(psec, '6,500円') != 1:
        die(f'「6,500円」が見込みの2件（ブロックのお風呂・料金の節）ではありません：全体{len(six)}件')
    for e in six:
        if not page.startswith('（税込）', e) or page.startswith('（税込）〜', e):
            die(f'「6,500円」の後ろが「（税込）」だけになっていません：{page[e - 6:e + 8]!r}')
    results.append('決まった額のオプション「6,500円」は2件（ブロックのお風呂・料金の節）で、どちらも「6,500円（税込）」（「〜」なし）')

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
    # 電話・フォームのボタンは節の中に1つも無い（2026-12-15 本人の指示で外した）。節の中のリンクは最後の「料金はこちら」1つだけ
    for w in ('szlp-btn', 'tel:', '/contact', 'szlp-actions', 'お問い合わせ', 'お電話'):
        if w in sect:
            die(f'新しい節に電話・フォームのボタンの名残があります：{w}')
    sect_hrefs = re.findall(r'href="([^"]*)"', sect)
    if sect_hrefs != [f'#{RYOKIN_ID}']:
        die(f'節の中のリンクが「料金はこちら」1つだけではありません：{sect_hrefs}')
    # ページ全体の電話・フォームのボタンは、本番の写しの申し込みの帯の分だけ（節で増やしも減らしもしていない）
    btn_re = r'<a class="szlp-btn szlp-btn--(?:form|tel)"[^>]*>.*?</a>'
    n_live, n_page = len(re.findall(btn_re, live_stripped, flags=re.S)), len(re.findall(btn_re, page, flags=re.S))
    if n_live == 0 or n_page != n_live:
        die(f'ページ全体の電話・フォームのボタンの数が本番の写しと違います：見本{n_page}・本番の写し{n_live}')
    results.append(f'ブロックの id は5つ。新しい節に電話・フォームのボタンは0（リンクは最後の「料金はこちら」1つだけ）。'
                   f'ページ全体の電話・フォームのボタンは本番の写しと同じ{n_page}個（申し込みの帯の分）')

    # (5d) 節の外の直しが、出来上がりで見込みどおり（見込みは一覧とは別にここに書く）
    def region(start, end_comment_prefix):
        count_once(page, start, f'「{start}」')
        i = page.index(start)
        return page[i:page.index(end_comment_prefix, i + len(start))]
    hero = region('<!-- 1. 1画面目 -->', '<!-- 1-2.')
    if hero.count('9,900円（税込）〜') != 1 or hero.count('13,000円（税込）〜') != 0:
        die(f'1画面目の金額が見込みと違います：9,900円 {hero.count("9,900円（税込）〜")}件・13,000円 {hero.count("13,000円（税込）〜")}件')
    # 9,900円はトイレの金額。1画面目・ブロックのトイレ・料金の節のトイレの3か所に1件ずつで、ほかには無い
    t0 = sect.index('<article class="szlp-basho-card" id="szlp-basho-toilet">')
    toilet_card = sect[t0:sect.index('</article>', t0)]
    toilet_rows = [li for li in re.findall(r'<li>(.*?)</li>', psec, flags=re.S) if 'トイレ<wbr>クリーニング' in li]
    n9 = {'1画面目「9,900円（税込）〜」': hero.count('9,900円（税込）〜'),
          'ブロックのトイレ「9,900円（税込）〜」': toilet_card.count('9,900円（税込）〜'),
          '料金の節のトイレの行「9,900円〜（税込）」': sum(li.count('9,900円〜（税込）') for li in toilet_rows)}
    if list(n9.values()) != [1, 1, 1] or len(toilet_rows) != 1 or count_yen(page, '9,900円') != 3:
        die(f'「9,900円」の場所が見込みと違います：{n9}・料金の節のトイレの行{len(toilet_rows)}つ・全体{count_yen(page, "9,900円")}件')
    if any('当店の実績' in v for v in visible_lines(page)) or '<!-- 当店の実績 -->' in page:
        die('「当店の実績」の節が残っています')
    # 「料金はこちら」は2つ：1画面目の10％オフの枠のすぐ下と、場所の節の最後。申し込みの帯（4つ）には無い（2026-12-15 本人）
    ctas = re.findall(r'<section class="szlp-cta">.*?</section>', page, flags=re.S)
    if len(ctas) != 4 or any('料金はこちら' in c or 'szlp-basho-ryokin' in c for c in ctas):
        die(f'申し込みの帯（見込み4つ・実際{len(ctas)}つ）に「料金はこちら」があります')
    offer_i = hero.index('<p class="szlp-hero__offer">')
    after_offer = hero[hero.index('</p>', offer_i) + len('</p>'):]
    if page.count('料金はこちら') != 2 or hero.count('料金はこちら') != 1 or sect.count('料金はこちら') != 1 \
            or not after_offer.lstrip().startswith('<p class="szlp-basho-ryokin szlp-basho-ryokin--hero">'):
        die(f'「料金はこちら」が 1画面目の10％オフの下に1件・場所の節に1件 ではありません（全体で{page.count("料金はこちら")}件）')
    to = re.findall(r'<a [^>]*href="#([^"]+)"[^>]*>料金はこちら</a>', page)
    if len(set(to)) != 1 or len(to) != 2 or page.count(f'id="{to[0]}"') != 1:
        die(f'「料金はこちら」の飛び先の id が見込みと違います：{to}')
    price_sec = re.search(r'<!-- 11\. 料金 -->\s*<section\b([^>]*)>', page)
    if not price_sec or f'id="{to[0]}"' not in price_sec.group(1):
        die('「料金はこちら」の飛び先が料金の節ではありません')
    results.append('節の外の直し：1画面目は 9,900円（税込）〜 が1件で 13,000円 は0件。9,900円はページ全体で3件'
                   '（1画面目・ブロックのトイレ・料金の節のトイレに1件ずつ）／「当店の実績」は0件／'
                   f'「料金はこちら」は1画面目の10％オフの枠のすぐ下に1件と場所の節の最後に1件で、申し込みの帯4つには0件。飛び先 #{to[0]} は料金の節に1件だけ')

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
    ap.add_argument('--lp-body', default=LP_BODY_BASE, help='見本の元にするプラグインの本文（ふだんは 1.1.15 の本文＝戻し用 zip の中）')
    ap.add_argument('--genkou', default=GENKOU_PATH, help='原稿の md（ふだんは Vault の正本）')
    ap.add_argument('--body-out', help='本番に入れる本文（lp-body.php の形）を書き出す先。見本と同じ検査が全部通ったときだけ書く。'
                                       '正本の lp-body.php そのものは指定できない（手で確かめてから置き換える）')
    ap.add_argument('--img-url', action='append', default=[], metavar='名前=URL',
                    help='--body-out のとき、写真の ./images/名前 を本番のメディアの URL に置き換える（3枚とも必須）')
    args = ap.parse_args()
    if args.body_out:
        if os.path.abspath(args.body_out) in (os.path.abspath(args.lp_body), os.path.abspath(LP_BODY_PATH)):
            die('--body-out に正本の lp-body.php は指定できません（一時ファイルに書いて確かめてから置き換える）')
        urls = {}
        for kv in args.img_url:
            if '=' not in kv:
                die('--img-url は 名前=URL の形で渡してください：' + kv)
            k, v = kv.split('=', 1)
            if not v.startswith(SITE + 'wp/wp-content/uploads/'):
                die('--img-url の URL が本番のメディアの場所ではありません：' + v)
            urls[k] = v
        need = {info['img'] for info in PLACE_INFO.values() if info['img']}
        if set(urls) != need:
            die(f'--img-url は {sorted(need)} の3つちょうどが要ります（渡したもの：{sorted(urls)}）')
        args.img_urls = urls
    elif args.img_url:
        die('--img-url は --body-out と一緒に使います')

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
    results = check_all(page, live_stripped, md, sec, places, section_html, css_add, img_sizes, img_files)

    # 6b) --body-out：本番に入れる本文。見本の本文と違うのは写真の src だけ（各1件ずつ置き換える）
    prod_php = None
    if args.body_out:
        prod_body = new_body
        for fn, url in sorted(args.img_urls.items()):
            count_once(prod_body, f'src="./images/{fn}"', f'本文の中の写真 {fn} の src')
            prod_body = prod_body.replace(f'src="./images/{fn}"', f'src="{url}"')
        if './images/' in prod_body:
            die('本番の本文に ./images/ が残っています')
        if '<?' in prod_body:
            die('本番の本文に <? があります（PHP として読まれる）')
        for w in ('【見本】', '確認用のページ', 'noindex', 'github'):
            if w.lower() in prod_body.lower():
                die(f'本番の本文に見本だけの文字があります：{w}')
        php = read_text(args.lp_body)
        first, rest = php.split('\n', 1)
        lead = rest[:len(rest) - len(rest.lstrip())]
        trail = rest[len(rest.rstrip()):]
        prod_php = first + '\n' + lead + prod_body + trail
        if get_body_from_text(prod_php) != prod_body:
            die('書き出す本文を読み直すと中身が違います')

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
    if prod_php is not None:
        write_text_atomic(args.body_out, prod_php)
        if read_text(args.body_out) != prod_php:
            die('書き出した本番の本文を読み直すと中身が違います')
        print(f'本番の本文：{args.body_out}（{len(prod_php.encode("utf-8")):,} バイト。写真 {len(args.img_urls)}枚の src を本番の URL に）')

if __name__ == '__main__':
    main()
