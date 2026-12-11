#!/usr/bin/env python3
"""エアコンの清掃前・清掃後の比較画像を作る（静岡LPの見本用）。

使い方:  python3 -I scripts/make_ba_aircon.py
出力:    images/aircon_ba.jpg（このリポジトリの中）

見た目と値は、浴室・トイレの比較画像を作った make_ba.py と同じにしてある
（Vault の 20_画像素材/01_ハウスクリーニング/2026-12-10_浴室・トイレ_在来タイル/04_LP用_加工済み/make_ba.py）。
make_ba.py は import せず、必要な関数をここに写して使う。

してよい加工だけを使う：切り取り・拡大縮小・水平直し（回転）・左右とも同じ弱いシャープ。
明るさ・色・コントラストは触らない。汚れを消す・描き足す・AIで作り直すこともしない
（広告の写真なので、実物よりきれいに見せない）。
元の写真は読むだけ。実行の前と後で元写真の md5 が変わらないことを確かめる。
"""
import argparse
import hashlib
import math
import os
import sys

# Pillow はこの Mac では「ユーザー用の場所」（~/Library/Python/3.9/...）に入っている。
# python3 -I で動かすとその場所が読まれないので、見つからないときだけ足す。
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
except ImportError:
    import site
    _user_site = site.getusersitepackages()
    if os.path.isdir(_user_site) and _user_site not in sys.path:
        sys.path.append(_user_site)
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
    except ImportError:
        print('止めました: Pillow が見つかりません（pip3 install --user Pillow）', file=sys.stderr)
        sys.exit(1)

# ============================================================
# 設定（ここだけ触れば作り直せる）
# ============================================================
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(REPO, 'images', 'aircon_ba.jpg')
FONT_PATH = '/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc'

# 元写真（Vault 側が正本。読むだけ）
SRC_DIR = os.path.join(os.path.expanduser('~'), 'AIエージェント作業用/20_画像素材/01_ハウスクリーニング/2026-09-19_エアコン_壁掛け')

# どの組で作るか。ここを書き換えるか、python3 -I scripts/make_ba_aircon.py --group B のように選ぶ
USE_GROUP = 'B'

# 組ごとの元写真と切り取り枠。
#   file  = SRC_DIR から見た元写真
#   box   = (左上x, 左上y, 右下x, 右下y)  ※回転する前の枠。座標は「向きの情報を反映したあと」の元写真の画素
#           （左上が 0,0。x は右へ、y は下へ増える）。None のあいだはその組を選ぶと止まる
#   angle = 枠の中心まわりに枠を回す角度（度）。正の値は元写真の上で枠を時計回りに回す
#           ＝出来上がりの写真は反時計回りに回る。水平直しにだけ使う
#   ratio = 写真1枚の 横:縦。清掃前と清掃後で同じ。1:1・4:5・4:3 のどれか
# 向きの情報は先に反映してから切る（組Aの2枚は 4032x3024 の横長で、向きの情報は1＝回転なしだった）。
GROUPS = {
    # 組A：送風ファン・ルーバーの黒い汚れ → 除去後（メモ.md の組A。前に images/aircon_ba.jpg に使っていた組）
    #
    # 枠を決めた理由（2枚を目で見て決めた）:
    # - 2枚は同じ吹き出し口を写しているが、清掃前は近くから見上げて撮り、清掃後は少し離れて撮っている。
    #   どちらも上から「送風ファンの羽根（黒い横じま）→ 縦のルーバー → ルーバーが立つ面 → 明るい縁 → 手前の黄色い縁」の順に並ぶ。
    # - 近くにある部品（ルーバー・縁）の大きさは、清掃前が清掃後の約1.5倍に写っている
    #   （ファンの羽根の下の端から明るい縁まで：清掃前 約1100画素、清掃後 約740画素）。
    #   そこで清掃前は 2200 四方、清掃後は 1450 四方の枠にして、同じ部品が同じ大きさに写るようにした。
    # - 縦の位置：どちらの枠も、ファンの羽根の下の端が上から約2割、明るい縁が上から約7割に来るようにした。
    #   清掃後の写真は下の端（y=3024）までしかないので、清掃後の枠は下の端いっぱいまで使う。
    # - 横の位置：清掃前は手前の2枚重なったルーバー（x≈1500〜2000）、清掃後は真ん中のルーバー（x≈2400〜2700）を中央に置いた。
    # - 汚れの差がいちばん分かる所：清掃前はルーバーが立つ面と手前の黄色い縁に黒い点が一面に付いている。
    #   枠はこの2つの面とルーバーが入るように取った（ファンの羽根は上に少しだけ入れて場所の目印にした）。
    # - 水平直し：清掃前は明るい縁が右上がりに約5度、上の縁が約3.5度傾いている → -4.5 度。
    #   清掃後はファンの羽根の上下の端が右上がりに約1〜3度、羽根の根元の線は水平に近い → -1.0 度。
    # - 縦横比は 1:1。吹き出し口は横に長いので、4:5 にすると左右の面が切れて汚れの広がりが分かりにくい。
    # - 写り込みの確認：2枚とも吹き出し口の中だけで、表札・住所・人・文字（メーカー名を含む）は枠の中に無い。
    #   清掃後の上の方（y≈0〜200）の壁か天井の面と、清掃前の上の端のクリーム色の縁は枠の外。
    'A': dict(
        ratio=(1, 1),
        before=dict(file='01_ビフォー/IMG_2812.jpg', box=(650, 360, 2850, 2560), angle=-4.5),
        after=dict(file='03_アフター/IMG_2821.jpg', box=(1805, 1560, 3255, 3010), angle=-1.0),
    ),
    # 組B：吹き出し口の手前の板とルーバーの黒い点 → 除去後（本人が選んだ組。いま images/aircon_ba.jpg に使っている組）
    # メモ.md の表では組Bの清掃後は IMG_2819 だが、本人の選んだ IMG_2817 を使う。
    #
    # 枠を決めた理由（2枚を目で見て決めた）:
    # - 2枚とも上から「クリーム色の面 → 黒い線とフィルターの毛羽立った縁 → 灰色の帯 → 送風ファンの格子（黒い横の帯）
    #   → ルーバーとその後ろの面 → 手前の板」の順に並ぶ。清掃前はルーバーの後ろの面と手前の板に黒い点が一面に付き、
    #   清掃後はどちらもきれい。この4つ（フィルターの縁・格子・ルーバー・手前の板）が両方に入る範囲を取った。
    # - 大きさ：ルーバーの付け根の間隔が、清掃前（x≈1800 と 2550）も清掃後（x≈1600 と 2360）も約750画素で同じ。
    #   ルーバーの高さも清掃前 約860画素・清掃後 約810画素でほぼ同じ。2枚はほぼ同じ距離から撮っているので、
    #   枠は2枚とも同じ 1840x2300 にした。
    # - 縦の位置：近くから見上げた遠近の違いで、全部の目印は同時にはそろわない。目印の高さ（写真の高さに対する割合）は
    #   清掃前／清掃後で、手前の板の上の端 82%／83%・ルーバーの上の端 45%／47%・格子の上の端 34%／40%・
    #   フィルターの縁の下の端 20%／14%。ずれが最も大きいもので約7%になるように、上下の真ん中を取った。
    # - 横の位置：ルーバー2本の付け根が、どちらの写真でも横の約3割と約7割に来るようにした。
    # - 水平直し：清掃前は手前の板の縁が約1.5度、格子の上の端が約4.7度、フィルターの線が約6度、右上がりに傾いている
    #   （近くから見上げたための遠近）。板と格子の両方が水平に近く見える -3.0 度にした。
    #   清掃後は板・格子・フィルターの縁が約2.3〜3.1度の右上がりでそろっているので -2.5 度。
    # - 縦横比は 4:5。スマホの幅では写真1枚が約150x190px になり、1:1（約150x150px）や 4:3（約150x112px）より黒い点が
    #   読み取りやすい。上のフィルターの縁から手前の板まで入り、トイレの比較画像と同じ大きさ（1200x742）になる。
    # - 写り込みの確認：清掃後の写真の下のほう（y≈2590 から下）に注意書きのシールの文字と丸いマークがあるので、
    #   清掃後の枠の下の端は y≈2520（回した角でも 2560 まで）にして外した。枠の中に文字・人・表札は無い。
    #   清掃前の枠の中にも文字は無い。
    'B': dict(
        ratio=(4, 5),
        before=dict(file='01_ビフォー/IMG_2807.jpg', box=(1255, 210, 3095, 2510), angle=-3.0),
        after=dict(file='03_アフター/IMG_2817.jpg', box=(1060, 220, 2900, 2520), angle=-2.5),
    ),
}

# 出来上がりの大きさ（make_ba.py と同じ値）
COMPARE_W = 1200          # 比較画像の幅
GAP = 12                  # 写真と写真のあいだの白いすき間
JPEG_Q = 85

# 弱いシャープ（清掃前・清掃後に同じ値でかける。make_ba.py と同じ値）
SHARPEN = dict(radius=1.0, percent=35, threshold=3)

# 札（ラベル。make_ba.py と同じ値）
LABEL_FONT_SIZE = 46      # 360px 幅に縮めると約 13.8px の字
LABEL_PAD_X = 16
LABEL_PAD_Y = 11
LABEL_MARGIN = 14         # 写真の左上からの距離
LABEL_RADIUS = 8
LABEL_BG = {'清掃前': (0x55, 0x55, 0x55), '清掃後': (0x21, 0x96, 0xF3)}
LABEL_FG = (255, 255, 255)

# 真ん中の矢印（make_ba.py と同じ値）
ARROW_D = 60              # 白い丸の直径
ARROW_COLOR = (0x21, 0x96, 0xF3)

# ============================================================


def die(msg):
    print('止めました: ' + msg, file=sys.stderr)
    sys.exit(1)


def md5_of(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


# ---- ここから下の5つの関数は make_ba.py から写したもの（中身は同じ） ----

def box_polygon(box, angle):
    """回転した枠の四隅（左上・右上・右下・左下）を元写真の座標で返す"""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = x1 - x0, y1 - y0
    t = math.radians(angle)
    c, s = math.cos(t), math.sin(t)
    pts = []
    for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        pts.append((cx + c * dx - s * dy, cy + s * dx + c * dy))
    return pts


def cut_at_source_scale(im, box, angle, ratio):
    """枠の中身を、元の画素の細かさのまま切り出す（回転があれば同時に直す）"""
    x0, y0, x1, y1 = box
    w = x1 - x0
    h = w * ratio[1] / ratio[0]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    W = int(round(w))
    H = int(round(h))
    if angle == 0 and float(x0).is_integer() and float(y0).is_integer() and W == w and H == (y1 - y0):
        return im.crop((int(x0), int(y0), int(x0) + W, int(y0) + H))
    t = math.radians(angle)
    c, s = math.cos(t), math.sin(t)
    sx, sy = w / W, h / H
    a, b, d, e = c * sx, -s * sy, s * sx, c * sy
    ox = cx - (a * W / 2 + b * H / 2)
    oy = cy - (d * W / 2 + e * H / 2)
    return im.transform((W, H), Image.AFFINE, (a, b, ox, d, e, oy), resample=Image.BICUBIC)


def finish(img, out_w, ratio):
    """縮小・拡大して、弱いシャープをかける（清掃前・清掃後とも同じ）"""
    out_h = int(round(out_w * ratio[1] / ratio[0]))
    r = img.resize((out_w, out_h), Image.LANCZOS)
    return r.filter(ImageFilter.UnsharpMask(**SHARPEN))


def draw_label(img, text, font):
    d = ImageDraw.Draw(img)
    l, t, r, b = font.getbbox(text)
    tw, th = r - l, b - t
    bw, bh = tw + LABEL_PAD_X * 2, th + LABEL_PAD_Y * 2
    x0, y0 = LABEL_MARGIN, LABEL_MARGIN
    d.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=LABEL_RADIUS, fill=LABEL_BG[text])
    d.text((x0 + LABEL_PAD_X - l, y0 + LABEL_PAD_Y - t), text, font=font, fill=LABEL_FG)
    return th, bh


def draw_arrow(canvas, cx, cy):
    rad = ARROW_D / 2
    # うすい影（白い写真の上でも丸が見えるように）
    sh = Image.new('L', canvas.size, 0)
    ImageDraw.Draw(sh).ellipse((cx - rad, cy - rad + 2, cx + rad, cy + rad + 2), fill=80)
    sh = sh.filter(ImageFilter.GaussianBlur(3))
    canvas.paste((0, 0, 0), (0, 0, canvas.width, canvas.height), sh)
    d = ImageDraw.Draw(canvas)
    d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(255, 255, 255))
    k = ARROW_D / 60
    d.polygon([(cx - 8 * k, cy - 13 * k), (cx - 8 * k, cy + 13 * k), (cx + 14 * k, cy)], fill=ARROW_COLOR)

# ---- 写した関数はここまで ----


def save_jpeg(img, path, icc, quality=JPEG_Q):
    """一時ファイルに書いてから置き換える（途中で失敗しても前の画像を壊さない）。値は make_ba.py と同じ"""
    tmp = path + '.tmp.jpg'
    img.save(tmp, 'JPEG', quality=quality, optimize=True, progressive=True,
             subsampling=0, icc_profile=icc)
    os.replace(tmp, path)


def main():
    if not os.path.isfile(FONT_PATH):
        die('書体がありません: ' + FONT_PATH)
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    font = ImageFont.truetype(FONT_PATH, LABEL_FONT_SIZE)

    photo_w = (COMPARE_W - GAP) // 2
    if photo_w * 2 + GAP != COMPARE_W:
        die('幅の計算が合いません')

    ap = argparse.ArgumentParser(description='エアコンの清掃前・清掃後の比較画像を作る')
    ap.add_argument('--group', default=USE_GROUP, help=f'使う組（{"・".join(GROUPS)}。ふだんは {USE_GROUP}）')
    args = ap.parse_args()
    if args.group not in GROUPS:
        die(f'組「{args.group}」がありません（あるのは {"・".join(GROUPS)}）')
    GROUP = GROUPS[args.group]
    for side, name in (('before', '清掃前'), ('after', '清掃後')):
        if GROUP[side]['box'] is None:
            die(f'組{args.group}の{name}（{GROUP[side]["file"]}）の枠がまだ決まっていません')

    ratio = GROUP['ratio']
    if ratio not in ((1, 1), (4, 5), (4, 3)):
        die(f'縦横比は 1:1・4:5・4:3 のどれかにしてください（いまは {ratio}）')

    # 1) 元写真の md5 を控える（読むだけなので、最後に同じであることを確かめる）
    src_paths = {s: os.path.join(SRC_DIR, GROUP[s]['file']) for s in ('before', 'after')}
    for s, p in src_paths.items():
        if not os.path.isfile(p):
            die('元写真がありません: ' + p)
    md5_before_run = {s: md5_of(p) for s, p in src_paths.items()}

    # 2) 元写真を読む → 向きの情報を反映 → 枠を確かめる
    pair = {}
    for side in ('before', 'after'):
        p = GROUP[side]
        with Image.open(src_paths[side]) as raw:
            orient = raw.getexif().get(274)
            icc = raw.info.get('icc_profile')  # 色の情報（そのまま書き出しに引き継ぐ）
            im = ImageOps.exif_transpose(raw)   # 向きの情報を先に反映してから切る
            im = im.convert('RGB')
        x0, y0, x1, y1 = p['box']
        want_h = (x1 - x0) * ratio[1] / ratio[0]
        if abs((y1 - y0) - want_h) > 0.5:
            die(f"{p['file']} の枠の縦横比が {ratio} になっていません（高さ {y1 - y0}、正しくは {want_h:.1f}）")
        poly = box_polygon(p['box'], p['angle'])
        for (px, py) in poly:
            if px < 0 or py < 0 or px > im.width or py > im.height:
                die(f"{p['file']} の枠が写真の外に出ています: ({px:.1f},{py:.1f})")
        pair[side] = dict(im=im, icc=icc, poly=poly, p=p, orient=orient)

    # 色の情報が2枚で違うと、1つの画像に入れたときに片方の色が変わってしまう → 止める
    if pair['before']['icc'] != pair['after']['icc']:
        die('清掃前と清掃後で色の情報（ICC）が違います。色を変えずに1枚にできません')
    icc = pair['before']['icc']

    # 3) 切り出し（元の細かさ）→ 比較用に仕上げ（清掃前・清掃後とも同じ関数・同じ値）
    mid = {s: cut_at_source_scale(pair[s]['im'], pair[s]['p']['box'], pair[s]['p']['angle'], ratio) for s in pair}
    comp_photo = {s: finish(mid[s], photo_w, ratio) for s in mid}

    # 4) 比較画像（左が清掃前・右が清掃後・あいだに白いすき間・左上の札・真ん中の矢印）
    ph = comp_photo['before'].height
    canvas = Image.new('RGB', (COMPARE_W, ph), (255, 255, 255))
    left = comp_photo['before'].copy()
    right = comp_photo['after'].copy()
    th, bh = draw_label(left, '清掃前', font)
    draw_label(right, '清掃後', font)
    canvas.paste(left, (0, 0))
    canvas.paste(right, (photo_w + GAP, 0))
    draw_arrow(canvas, COMPARE_W / 2, ph / 2)
    save_jpeg(canvas, OUT_PATH, icc)

    # 5) 元写真が変わっていないことを確かめる
    md5_after_run = {s: md5_of(p) for s, p in src_paths.items()}
    for s in src_paths:
        if md5_before_run[s] != md5_after_run[s]:
            die(f'元写真が変わっています: {src_paths[s]}')

    k = 360 / COMPARE_W
    for side, name in (('before', '清掃前'), ('after', '清掃後')):
        p = pair[side]['p']
        bw = p['box'][2] - p['box'][0]
        print(f"{name}: {p['file']} 向きの情報 {pair[side]['orient']} 枠{p['box']} 回転{p['angle']}度"
              f" 倍率{photo_w / bw:.3f} 元写真のmd5 {md5_before_run[side]}（実行後も同じ）")
    print(f"組: {args.group}")
    print(f"書き出し: {OUT_PATH} {canvas.width}x{canvas.height}（写真1枚 {photo_w}x{ph}・横:縦={ratio[0]}:{ratio[1]}）"
          f" 札の字の高さ: 1200幅で{th}px → 360幅で{th * k:.1f}px")


if __name__ == '__main__':
    main()
