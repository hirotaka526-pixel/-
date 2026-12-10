#!/usr/bin/env python3
"""章原稿(chNN_draft.md)をシリーズデザインのHTMLに変換する
使い方: python3 md2html.py ../ch02_draft.md ch02.html 2
原稿の書き方の約束:
  ## X-Y 見出し        → 節(改ページ)。「## X-Y 見出し {flow}」で改ページしない
  ### 実例｜…          → 実例の箱(次の ### / ## / --- まで)
  【私なら】 / 【住宅会社への質問】 + 箇条書き
  ［挿絵］説明 + 次行「　添える一言：…」
  ［図…］タイトル + 表 / 本文 (図2-6,2-7,2-8 は専用の図に置き換え)
  **強調**
"""
import re, sys, html

src, out, chap = sys.argv[1], sys.argv[2], int(sys.argv[3])
FLOW = set(sys.argv[4].split(',')) if len(sys.argv) > 4 else set()
md = open(src, encoding='utf-8').read()

def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', t)
    return t

def table(lines, cls='t'):
    rows = [[c.strip() for c in l.strip().strip('|').split('|')] for l in lines if not re.match(r'^\|\s*-', l)]
    h = ''.join(f'<th>{inline(c)}</th>' for c in rows[0])
    body = ''
    for r in rows[1:]:
        body += '<tr>' + f'<th>{inline(r[0])}</th>' + ''.join(f'<td>{inline(c)}</td>' for c in r[1:]) + '</tr>'
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>'

# --- 原稿を区切る ---
title_line, rest = md.split('\n', 1)
m = re.match(r'#\s*第(\d+)章｜(.+?)（', title_line)
chap_title = m.group(2)
lead = [l[1:].strip() for l in rest.split('\n') if l.startswith('>') and '章扉の導入文' not in l]

parts = re.split(r'\n(?=## )', rest)
sections = {}
order = []
for p in parts:
    if not p.startswith('## '):
        continue
    head, _, body = p.partition('\n')
    name = head[3:].strip()
    body = re.sub(r'\n---\s*$', '', body.strip())
    sections[name] = body
    order.append(name)

# --- 専用の図 ---
SPECIAL = {}
SPECIAL['図2-6'] = '''<div class="fig"><div class="cap">図2-6　フランチャイズの仕組み</div><div class="chain">
<div class="node hq"><b>本部</b>商品・ブランド・広告・営業の方法を提供</div>
<div class="arrow">加盟店が、加盟金・ロイヤリティを払う</div>
<div class="node"><b>加盟店（地元の会社）</b>営業・設計・工事をする</div>
<div class="arrow">施工の質や対応は、加盟店ごとに変わる</div>
<div class="node"><b>施主</b></div></div></div>'''
SPECIAL['図2-7'] = '''<div class="fig"><div class="cap">図2-7　家の価格の中身（比較のための例）</div><div class="bars">
<span class="lab">広告・展示場が多い会社</span><div class="bar"><span class="c" style="width:55%">原価</span><span class="s" style="width:33%">販管費</span><span class="r" style="width:12%">利益</span></div>
<span class="lab">広告・展示場が少ない会社</span><div class="bar"><span class="c" style="width:70%">原価</span><span class="s" style="width:18%">販管費</span><span class="r" style="width:12%">利益</span></div>
</div><div class="note">※割合は考え方を示すための例で、実際の数字ではありません。原価は大きく変わらず、販管費の幅が会社によって違います</div></div>'''
SPECIAL['図3-7'] = '''<div class="fig"><div class="cap">図3-7　良い住宅会社を見分ける6つのポイント</div><div class="steps six">
<div><b>1　価格</b>全部含めた総額で説明してくれる</div>
<div><b>2　性能</b>暮らしがどう変わるかで説明してくれる</div>
<div><b>3　得意・不得意</b>苦手なことも話してくれる</div>
<div><b>4　デメリット</b>将来の費用まで説明してくれる</div>
<div><b>5　できないこと</b>理由と代わりの方法を伝えてくれる</div>
<div><b>6　要望</b>理由を聞いて、プロとして提案してくれる</div></div></div>'''
SPECIAL['図4-7'] = '''<div class="fig"><div class="cap">図4-7　真剣に考えてくれる担当者の6つのサイン</div><div class="steps six">
<div><b>1　聞く</b>自分の話より、こちらの話を多く聞いてくれる</div>
<div><b>2　両方話す</b>メリットとデメリットを、両方話してくれる</div>
<div><b>3　根拠</b>根拠を聞くと、数字や書面で答えてくれる</div>
<div><b>4　確認する</b>分からないことを、分からないと言って確認してくれる</div>
<div><b>5　待つ</b>契約を急がせず、持ち帰る時間をくれる</div>
<div><b>6　つなぐ</b>契約後の担当者まで、先に会わせてくれる</div></div></div>'''
SPECIAL['図2-8'] = '''<div class="fig"><div class="cap">図2-8　優先順位から、候補の会社を考える</div><div class="steps">
<div><b>STEP 1</b>わが家の優先順位の1位を確かめる</div>
<div><b>STEP 2</b>その要望を得意とする会社のタイプを考える</div>
<div><b>STEP 3</b>タイプの違う会社から候補を選ぶ</div>
<div><b>STEP 4</b>全社に同じ紙を渡し、同じ質問をする</div></div></div>'''

def render(body):
    lines = body.split('\n')
    o = []
    i = 0
    para = []
    in_case = False

    def flush():
        nonlocal para
        if para:
            o.append('<p>' + '<br>'.join(inline(x) for x in para) + '</p>')
            para = []

    def close_case():
        nonlocal in_case
        if in_case:
            o.append('</div>')
            in_case = False

    while i < len(lines):
        l = lines[i]
        s = l.strip()
        if not s:
            flush(); i += 1; continue
        if s == '---':
            flush(); close_case(); i += 1; continue
        if s.startswith('### '):
            flush(); close_case()
            t = s[4:]
            if t.startswith('実例｜'):
                o.append(f'<h3 class="case"><span class="tag">実例</span>{inline(t[3:])}</h3><div class="case">')
                in_case = True
            else:
                o.append(f'<h3>{inline(t)}</h3>')
            i += 1; continue
        if s.startswith('【私なら】'):
            flush()
            j = i + 1; buf = []
            while j < len(lines) and lines[j].strip():
                buf.append(lines[j].strip()); j += 1
            o.append('<div class="watashi"><span class="tag">私なら</span><p>' + '<br>'.join(inline(x) for x in buf) + '</p></div>')
            i = j; continue
        if s.startswith('【住宅会社への質問】'):
            flush()
            sub = s.replace('【住宅会社への質問】', '').strip()
            j = i + 1; qs = []
            while j < len(lines) and lines[j].strip().startswith('- '):
                qs.append(lines[j].strip()[2:]); j += 1
            sub_html = f'<small>{inline(sub)}</small>' if sub else ''
            o.append(f'<div class="ask"><div class="head">住宅会社への質問{sub_html}</div><ul>' + ''.join(f'<li>{inline(q)}</li>' for q in qs) + '</ul></div>')
            i = j; continue
        if s.startswith('［挿絵］'):
            flush()
            desc = s[4:]
            say = ''
            if i + 1 < len(lines) and '添える一言：' in lines[i + 1]:
                say = lines[i + 1].split('添える一言：', 1)[1].strip(); i += 1
            o.append(f'<div class="illust"><div class="img">挿絵（差し替え）<br>{inline(desc)}</div>' + (f'<div class="say">{inline(say)}</div>' if say else '') + '</div>')
            i += 1; continue
        if s.startswith('［図'):
            flush()
            key = re.match(r'［(図[\d\-]+[a-z]?)', s).group(1)
            cap = s[1:].replace('］', '　', 1)
            if key in SPECIAL:
                o.append(SPECIAL[key])
                i += 1
                while i < len(lines) and lines[i].startswith('　'):
                    i += 1
                continue
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            tl = []
            while j < len(lines) and lines[j].strip().startswith('|'):
                tl.append(lines[j]); j += 1
            note = ''
            k = j
            while k < len(lines) and not lines[k].strip():
                k += 1
            if k < len(lines) and lines[k].strip().startswith('※'):
                note = lines[k].strip(); j = k + 1
            cls = 't types' if '2-1' in key else 't'
            o.append(f'<div class="fig"><div class="cap">{inline(cap)}</div>{table(tl, cls)}' + (f'<div class="note">{inline(note)}</div>' if note else '') + '</div>')
            i = j; continue
        if s.startswith('- '):
            flush(); items = []
            while i < len(lines) and lines[i].strip().startswith('- '):
                items.append(lines[i].strip()[2:]); i += 1
            o.append('<ul class="dot">' + ''.join(f'<li>{inline(x)}</li>' for x in items) + '</ul>')
            continue
        if re.match(r'^\d+\. ', s):
            flush(); items = []
            while i < len(lines) and re.match(r'^\d+\. ', lines[i].strip()):
                items.append(re.sub(r'^\d+\. ', '', lines[i].strip())); i += 1
            o.append('<ol>' + ''.join(f'<li>{inline(x)}</li>' for x in items) + '</ol>')
            continue
        if re.fullmatch(r'\*\*[^*]+\*\*', s) and in_case:
            flush(); o.append(f'<h4>{html.escape(s[2:-2])}</h4>'); i += 1; continue
        if re.fullmatch(r'\*\*[^*]+\*\*', s) and not in_case and not para:
            # 判断のひと言(段落として独立した強調)
            o.append(f'<div class="key">{html.escape(s[2:-2])}</div>'); i += 1; continue
        para.append(s); i += 1
    flush(); close_case()
    return '\n'.join(o)

body = []
num = f'{chap:02d}'
photo = f'photos/ch{num}.jpg'
body.append(f'''<section class="cover">
<div class="series">住宅会社選びの参考書</div>
<div class="chap"><span class="lab">第{chap}章</span><span class="num">{num}</span></div>
<div class="photo">章扉の住宅写真（差し替え）<br>横長・明るい外観または室内</div>
<h1>{inline(chap_title)}</h1>
<div class="lead">{'<br>'.join(inline(x) for x in lead)}</div>
</section>''')

for name in order:
    b = sections[name]
    if name == '導入':
        first, rest = (b.split('\n', 1) + [''])[:2]
        if first.startswith('「'):
            body.append('<h2 class="sec"><span class="no">はじめに</span>' + inline(first) + '</h2>')
            b = rest
        else:
            body.append('<h2 class="sec"><span class="no">はじめに</span></h2>')
        body.append(render(b))
    elif re.match(r'\d+-\d+ ', name):
        no, t = name.split(' ', 1)
        flow = ' flow' if ('{flow}' in t or no in FLOW) else ''
        t = t.replace('{flow}', '').strip()
        body.append(f'<h2 class="sec{flow}"><span class="no">{no}</span>{inline(t)}</h2>')
        body.append(render(b))
    elif name == 'まとめ':
        items = [l.strip()[2:] for l in b.split('\n') if l.strip().startswith('- ')]
        body.append('<h2 class="sec"><span class="no">まとめ</span>第%d章で確認すること</h2><div class="summary"><ul>' % chap + ''.join(f'<li>{inline(x)}</li>' for x in items) + '</ul></div>')
    elif name == '章末チェックリスト':
        rows = [l for l in b.split('\n') if re.match(r'^\|\s*\d', l)]
        trs = ''
        for r in rows:
            c = [x.strip() for x in r.strip().strip('|').split('|')]
            trs += f'<tr><td class="no">{c[0]}</td><td class="item">{inline(c[1])}</td><td>{inline(c[2])}</td><td class="box">□</td><td class="box">□</td><td class="box">□</td></tr>'
        body.append('<h2 class="sec"><span class="no">チェックリスト</span>次の打ち合わせで確かめること</h2>'
                    '<p class="check-intro">候補の会社ごとにコピーして使ってください<br>「要確認」に印がついた項目は、次の打ち合わせで質問します</p>'
                    '<table class="check"><thead><tr><th>No.</th><th>確認項目</th><th>見るところ</th><th>はい</th><th>要確認</th><th>いいえ</th></tr></thead><tbody>' + trs + '</tbody></table>'
                    '<div class="memo">次の打ち合わせのメモ（会社名：　　　　　　　　　　日付：　　　　）' + '<div class="ln"></div>' * (3 if len(rows) <= 11 else 2) + '</div>')
    elif name.startswith('コラム'):
        paras = b.split('\n')
        nxt = ''
        if paras and paras[-1].startswith('次の章では'):
            nxt = paras.pop()
        ctitle = '会社の名前は、入り口にすぎません'
        while paras and not paras[0].strip():
            paras.pop(0)
        if paras and paras[0].startswith('### '):
            ctitle = paras.pop(0)[4:].strip()
        body.append(f'<div class="column"><div class="lab">建築士として伝えたいこと</div><h2>{inline(ctitle)}</h2>' + render('\n'.join(paras)) + '</div>')
        if nxt:
            body.append(f'<div class="next"><b>次の章へ</b>　{inline(nxt)}</div>')
    elif name.startswith('基準日'):
        items = [l.strip()[2:] for l in b.split('\n') if l.strip().startswith('- ')]
        body.append('<div class="basis"><b>基準日・出典</b><ul>' + ''.join(f'<li>{inline(x)}</li>' for x in items) + '</ul></div>')
    elif name.startswith('ワークシート'):
        rows = [l for l in b.split('\n') if l.startswith('|') and not re.match(r'^\|\s*-', l)]
        heads = [x.strip() for x in rows[0].strip('|').split('|')]
        items = [r.strip('|').split('|')[0].strip() for r in rows[1:]]
        stitle = name.split('｜', 1)[1].strip() if '｜' in name else '候補の住宅会社を整理するシート'
        EX3 = {
            '総額で説明してくれたか': ['本体価格のみ→総額は後日', '総額で説明あり', '総額で説明あり'],
            '標準仕様の理由（商品名）': ['「人気です」／商品名は後日', '商品名を即答／理由の説明あり', '商品名は即答／理由はあいまい'],
            '性能で暮らしがどう変わるかの説明': ['数値の説明のみ', '電気代の差まで説明', '冬の室温の実測を見せてもらった'],
            '得意なこと・苦手なこと': ['「何でもできます」', '間取りの提案が得意／工期は長め', '性能が得意／デザインは控えめ'],
            '設備のデメリットの説明': ['メリットのみ', '床暖房の使う期間まで説明', '交換費用の目安あり'],
            '「できない」と言われたこと・その理由': ['なし', 'バルコニーの大きな物置→構造の理由と代わりの案', 'なし'],
            '要望の理由を聞き返されたか': ['要望どおりの図面', '朝の動きを3時間聞かれた', '一部聞かれた'],
            '現場の見学と説明': ['見学できない（理由の説明なし）', '構造見学会で説明あり', '完成した家の見学のみ'],
            '正直に話し合えそうか（ひと言）': ['もう一度聞いてから', '言いにくいことも言ってくれた', '次は設計の方と話す'],
        }
        EX4 = {
            '担当者の名前・役職': ['営業（入社3年目）', '代表（一級建築士）', '営業課長'],
            '最初の打ち合わせで聞かれたこと': ['予算と希望の坪数', '朝の動き、休日の過ごし方、物の量', '家族構成と予算'],
            '担当者とわが家、どちらが多く話したか': ['担当者', 'わが家', '半々'],
            '説明されたデメリット': ['なし', '床暖房、全館空調の交換費用', '工期が長いこと'],
            '根拠を聞いたときの答え方': ['「大丈夫です」', '数字と資料で説明', '次回、書面で回答'],
            '書面でもらった約束': ['なし（口頭のみ）', '打ち合わせの記録をメールで', '見積もりの内訳'],
            '急かされた言葉と、その根拠': ['「今月中なら100万円値引き」根拠なし', 'なし', '「来月値上げ」書面で確認中'],
            '契約後の担当者（設計・現場監督）': ['未定', '同じ建築士が設計と現場', '設計は社内、監督は未定'],
            'この担当者に任せられそうか（ひと言）': ['もう少し比べたい', '言いにくいことも言ってくれた', '設計の方に会ってから'],
        }
        EX = EX3 if chap == 3 else EX4 if chap == 4 else {
            '会社のタイプ': ['ハウスメーカー', '工務店', '地域ビルダー'],
            '代表の出身（営業・設計・工事）': ['（大手のため確認せず）', '工事出身', '営業出身'],
            '間取りを描く人（建築士か）': ['営業担当→社内の設計部', '社長（一級建築士）', '設計担当（二級建築士）'],
            '現場を管理する人': ['工事課（担当未定）', '社長と現場監督1名', '現場監督（年間約20棟）'],
            '構造（鉄骨・木造など）とその理由': ['軽量鉄骨／会社の標準', '木造／構造計算で等級3', '木造／等級3は追加費用'],
            '標準の仕様で変えられる範囲': ['設備は指定の中から', 'ほぼ自由', '一部オプション'],
            'わが家の優先順位1位への答え': ['「家事動線」：型の中で提案', '朝の動きを3時間聞かれた', '標準プランを提案'],
            '完成保証の有無と費用': ['会社の保証あり', '加入できる／約30万円', '要確認'],
            '気になったこと・次に聞くこと': ['設計者と話せるか', '工期は何か月か', '等級3の費用の内訳'],
        }
        ex = ''.join('<tr><th>%s</th>%s</tr>' % (inline(it), ''.join(f'<td>{inline(v)}</td>' for v in EX.get(it, ['', '', '']))) for it in items)
        blank = ''.join(f'<tr><th>{inline(it)}</th><td></td><td></td><td></td></tr>' for it in items)
        th = ''.join(f'<th>{inline(h)}</th>' for h in heads)
        body.append(f'<div class="sheet-title"><span class="badge">WORKSHEET 0{chap}</span>{stitle}</div>'
                    '<div class="sheet-sub">記入例｜比較のための例です。実在の会社ではありません</div>'
                    f'<table class="sheet example"><thead><tr>{th}</tr></thead><tbody>{ex}</tbody></table>')
        body.append(f'<div class="sheet-title">{stitle}</div>'
                    '<div class="sheet-sub">記入用｜話を聞いた日に、その場で書き込みます</div>'
                    f'<table class="sheet"><thead><tr>{th}</tr></thead><tbody>{blank}</tbody></table>')

doc = f'''<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><title>第{chap}章 {html.escape(chap_title)}</title>
<!--FONTS-->
<link rel="stylesheet" href="series.css">
<style>@page {{ @top-right {{ content: "第{chap}章　{chap_title}"; }} }}</style>
</head><body>
{chr(10).join(body)}
</body></html>'''
open(out, 'w', encoding='utf-8').write(doc)
print('wrote', out)
