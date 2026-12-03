# -*- coding: utf-8 -*-
"""「予算オーバーしたら、次は『バルコニー』を見直す」の図解。

共通部品は .claude/skills/homepage-article/scripts/svg_kit.py。
配色はネイビー基調+ゴールドアクセント+複数色(2026年9月改訂)。建物線画アイコンのみ使用可。
文字は見出し18-20px/本文ラベル15px以上/注記14px以上を厳守。
"""
from svg_kit import (NAVY, BLUE, BLUE_L, BLUE_M, GOOD, GOOD_D, CRIT, CRIT_D,
                     WARN, WARN_D, INK, INK2, MUTE, LINE, SURF, TINT,
                     FOREST, FOREST_L, TEAL, TEAL_L, NAVY_L, GOLD, GOLD_D,
                     wrap, txt, box, heading, card, badge, check_badge,
                     cross_badge, dash, arrow, icon_badge, pin_icon,
                     building_icon)


# ── 図1: バルコニーの初期費用とメンテナンス費用のタイムライン ──────────────────────
def fig_balcony_hiyou_timeline():
    W, H = 880, 240
    s = []
    s.append(heading(0, 34, 'バルコニーは、初期費用のあとにメンテナンス費用もかかります', 18))

    s.append(card(30, 70, 380, 130, TINT, accent=NAVY))
    s.append(txt(220, 104, '初期費用(完成時)', 16, NAVY, '700', 'middle'))
    s.append(txt(220, 140, '約50万円', 24, NAVY, '700', 'middle'))
    s.append(txt(220, 166, '(大きさにより変動)', 13, MUTE, '400', 'middle'))

    s.append(arrow(420, 135, MUTE, 36))

    s.append(card(470, 70, 380, 130, FOREST_L, accent=BLUE_M))
    s.append(txt(660, 104, '防水メンテナンス(10〜15年ごと)', 15, BLUE_M, '700', 'middle'))
    s.append(txt(660, 140, '約15万円', 24, BLUE_M, '700', 'middle'))
    s.append(txt(660, 166, 'トップコート塗り替えの目安', 13, MUTE, '400', 'middle'))

    s.append(txt(0, 220, '実際の見積もりではなく一般的な目安。床面の断熱・気密の施工品質もあわせて確認する', 14, MUTE, '400'))

    return wrap(''.join(s), W, H,
                'バルコニーの初期費用とメンテナンス費用',
                'バルコニーの初期費用は大きさによるが一般的なもので約50万円。さらに10〜15年ごとにトップコート塗り替えで約15万円の防水メンテナンス費用がかかる。実際の見積もりではなく一般的な目安。')


# ── 図2: 室内干しが乾くための条件 ──────────────────────
def fig_shitsunaiboshi_kansou_jouken():
    W, H = 880, 280
    s = []
    s.append(heading(0, 34, '室内干しで乾かすには、性能と季節への工夫が必要です', 18))

    s.append(card(30, 70, 820, 70, TINT, accent=NAVY))
    s.append(txt(60, 104, '前提：断熱・気密・換気の性能が高いこと', 16, NAVY, '700'))
    s.append(txt(60, 128, '性能が高ければ、冬は夜干して朝には乾くレベルになる', 14, INK2, '400'))

    s.append(card(30, 160, 380, 90, FOREST_L, accent=BLUE_M))
    s.append(txt(220, 192, '夏の工夫', 15, BLUE_M, '700', 'middle'))
    s.append(txt(220, 220, '湿度が高いので除湿機を併用する', 14, INK2, '400', 'middle'))

    s.append(card(470, 160, 380, 90, TEAL_L, accent=GOOD_D))
    s.append(txt(660, 192, '干す場所の工夫', 15, GOOD_D, '700', 'middle'))
    s.append(txt(660, 220, '2階ホールや吹き抜けなど空間体積が大きい場所は乾きやすい', 13, INK2, '400', 'middle'))

    return wrap(''.join(s), W, H,
                '室内干しが乾くための条件',
                '室内干しで洗濯物が乾く前提は断熱・気密・換気の性能が高いこと。性能が高ければ冬は夜干して朝に乾く。夏は除湿機を併用し、2階ホールや吹き抜けなど空間体積が大きい場所に干すと乾きやすい。')


# ── 図3: バルコニーを残すべきか判断する視点 ──────────────────────
def fig_balcony_nokosu_handan():
    W, H = 880, 240
    s = []
    s.append(heading(0, 34, 'バルコニーを残すかどうかは、明確な目的があるかで判断します', 18))

    s.append(card(30, 70, 380, 130, FOREST_L, accent=GOOD_D))
    s.append(txt(220, 102, '残してよい目的の例', 16, GOOD_D, '700', 'middle'))
    s.append(txt(220, 132, '海や花火が見える／くつろぎたい', 14, INK2, '400', 'middle'))
    s.append(txt(220, 154, 'タバコスペース／バーベキュー', 14, INK2, '400', 'middle'))

    s.append(card(470, 70, 380, 130, TINT, accent=WARN_D))
    s.append(txt(660, 102, '洗濯物干しだけが目的', 16, WARN_D, '700', 'middle'))
    s.append(txt(660, 132, '室内干しへの変更を検討する余地あり', 14, INK2, '400', 'middle'))

    s.append(txt(0, 230, 'その目的にお金をかけることが、暮らし全体の満足度にとって最適かもあわせて考える', 14, MUTE, '400'))

    return wrap(''.join(s), W, H,
                'バルコニーを残すべきか判断する視点',
                '海や花火が見える、くつろぎたいなど明確な目的があればバルコニーは残してよい。洗濯物干しだけが目的なら室内干しへの変更を検討する余地がある。')


FIGURES = {
    'balcony-hiyou-timeline':        (fig_balcony_hiyou_timeline,        '図1：バルコニーの初期費用とメンテナンス費用'),
    'shitsunaiboshi-kansou-jouken':  (fig_shitsunaiboshi_kansou_jouken,  '図2：室内干しが乾くための条件'),
    'balcony-nokosu-handan':         (fig_balcony_nokosu_handan,         '図3：バルコニーを残すべきか判断する視点'),
}
