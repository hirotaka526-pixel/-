# -*- coding: utf-8 -*-
"""「予算オーバーしたら、次は『外壁材と張り分け』を見直す」の図解。"""
from svg_kit import *


def fig_atsumi_hikaku():
    W, H = 880, 320
    s = [heading(0, 30, 'サイディングの厚みで、費用と性能はどう変わるか', 19)]

    cw, ch, gap = 410, 220, 40
    x1, x2 = 0, cw + gap
    y0 = 60

    # 左カード: 薄手サイディング
    s.append(card(x1, y0, cw, ch, SURF, accent=MUTE))
    s.append(txt(x1 + 24, y0 + 36, '薄手サイディング(14mm前後)', 17, INK, '700'))
    s.append(pill(x1 + 24, y0 + 52, 150, '価格の目安:基準', TINT, LINE, INK, 14))
    rows1 = [
        '留め方:シーリング併用が多い',
        '意匠性・耐久性:標準的',
        '通気層:確保しにくい場合がある',
    ]
    for i, r in enumerate(rows1):
        ry = y0 + 100 + i * 32
        s.append(dash(x1 + 24, ry))
        s.append(txt(x1 + 48, ry + 5, r, 14.5, INK2))

    # 右カード: 16mm厚・金具留め
    s.append(card(x2, y0, cw, ch, SURF, accent=NAVY))
    s.append(txt(x2 + 24, y0 + 36, '16mm厚(金具留め対応)', 17, NAVY, '700'))
    s.append(pill(x2 + 24, y0 + 52, 190, '価格の目安:+1,000〜2,000円/㎡', NAVY, NAVY, SURF, 14))
    rows2 = [
        '留め方:金具留め(通気層を確保しやすい)',
        '地震時に外壁が追従しにくく、損傷が少ない',
        '留め具の頭が表に出ず、仕上がりが良い',
    ]
    for i, r in enumerate(rows2):
        ry = y0 + 100 + i * 32
        s.append(check_badge(x2 + 30, ry - 4, 9, GOOD))
        s.append(txt(x2 + 48, ry + 2, r, 14.5, INK))

    s.append(txt(0, H - 12, '※ 価格差は商品の種類による目安(実務上の感覚値)。メーカー・商品ごとに異なります。', 12.5, MUTE))
    return wrap(''.join(s), W, H,
                '薄手サイディングと16mm厚サイディングの比較図',
                '薄手サイディングは価格が基準となり通気層を確保しにくい場合がある一方、16mm厚・金具留め対応の商品は1平米あたり1000円から2000円ほど高くなるが、地震時に外壁が追従しにくく損傷が少ない、通気層を確保しやすい、留め具の頭が表に出ず仕上がりが良いという特徴がある。')


def fig_iro_vs_hinban():
    W, H = 880, 300
    s = [heading(0, 30, '張り分けの費用は「色」ではなく「品番」で決まる', 19)]

    cw, ch = 880, 100
    y1 = 58
    s.append(card(0, y1, cw, ch, SURF, accent=GOOD))
    s.append(txt(24, y1 + 32, '同じ品番・色違いを組み合わせる', 16, INK, '700'))
    s.append(chip(24, y1 + 48, 70, 34, '色1', NAVY))
    s.append(chip(104, y1 + 48, 70, 34, '色2', NAVY_L, INK))
    s.append(txt(195, y1 + 70, '(同じ品番)', 13, MUTE))
    s.append(pill(cw - 190, y1 + 48, 166, '価格は変わらない', GOOD, GOOD, SURF, 14))

    y2 = y1 + ch + 28
    s.append(card(0, y2, cw, ch, SURF, accent=WARN))
    s.append(txt(24, y2 + 32, '品番(グレード)が違う商品を組み合わせる', 16, INK, '700'))
    s.append(chip(24, y2 + 48, 70, 34, '品番A', GOLD))
    s.append(chip(104, y2 + 48, 70, 34, '品番B', WARN_D))
    s.append(txt(195, y2 + 70, '(グレードが違う)', 13, MUTE))
    s.append(pill(cw - 190, y2 + 48, 166, '価格に差が出る', WARN, WARN, SURF, 14))

    s.append(txt(0, H - 8, '※ 見積もりは色の数ではなく、品番ごとの価格で確認するのがポイントです。', 12.5, MUTE))
    return wrap(''.join(s), W, H,
                '外壁の張り分けと価格の関係を示す図',
                '同じ品番の色違いを2色組み合わせて張り分ける場合は価格が変わらないが、品番つまりグレードが違う商品を組み合わせる場合は価格に差が出る。張り分けの価格差は色ではなく品番で決まることを示す図。')


def fig_gradeup_nurikabe():
    W, H = 880, 300
    s = [heading(0, 30, 'サイディングから塗り壁にグレードアップすると、何が変わるか', 19)]

    cw, ch, gap = 410, 215, 40
    x1, x2 = 0, cw + gap
    y0 = 58

    s.append(card(x1, y0, cw, ch, SURF, accent=MUTE))
    s.append(txt(x1 + 24, y0 + 36, 'サイディング(標準)', 17, INK, '700'))
    s.append(pill(x1 + 24, y0 + 52, 120, '初期費用:基準', TINT, LINE, INK, 14))
    rows1 = [
        '塗り替え目安:10年前後でコーキング打ち替え・再塗装',
        '目地あり(経年で目地も劣化)',
        '仕上がりは均一',
    ]
    for i, r in enumerate(rows1):
        ry = y0 + 100 + i * 32
        s.append(dash(x1 + 24, ry))
        s.append(txt(x1 + 48, ry + 5, r, 14, INK2))

    s.append(card(x2, y0, cw, ch, SURF, accent=GOLD))
    s.append(txt(x2 + 24, y0 + 36, '塗り壁(左官仕上げ)', 17, NAVY, '700'))
    s.append(pill(x2 + 24, y0 + 52, 190, '初期費用:34坪で+150万円目安', GOLD, GOLD, SURF, 14))
    rows2 = [
        '塗り替え目安:20年ほど(頻度が少ない)',
        '目地がなく、目地の劣化が発生しない',
        '職人の手作業で、一面ごとに表情が異なる',
    ]
    for i, r in enumerate(rows2):
        ry = y0 + 100 + i * 32
        s.append(check_badge(x2 + 30, ry - 4, 9, GOOD))
        s.append(txt(x2 + 48, ry + 2, r, 14, INK))

    s.append(txt(0, H - 8, '※ 金額・年数はまえちゃんの実務上の感覚値。実在の見積もりではありません。', 12.5, MUTE))
    return wrap(''.join(s), W, H,
                'サイディングと塗り壁のグレードアップ比較図',
                'サイディングは初期費用が基準で10年前後でコーキング打ち替えや再塗装が必要になるのに対し、塗り壁に変えると34坪程度の住宅で150万円ほど初期費用が上がる目安だが、塗り替えの目安は20年ほどと頻度が少なく、目地がないため目地の劣化がなく、職人の手作業により一面ごとに表情が異なり意匠性が上がる。')


FIGURES = {
    'gaiheki-atsumi-hikaku': (fig_atsumi_hikaku, '図1:薄手サイディングと16mm厚(金具留め)サイディングの価格・性能比較'),
    'gaiheki-iro-vs-hinban': (fig_iro_vs_hinban, '図2:外壁の張り分けで価格が変わるのは色ではなく品番という図'),
    'gaiheki-gradeup-nurikabe': (fig_gradeup_nurikabe, '図3:サイディングから塗り壁にグレードアップした場合の費用・耐久性比較'),
}
