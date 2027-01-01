"""해설서·공시 FAQ에서 규정 book으로 건 링크를 점검한다. 읽기만 하며 매뉴얼웍스도 파일도 고치지 않는다(--저장으로 준 보고서만 쓴다)

python -X utf8 연결점검.py 영향 [--예정] [--저장 <보고서.md>]
    반영본(book에 마지막으로 넣은 내용)과 새로 받은 규정을 견줘, 바뀐 조문을 인용하는 해설서·FAQ 단락을 찾는다.
    **반영본을 저장(--반영)하기 전에 실행한다.** 저장한 뒤에는 견줄 것이 없어 아무것도 나오지 않는다.
    --저장: 보고서와 같은 이름의 .json도 만든다(바뀐조문, 인용. 정도 0 = 링크를 고쳐야 할 수 있음, 1 = 내용 바뀜, 2 = 윗글이 바뀌었거나 새로 생김)
    --예정: 현행판 대신 시행 전인 개정판(규정조문/…_시행예정.html)과 견준다. 시행일 전에 미리 볼 때 쓴다
python -X utf8 연결점검.py 링크
    지금 공개된 해설서·FAQ의 규정 링크가 지금 공개된 규정 book의 어느 단락으로 가는지 본다. 문제가 있으면 종료 코드 1
python -X utf8 연결점검.py 공개본
    로그인하지 않은 규정 book의 모든 장을 공유페이지의 JSON과 견준다(단락 수, 글자, book 안의 조문 링크). 다르면 종료 코드 1

모두 --유가를 붙이면 유가증권시장을 본다(붙이지 않으면 코스닥)

링크는 공개된 전자해설서와 FAQ에서 새로 읽는다. 링크 없이 글로만 인용한 곳은 그 시장의 데이터활용/data/조문인용.csv에서 찾는다(도구/실행.py 데이터로 갱신)
"""
import sys, re, csv, json, time, difflib, collections, datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / '.claude/skills/manualworks-edit/scripts')]
import mw, 규정조문_매뉴얼웍스 as rb

_get = mw.get
def get(u):
    """접속이 잠깐 끊기면 두 번까지 다시 받는다"""
    for n in range(3):
        try: return _get(u)
        except OSError as e:
            if n == 2 or getattr(e, 'code', 0) in (403, 404): raise
            time.sleep(3 * (n + 1))
mw.get = get

SLUG, MK, BOOKS, CITES, LIST = {
    '코스닥': ('kosdaq_rule', '코스닥시장 ', [('해설서', 'kosdaq_disclosure'), ('공시 FAQ', 'kosdaq_disclosure_qna')],
             ROOT / 'KOSDAQ/2027년1월판/데이터활용/data/조문인용.csv', ROOT / 'KOSDAQ/2027년1월판/웹반영/규정연결/링크목록.csv'),
    '유가': ('kospi_rule', '유가증권시장 ', [('업무해설서', 'kospi_disclosure'), ('실무사례', 'kospi_disclosure_qna')],
            ROOT / 'KOSPI/데이터활용/data/조문인용.csv', ROOT / 'KOSPI/규정연결/링크목록.csv')}[rb.MARKET]
short = lambda r: r.replace('코스닥시장 ', '').replace('유가증권시장 ', '유가 ')
z = lambda s: re.sub(r'\s+', '', s)
NOTE = re.compile(r'\s*[<\[〈](?:(?:개정|신설|본조신설|전문개정|제목개정|종전)[^>\]〉]*|[\d.,\s]+)[>\]〉]')   # <개정 2013. 2. 22.>, <2013. 2. 22.> 같은 개정일 표시
core = lambda s: z(NOTE.sub('', s))
gone = lambda s: bool(re.fullmatch(r'(?:제\d+조(?:의\d+)?|[①-⑳]|\d+(?:의\d+)?\.|[가-하]\.)?\(?삭제\)?', core(s)))   # "4. 삭제 <2013. 2. 22.>"
ODD = []   # 규정 book으로 가지만 조문 주소(#…)가 없거나 옛 책 주소를 쓰는 링크가 든 단락
skip = lambda i: re.match(r'note|(?:.*-)?(?:amend|forms-guide)$|(?:.*-)?jeol-\d+$', i)
base = lambda i: re.sub(r'(?:-(?:t|l|table)\d+)+$', '', i)   # 6-1-2-l1, 53-t0처럼 줄을 나눈 단락은 그 조문으로 본다
MOK = {v: k for k, v in rb.MOK.items()}


def reg_of(a): return max((r for r in rb.BOOKS if a.startswith(rb.BOOKS[r]['pre'])), key=lambda r: len(rb.BOOKS[r]['pre']))
def bare(a): return a[len(rb.BOOKS[reg_of(a)]['pre']):]
def jo(a):
    """그 조문이 속한 조의 주소. 부칙은 b2343-5까지"""
    p = rb.BOOKS[reg_of(a)]['pre']; s = a[len(p):].split('-'); return p + '-'.join(s[:2] if s[0][0] == 'b' or s[0] in ('table', 'form') else s[:1])
def ko(a):
    """listing-54-1-13_2 → 상장규정 제54조제1항제13호의2"""
    n = short(reg_of(a)); s = bare(a).split('-'); u = lambda x, k: '제' + x.split('_')[0] + k + ('의' + x.split('_')[1] if '_' in x else '')
    if s[0] in ('table', 'form'): return f"{n} {'별표' if s[0] == 'table' else '서식'} {'-'.join(s[1:]).replace('_', '의')}"
    t = ''
    if re.match(r'b\d', s[0]): t = f"부칙 제{s.pop(0)[1:].replace('_', '-')}호 "
    for x, k in zip(s, ('조', '항', '호')): t += u(x, k) if x != '0' else ''
    if len(s) > 3: t += ' ' + MOK.get(s[3], s[3]) + '목' if s[3] != '0' else ''
    for x in s[4:]: t += f'({MOK.get(x, x)})'
    return f'{n} {t}'.strip()


class Rule:
    """규정 하나 이상의 내용. own[주소] = 그 단락의 글, order = 나온 차례"""
    def __init__(s): s.own = {}; s.alias = set()
    def add(s, i, t):
        if skip(i): return
        b = base(i); s.own[b] = f'{s.own[b]} {t}' if b in s.own else t; s.alias.add(b)
    def els(s, chs):
        for c in chs:
            for e in c['els']: s.add(e['id'], rb.plain(e['content']))
        return s
    def under(s, a): return [k for k in s.own if k == a or k.startswith(a + '-')]
    def sub(s, a): return ' '.join(s.own[k] for k in s.under(a))


def links():
    """공개된 해설서·FAQ의 규정 링크 [{책, 장, id, url, 글, 주소}]와 단락의 글 {id: 글}"""
    R = []; T = {}
    for name, slug in BOOKS:
        for p, j in mw.chapters(mw.book(slug)[1]):
            for i, t, x, h in mw.rows(j):
                T[i] = x; seen = 0
                for m in re.finditer(rf'<a\b[^>]*href="[^"#]*/{SLUG}#([^"]+)"[^>]*>(.*?)</a>', h, re.S):
                    seen += 1; R.append({'책': name, '장': p, 'id': i, 'url': f'{mw.S}/r/a/{slug}/{i}', '글': mw.text(m[2]).replace('\xa0', ' '), '주소': m[1]})
                if len(re.findall(r'href="[^"]*/(?:%s|kosdaq_disclosure_rule)\b' % SLUG, h)) != seen: ODD.append(f'{name} {p} {mw.S}/r/a/{slug}/{i}')
    return R, T


def cites(L):
    """링크 없이 글로만 인용한 곳. 같은 단락에 같은 조문으로 가는 링크가 있으면 뺀다"""
    have = {(l['id'], l['주소']) for l in L}; R = {}
    if not CITES.exists(): print(f'!! {CITES}이 없어 링크 없는 인용은 찾지 못함'); return []
    for r in csv.DictReader(CITES.open(encoding='utf-8-sig')):
        g = rb.BOOKS.get(MK + r['법령'])
        if not g or not r['조']: continue
        u = lambda x: x.replace('의', '_') or '0'
        s = [u(r['조']), u(r['항']), u(r['호']), rb.MOK.get(r['목'], '0')]
        while s[-1] == '0': s.pop()
        a = g['pre'] + '-'.join(s)
        if (r['단락id'], a) in have: continue
        R[r['단락id'], a] = {'책': r['책'], '장': r['장'], 'id': r['단락id'], 'url': r['url'], '글': r['조문'], '주소': a, '없음': '각주' if r['위치'] == '각주' else '링크 없음', '추정': r['확정'] != 'Y'}
    return list(R.values())


def diff(x, y, w=3):
    """낱말 단위로 견준 바뀐 곳"""
    x, y, o = x.split(), y.split(), []
    for t, i, j, m, n in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if t != 'equal': o.append(f"…{' '.join(x[max(0, i - w):i])} [{' '.join(x[i:j]) or '없음'} → {' '.join(y[m:n]) or '없음'}] {' '.join(x[j:j + w])}…")
    return o


def moved(a, old, new):
    """a의 옛 내용이 새 규정의 다른 주소로 옮겨 갔으면 (주소, 비슷한 정도)"""
    strip = lambda s: re.sub(r'^(?:제\d+조(?:의\d+)?|[①-⑳]|\d+(?:의\d+)?\.|[가-하]\.)', '', core(s)); x = strip(old.sub(a))
    if len(x) < 12: return None
    g, depth = reg_of(a), bare(a).count('-'); best = (0, '')
    for k in new.own:
        if k == a or reg_of(k) != g or bare(k).count('-') != depth: continue
        if core(old.sub(k)) == core(new.sub(k)): continue   # 원래 비슷했던 조문은 옮겨 간 곳이 아니다
        y = strip(new.sub(k)); m = difflib.SequenceMatcher(None, x, y, autojunk=False)
        if m.real_quick_ratio() > max(.8, best[0]) and m.quick_ratio() > max(.8, best[0]): best = max(best, (m.ratio(), k))
    return (best[1], best[0]) if best[0] > .8 else None


def judge(a, old, new, chg):
    """조문 a를 인용한 곳을 다시 봐야 하는지. (급한 정도, 까닭) 또는 None"""
    o, n = a in old.alias, a in new.alias
    if not o and not n: return None
    if o and not n: m = moved(a, old, new); return 0, '없어진 조문' + (f' → {ko(m[0])}(`{m[0]}`)로 옮긴 듯함 {m[1]:.0%}' if m else '')
    if not o: return 2, '새로 생긴 조문'
    if gone(new.own[a]) and not gone(old.own[a]): m = moved(a, old, new); return 0, '"삭제"로 바뀐 조문' + (f' → {ko(m[0])}(`{m[0]}`)로 옮긴 듯함 {m[1]:.0%}' if m else '')
    in_ = [k for k in chg if k == a or k.startswith(a + '-')]
    if in_:
        x, y = core(old.sub(a)), core(new.sub(a))
        same = difflib.SequenceMatcher(None, x, y, autojunk=False).ratio(); m = moved(a, old, new) if same < .95 else None
        if m and m[1] > same + .1: return 0, f'번호는 같은데 다른 내용이 됨 → 옛 내용은 {ko(m[0])}(`{m[0]}`)로 옮긴 듯함 {m[1]:.0%}'
        if same < .4: return 0, '번호는 같은데 내용이 거의 다 바뀜'
        return 1, '내용 바뀜' if a in in_ else '아래 항·호·목이 바뀜: ' + ', '.join(ko(k).split(' ', 1)[1] if ' ' in ko(k) else k for k in in_[:4]) + (f' 등 {len(in_)}곳' if len(in_) > 4 else '')
    up = [k for k in chg if a.startswith(k + '-')]
    return (2, f'윗글이 바뀜: {ko(up[-1])}') if up else None


def impact(soon, out):
    meta = json.loads((ROOT / '규정조문/원문/목록.json').read_text(encoding='utf8')); old, new, regs = Rule(), Rule(), []
    for reg in rb.BOOKS:
        f = reg.replace(' ', '_'); snap = json.loads((rb.SNAP / (f + '.json')).read_text(encoding='utf8')); old.els(snap['chs'])
        src = ROOT / '규정조문' / f'{f}_시행예정.html'; plan = soon and src.exists() and any(e['규정'] == reg and e['예정'] for e in meta['판'])
        if not plan: src = ROOT / '규정조문' / f'{f}.html'
        new.els(rb.build(src, reg, meta['받은날']))
        regs.append(f"{short(reg)}{'(시행 예정판)' if plan else ''}")
    if soon and not any('예정판' in r for r in regs): print('시행 전인 개정판이 없어 현행판과 견줌')
    keys = list(dict.fromkeys([*new.own, *old.own])); chg = [k for k in keys if core(old.own.get(k, '')) != core(new.own.get(k, ''))]
    only = sum(z(old.own.get(k, '')) != z(new.own.get(k, '')) for k in keys) - len(chg)
    P = [f'# 개정된 조문을 인용하는 해설서·FAQ 단락', '', f"법무포털에서 받은 날 {meta['받은날']}, 만든 날 {datetime.date.today()}. 반영본과 견준 규정: {', '.join(regs)}.", '']
    if not chg: print('\n'.join(P)); print('바뀐 조문 없음' + (f'(개정일 표시만 바뀐 단락 {only}개)' if only else '') + '. 이미 --반영했다면 견줄 것이 없는 상태다'); return
    L, T = links(); C = cites(L); H = collections.defaultdict(dict)
    for l in L + C:
        r = judge(l['주소'], old, new, chg)
        if r: H[jo(l['주소'])].setdefault((l['책'], l['장'], l['id'], l['url']), []).append((*r, l))
    J = list(dict.fromkeys(jo(k) for k in chg)); n0 = [x for d in H.values() for v in d.values() for x in v]
    P += [f'- 바뀐 조 {sum(not bare(j).startswith("b") for j in J)}개와 부칙(단락 모두 {len(chg)}개). 개정일 표시만 바뀐 단락 {only}개는 뺐다.',
          f"- 다시 볼 인용 {len(n0)}건: 링크 {sum('없음' not in x[2] for x in n0)}건, 링크 없이 글로만 인용 {sum('없음' in x[2] for x in n0)}건. 단락으로는 {len({k[2] for d in H.values() for k in d})}개",
          f"- **링크를 고쳐야 할 수 있는 것 {sum(x[0] == 0 and '없음' not in x[2] for x in n0)}건**(없어지거나 옮긴 조문)", f'- 인용한 곳이 없는 바뀐 조 {sum(j not in H and not bare(j).startswith("b") for j in J)}개(부칙 제외)', '']
    for j in sorted(H, key=lambda j: (keys.index(j) if j in keys else 1e9)):
        t = new.own.get(j) or old.own.get(j, ''); P += [f"## {short(reg_of(j))} {NOTE.sub('', t)[:60]}", '', '바뀐 내용', '']
        for k in chg:
            if jo(k) != j: continue
            a, b = NOTE.sub('', old.own.get(k, '')), NOTE.sub('', new.own.get(k, '')); d = diff(a, b)
            m = moved(k, old, new) if a and b and difflib.SequenceMatcher(None, core(a), core(b), autojunk=False).ratio() < .8 else None
            if m: P.append(f'- 번호 옮김: 옛 {ko(k)}의 내용이 {ko(m[0])}(으)로 간 듯함 {m[1]:.0%}')
            if not a: P.append(f'- 신설 {ko(k)}: {b[:200]}')
            elif not b: P.append(f'- 없어짐 {ko(k)}: {a[:200]}')
            elif len(d) > 6 or sum(map(len, d)) > 500: P += [f'- 바뀜 {ko(k)}', f'  - 전: {a[:400]}', f'  - 후: {b[:400]}']
            else: P.append(f"- 바뀜 {ko(k)}: {' / '.join(d)}")
        P += ['', '인용한 곳', '']
        for (bk, ch, i, u), v in sorted(H[j].items(), key=lambda x: min(y[0] for y in x[1])):
            P.append(f'- {bk} {ch} [{i}]({u})')
            for lv, why, l in sorted(v, key=lambda x: x[0]):
                P.append(f"  - {'**' if lv == 0 else ''}{l['글']}: {why}{'**' if lv == 0 else ''}" + (f" ({l['없음']}{', 규정 이름은 추정' if l['추정'] else ''})" if '없음' in l else ''))
        P.append('')
    left = [j for j in J if j not in H]
    if left: P += ['## 인용한 곳을 찾지 못한 바뀐 조', '', ', '.join(ko(j) for j in left), '']
    if out:
        out = Path(out); out.parent.mkdir(parents=True, exist_ok=True); out.write_text('\n'.join(P), encoding='utf8')
        kind = lambda k: '신설' if k not in old.own else '없어짐' if k not in new.own else '바뀜'
        D = {'받은날': meta['받은날'], '만든날': str(datetime.date.today()), '예정판': soon, '규정': regs,
             '바뀐조문': [{'주소': k, '조': jo(k), '조문': ko(k), '구분': kind(k), '전': old.own.get(k, ''), '후': new.own.get(k, '')} for k in chg],
             '인용': [{'조': j, '주소': l['주소'], '조문': ko(l['주소']), '정도': lv, '까닭': why, '책': l['책'], '장': l['장'], '단락id': l['id'], 'url': l['url'], '연결': l.get('없음', '링크'), '추정': l.get('추정', False)}
                    for j in H for v in H[j].values() for lv, why, l in v]}
        out.with_suffix('.json').write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding='utf8')
        print('\n'.join(P[:9])); print('보고서', out, '와 같은 이름의 .json')
    else: print('\n'.join(P))


def text_ok(t, a):
    """링크 글자의 조·항·호·목이 주소와 맞는지. 글자에 없는 단위는 보지 않는다"""
    s = (bare(a).split('-') + ['0'] * 5)[:5]; f = lambda m: m[1] + (f'_{m[2]}' if m[2] else ''); t = z(t)
    if s[0] in ('table', 'form') or s[0][0] == 'b': return True
    for k, i in (('조', 0), ('항', 1), ('호', 2)):
        m = re.search(rf'제?(\d+){k}(?:의(\d+))?', t)
        if m and f(m) != s[i]: return False
    m = re.search(r'([가-하])목', t); return not m or rb.MOK[m[1]] == s[3]


def check():
    I = mw.book(SLUG)[1]; live = Rule()
    with ThreadPoolExecutor(2) as ex:
        a, b = ex.submit(links), ex.submit(mw.chapters, I); (L, _), C = a.result(), b.result()
    for _, j in C:
        for e in j.get('elements', []):
            if e.get('contextId'): live.add(e['contextId'], mw.text(e['html']))
    bad = collections.defaultdict(list)
    for l in L:
        if l['주소'] not in live.alias: bad['없는 조문으로 감'].append(l)
        else:
            if gone(live.own[l['주소']]): bad['"삭제"로 표시된 조문으로 감'].append(l)
            if not text_ok(l['글'], l['주소']): bad['글자와 주소가 다름'].append(l)
    print(f"규정 링크 {len(L)}건({', '.join(f'{k} {v}건' for k, v in collections.Counter(l['책'] for l in L).items())}), 규정 book {len(C)}개 장 {len(live.alias)}개 주소와 견줌")
    if LIST.exists():
        k = lambda r: (r['책'], r['원본단락'], z(r['조문']), r['링크주소'].split('#')[1]); W = collections.Counter(k(r) for r in csv.DictReader(LIST.open(encoding='utf-8-sig')) if '웹 반영' in r['상태'] and f'/{SLUG}#' in r['링크주소'])   # 다른 시장 book으로 가는 링크는 견주지 않는다
        N = collections.Counter((l['책'], l['id'], z(l['글']), l['주소']) for l in L)
        for n, D in (('링크목록.csv에는 있는데 공개본에 없음', W - N), ('공개본에는 있는데 링크목록.csv에 없음', N - W)):
            if D: print(f'(참고) {n} {sum(D.values())}건: 다른 사람이 고쳤거나 목록이 옛것'); [print('   ', *x) for x in list(D)[:20]]
    for n, v in bad.items():
        print(f'\n!! {n} {len(v)}건')
        for l in v: print(f"  {l['글']} → {l['주소']} | {l['책']} {l['장']} {l['url']}")
    if ODD: print(f'\n!! 조문 주소가 없거나 옛 책 주소를 쓰는 규정 링크가 든 단락 {len(ODD)}개'); [print('  ', x) for x in ODD]
    if not bad and not ODD: print('문제 있는 링크 없음')
    return bool(bad or ODD)


def public():
    """로그인하지 않은 화면의 모든 장을 매뉴얼웍스에 넣은 JSON과 견준다. 손으로 넣은 그림은 JSON에 없으므로 뺀다"""
    P = ROOT / '공유페이지' / (rb.KOSPI if rb.MARKET == '유가' else rb.KOSDAQ)['dir']
    if not (P / 'items.json').exists(): sys.exit(f'{P}가 없음. SKILL.md의 "시작하기 전에"대로 데이터 저장소를 먼저 받는다')
    I = mw.book(SLUG)[1]; K = [i['name'].split()[0] for i in json.loads((P / 'items.json').read_text('utf8'))['items']]; href = lambda h: re.findall(r'href="[^"]*#([\w-]+)"', h)
    def one(k):
        a = json.loads((P / f'{k}.json').read_text('utf8'))['elements']; c = mw.chapter(I, k).get('elements', []); b = [e for e in c if e['type'] != 'image']
        if len(b) < len(c): a = [x for x in a if z(rb.plain(x['content'])) != '[그림]']   # 그림을 넣고 JSON은 아직 다시 올리지 않은 장
        t = [(x['id'], rb.plain(x['content'])[:40]) for x, y in zip(a, b) if z(rb.plain(x['content'])) != z(rb.plain(y['html']))]; u = [x['id'] for x, y in zip(a, b) if href(x['content']) != href(y['html'])]
        return k, len(a), len(b), t, u
    with ThreadPoolExecutor(3) as ex: D = list(ex.map(one, K))
    bad = [d for d in D if d[1] != d[2] or d[3] or d[4]]; print(f'장 {len(D)}개, 단락 {sum(d[1] for d in D)}개, 다른 장 {len(bad)}개')
    for k, n, m, t, u in bad: print(f'  {k}: 단락 {n}/{m}, 글자가 다른 곳 {len(t)} {t[:2]}, 링크가 다른 곳 {len(u)} {u[:3]}')
    return bool(bad)


if __name__ == '__main__':
    A = sys.argv[1:]
    if A[:1] == ['영향']: impact('--예정' in A, A[A.index('--저장') + 1] if '--저장' in A else '')
    elif A[:1] == ['링크']: sys.exit(check())
    elif A[:1] == ['공개본']: sys.exit(public())
    else: print(__doc__)
