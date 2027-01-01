"""규정조문/의 페이지를 매뉴얼웍스 '외부 시스템 > API'가 읽는 JSON으로 바꾸고, book에 마지막으로 넣은 내용과 견줘 반영 계획을 보여준다
반영하는 절차: .claude/skills/rule-book-update/SKILL.md. 대상 규정은 아래 BOOKS에 적는다
결과: 공유페이지/<폴더>/ch1.json …(장마다), elements.json(전체, 업데이트용), items.json(아이템 목록), patch-1.json …(신설 단락 묶음, 가져오기용)
  서버가 붙이는 ?item=은 정적 페이지에서 무시된다. 그래서 가져올 때는 API 단락 URL을 patch나 장 파일로, 평소에는 elements.json으로 둔다
아이디: 조-항-호-목-세목. 제6조의2 = 6_2, 제6조제1항제2호나목(3) = 6-1-2-na-3, 그 아래 (가) = 6-1-2-na-3-ga,
  항이 없는 조의 제1호 = 18-0-1, 부칙 제2343호 제5조 = b2343-5, 조가 없는 부칙의 제2항 = b11-0-2
  한 book에 규정이 여럿이라 공시규정이 아닌 규정은 앞머리(BOOKS의 pre)를 붙인다: disc-sub-21-2, listing-sub-30-1-1, 별표 1 = disc-sub-table-1, 서식 = disc-sub-form-1
구성: 부 하나가 규정 하나다. 편 이름은 장 제목 앞("제2편 제1장 …")과 맨 위 안내에 적는다
그림: 외부 시스템으로 넣지 않고 편집기에서 그림 단락으로 넣는다. 넣은 그림은 아래 FIG에 적는다. FIG에 있는 그림은 반영본에만 image로 남고 JSON에서는 빠지므로 업데이트해도 "[그림]" 글자로 되돌아가지 않는다
들여쓰기: 가져오기 옵션에 없어서 내용에 인라인 스타일을 넣는다. 단락 안의 줄바꿈은 사라지므로 단락을 나눈다
실행: python -X utf8 규정조문_매뉴얼웍스.py          반영 계획만 보여준다(파일을 바꾸지 않는다)
      python -X utf8 규정조문_매뉴얼웍스.py --만들기   공유페이지의 JSON을 새로 만든다
      python -X utf8 규정조문_매뉴얼웍스.py --반영     매뉴얼웍스에 모두 넣고 확인한 뒤, 지금 내용을 반영본으로 저장한다(--반영=코스닥시장_공시규정 처럼 규정 하나만도 된다)
      모두 --유가를 붙이면 유가증권시장 book을 다룬다(붙이지 않으면 코스닥).
      python -X utf8 규정조문_매뉴얼웍스.py --유가 --준비   공개 폴더가 아니라 규정조문/준비/<폴더>에 만든다(공개하기 전에 검사할 때)
      --날짜갱신을 붙이면 개정이 없어도 장마다 맨 위 안내의 가져온 날을 새로 받은 날로 바꾼다(모든 장을 업데이트해야 한다)"""
import difflib, hashlib, html, json, re, sys
from pathlib import Path
from bs4 import BeautifulSoup, NavigableString

R = Path(__file__).parent; 
KOSDAQ = {'book': '541206ab686d5b58', 'api': '5cd58cc2331b3728', 'dir': 'mw-test'}   # "코스닥시장 규정" book: 아이디(본칙으로 가는 링크에도 쓴다), 외부 API 아이디, 공유페이지 안의 폴더
KOSPI = {'book': '3577236bb4534f7f', 'api': 'adc49a93392b68ee', 'dir': 'kospi-rule'}   # "유가증권시장 규정" book. 코스닥과 따로 만들었다
MARKETS = {'코스닥': {   # 규정: book, 아이템 이름 앞부분, 주소 앞머리. book에 넣은 순서대로 적는다. 같은 시장의 규정끼리는 조문 링크가 이어진다
    '코스닥시장 공시규정': {**KOSDAQ, 'item': 'kosdaq-disclosure', 'pre': ''},
    '코스닥시장 공시규정 시행세칙': {**KOSDAQ, 'item': 'kosdaq', 'pre': 'disc-sub-'},
    '코스닥시장 상장규정': {**KOSDAQ, 'item': 'kosdaq', 'pre': 'listing-'},
    '코스닥시장 상장규정 시행세칙': {**KOSDAQ, 'item': 'kosdaq', 'pre': 'listing-sub-'},
}, '유가': {
    '유가증권시장 공시규정': {**KOSPI, 'item': 'kospi', 'pre': ''},
    '유가증권시장 공시규정 시행세칙': {**KOSPI, 'item': 'kospi', 'pre': 'disc-sub-'},
    '유가증권시장 상장규정': {**KOSPI, 'item': 'kospi', 'pre': 'listing-'},
    '유가증권시장 상장규정 시행세칙': {**KOSPI, 'item': 'kospi', 'pre': 'listing-sub-'},
}}
MARKET = '유가' if '--유가' in sys.argv else '코스닥'
BOOKS = MARKETS[MARKET]
BOOK = PRE = ''   # build()가 처리 중인 book과 앞머리
PAGE = {}   # 다른 규정 페이지에 있는 주소(링크할 때 확인)
SNAP = R / '규정조문/매뉴얼웍스_반영본'
MOK = dict(zip('가나다라마바사아자차카타파하', 'ga na da ra ma ba sa a ja cha ka ta pa ha'.split()))
DEEP = {'hang': 0, 'txt': 0, 'ho': 1.5, 'mok': 3, 'dan': 4.5}   # 들여쓰기(em). (가)(나)는 6
FIG = {   # 편집기에서 손으로 넣은 그림: (주소, 그림 내용의 sha1 앞 12자) → 매뉴얼웍스 단락 아이디. 법무포털의 그림이 바뀌면 sha1이 달라져 다시 "넣어야 할 그림"으로 나온다
    '코스닥': {('listing-b1977-8-l1', 'e439808bae8b'): 'b156effd104a914b'},
    '유가': {('listing-b1852-3-l1', '4aa7916c48ee'): '5d6df6072cde9150'},
}
served = lambda els: [e for e in els if e['type'] != 'image']   # 공개 JSON에 넣을 단락
esc = lambda s: html.escape(s, quote=False)
pad = lambda c, em: f'<span style="display:block;margin-left:{em:g}em">{c}</span>' if em else c
plain = lambda c: html.unescape(re.sub(r'<[^>]+>', '', c))


def alias(i, pre=None):
    """제6조의2-제1항-제2호-나목-(3) → 6_2-1-2-na-3"""
    m = re.fullmatch(r'(?:부칙-제([\d-]+)호)?-?(?:제(\d+)조(?:의(\d+))?)?(?:-?제(\d+)항)?(?:-?제(\d+)호(?:의(\d+))?)?(?:-?([가-하])목)?(?:-?\((\d+)\))?', i)
    assert m and i, i
    bu, jo, jb, hang, ho, hb, mok, dan = m.groups()
    seg = [(jo or '0') + (f'_{jb}' if jb else ''), hang or '0', (ho or '0') + (f'_{hb}' if hb else ''), MOK[mok] if mok else '0', dan or '0']
    while seg and seg[-1] == '0': seg.pop()
    return (PRE if pre is None else pre) + '-'.join(([f"b{bu.replace('-', '_')}"] if bu else []) + seg)


def page_ids(f):
    if f not in PAGE: PAGE[f] = set(re.findall(r' id="([^"]+)"', (R / '규정조문' / f).read_text(encoding='utf8')))
    return PAGE[f]


def inline(n, ids):
    if isinstance(n, NavigableString): return esc(str(n))
    if n.name == 'button': return ''
    if n.name == 'img': return '[그림]'
    k = ''.join(inline(c, ids) for c in n.children)
    if n.name == 'br': return '\n'
    if n.name == 'i': return f'<small>{k}</small>' if k.strip() else k
    if n.name == 'a':
        h = n['href']
        nx = str(n.next_sibling or '')   # 법무포털이 낱말의 일부나 일반 명사에 잘못 건 법령 링크는 뺀다: [법]령, [법]률, [영]위, [영]어, [법률]
        if k == '법률' or k == '법' and nx.startswith(('령', '률')) or k == '영' and nx.startswith(('위', '어', '문', '이거나', '입', '리')): return k
        if h.startswith('http'): return f'<a class="link" href="{html.escape(h)}">{k}</a>'
        if h[1:] in ids and h[0] == '#': return f'<a class="link" href="/r/document/always_present/{BOOK}#{alias(h[1:])}">{k}</a>'
        f, _, i = h.partition('#'); o = BOOKS.get(f.removesuffix('.html').replace('_', ' '))
        if o and i and i in page_ids(f): return f'<a class="link" href="/r/document/always_present/{o["book"]}#{alias(i, o["pre"])}">{k}</a>'
    return k


def table(t, ids):
    """첫 행을 머리 행으로 하는 매뉴얼웍스 표"""
    rows = []
    for k, tr in enumerate(t.find_all('tr')):
        tag = 'td' if k else 'th'; cells = ''
        for c in tr.find_all(['td', 'th']):
            sp = ''.join(f' {a}="{c[a]}"' for a in ('colspan', 'rowspan') if c.get(a))
            cells += f'<{tag}{sp}><div>' + '<br />'.join(inline(d, ids).strip() for d in c.find_all('div', recursive=False) or [c]) + f'</div></{tag}>'
        rows.append(f'<tr>{cells}</tr>')
    return f'<table><caption></caption><thead>{rows[0]}</thead><tbody>{"".join(rows[1:])}</tbody></table>'


def form_id(t):
    """[별표 2의2] → table-2_2, [별지 제10호의2 서식] → form-10_2, [공시서식 4-1] → form-4-1"""
    m = re.match(r'\[(별표|별지|공시서식|서식)\s*(?:제)?\s*(\d+)?(?:호)?(?:의\s*(\d+))?(?:-(\d+))?(?:호)?\s*(?:서식)?\s*\]', t); assert m, t
    return PRE + ('table-' if m[1] == '별표' else 'form-') + (m[2] or '0') + (f'_{m[3]}' if m[3] else '') + (f'-{m[4]}' if m[4] else '')


def build(src, reg, got):
    """장 목록 [{key, part, title, els}]. got은 법무포털에서 가져온 날(2026-12-30)로, 장마다 맨 위 안내에 시행일·규정 번호와 함께 적는다"""
    global BOOK, PRE
    BOOK, PRE = BOOKS[reg]['book'], BOOKS[reg]['pre']
    main = BeautifulSoup(src.read_text(encoding='utf8'), 'html.parser').main; info = main.find(class_='m').p.get_text(); main.find(class_='m').decompose()
    kd = lambda t: '{}년 {}월 {}일'.format(*map(int, re.findall(r'\d+', t)[:3]))
    notice = f'{kd(got)} <a class="link" href="https://rule.krx.co.kr">KRX 법무포털(rule.krx.co.kr)</a>에서 가져온 {esc(reg)}({kd(info.split("시행일")[1])} 시행, {re.search(r"규정 제[0-9-]+호", info)[0]})입니다. 효력이 있는 원문은 법무포털에서 확인하세요.'
    for b in main.find_all('button'): b.decompose()
    ids = {x['id'] for x in main.find_all(id=True)}; chs = []; part = ''; notes = []; bu = None
    split = lambda t: (re.sub(r'\s*[<\[](?:개정|신설|본조신설|전문개정).*$', '', t), (re.search(r'[<\[](?:개정|신설|본조신설|전문개정).*$', t) or [''])[0])

    def add(i, typ, c, al=False): chs[-1]['els'].append({'id': i, 'type': typ, 'content': c, **({'option': {'alias': i}} if al else {})})
    def chapter(title, key=None):
        key = PRE + (key or f'ch{len(chs) + 1}'); name, note = split(title); pn = re.match(r'(제\d+편)\s*(.*)', part)
        inside = pn and name != part   # 편 아래의 장
        chs.append({'key': key, 'part': reg, 'title': f'{pn[1]} {name}' if inside else name, 'els': []}); n = 'note' if key == 'ch2' else f'note-{key}'
        add(n, 'normal', notice + (f' 이 장은 {pn[1]} “{esc(pn[2])}”에 속합니다.' if inside else ''), True)
        if note: notes.append(f'{re.match(r"제[0-9]+[편장](의[0-9]+)?", name)[0]} {note}')
        if notes: add(f'{key}-amend', 'normal', f'<small>{esc(" ".join(notes))}</small>')
        notes.clear()
    def para(d, base, k, first=''):
        """단락 하나를 줄과 표에서 나눠 넣는다"""
        em = DEEP[d['class'][0]]; b = alias(d['id']) if d.get('id') else first; buf = ''; n = 0
        def flush():
            nonlocal buf, n
            for x in [re.sub(r'[ \t\xa0]+', ' ', y).strip() for y in buf.split('\n')]:
                if not x: continue
                m = re.match(r'\(([가-하])\)', x)
                if not n: add(b or f'{base}-t{k}', 'normal', pad(x, em), bool(b))
                elif m and b: add(f'{b}-{MOK[m[1]]}', 'normal', pad(x, em + 1.5), True)
                else: add(f'{b or f"{base}-t{k}"}-l{n}', 'normal', pad(x, em))
                n += 1
            buf = ''
        for c in d.children:
            tb = c if getattr(c, 'name', '') == 'table' else c.find('table') if getattr(c, 'name', '') == 'div' else None
            if tb: assert tb.get_text() == c.get_text(); flush(); add(f'{b or f"{base}-t{k}"}-table{n}', 'table', table(tb, ids)); n += 1
            else: buf += inline(c, ids) if getattr(c, 'name', '') != 'div' else f'\n{inline(c, ids)}\n'
        flush()

    src_text = []; forms = None; part_new = False
    for x in main.find_all(recursive=False):
        c = x.get('class', [''])[0]; t = x.get_text().strip()
        if x.name == 'h2' and c == 'pyun':
            name, note = split(t); part = name; part_new = True
            if note: notes.append(f'{re.match(r"제[0-9]+편", name)[0]} {note}')
            continue
        if x.name == 'h2' and c == 'jang': chapter(t); part_new = False; continue
        if x.name == 'h2' and c == 'jeol':
            k = chs[-1]['key']; m = re.match(r'제(\d+)절(?:의(\d+))?', t); add(('' if k == 'ch2' else k + '-') + 'jeol-' + m[1] + (f'_{m[2]}' if m[2] else ''), 'heading1', esc(t)); continue
        if x.name == 'h2' and c == 'bu' and x['id'].startswith('별표'): part = ''; chapter('별표 및 서식', 'forms'); add(f'{PRE}forms-guide', 'normal', '별표와 서식은 법무포털에 첨부파일로 있어 제목만 옮겼습니다. 내용은 법무포털에서 이 규정의 본문 맨 아래에 있는 목록을 눌러 확인하세요.'); forms = []; continue
        if forms is not None:
            for y in filter(None, map(str.strip, inline(x, ids).split('\n'))): add(form_id(y), 'normal', re.sub(r'(&lt;.*)$', r' <small>\1</small>', y), True); forms.append(y)
            continue
        if x.name == 'h2' and c == 'bu':
            if bu is None: part = ''; chapter('부칙', 'addenda')
            bu = alias(x['id']); add(bu, 'heading1', esc(t), True); k = 0; continue
        if bu is None and part_new: chapter(part); part_new = False
        if not chs: chapter('본칙')   # 편과 장이 없는 규정(유가 공시규정 시행세칙)
        src_text.append(x)
        if bu is None:
            a = alias(x['id']); add(a, 'heading2', esc(x.h3.get_text().strip()), True)
            for k, d in enumerate(x.find_all('div', recursive=False)): para(d, a, k)
        elif x.name == 'section':
            a = alias(x['id']) if x.get('id') else ''
            for d in x.find_all('div', recursive=False): para(d, bu, k, a if d is x.find('div') and not d.get('id') else ''); k += 1
        else: para(x, bu, k); k += 1
    E_ = [e for c in chs for e in c['els']]; figs = [e for e in E_ if e['content'] == '[그림]']; sha = [hashlib.sha1(i['src'].encode()).hexdigest()[:12] for i in main.find_all('img')]
    assert len(figs) == len(sha) == sum(e['content'].count('[그림]') for e in E_), ('그림이 글 사이에 있어 단락으로 나눌 수 없음', len(figs), len(sha))
    for e, h in zip(figs, sha):
        if (e['id'], h) in FIG['유가' if reg.startswith('유가') else '코스닥']: e['type'] = 'image'
        else: print(f"!! {reg} {e['id']}: 편집기에서 넣어야 할 그림(sha1 {h}). 지금은 \"[그림]\" 글자로 들어간다. 넣은 뒤 FIG에 적는다")
    n = [e['id'] for e in E_]
    assert len(n) == len(set(n)), ('아이디 겹침', [i for i in n if n.count(i) > 1][:5]); assert all(re.fullmatch(r'[A-Za-z0-9_-]+', i) for i in n)
    assert not any('\n' in e['content'] for e in E_)
    z = lambda s: re.sub(r'\s', '', s)
    got = z(''.join(plain(e['content']) for e in E_ if not re.search(rf'^note|-amend$|jeol-[\d_]+$|^{PRE}(b[\d_]+$|forms-|table-|form-)', e['id'])))
    want = z(''.join(plain(inline(s, set())) for s in src_text)); k = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
    assert got == want, ('원문과 다름', got[k - 30:k + 30], want[k - 30:k + 30])
    return chs


def compare(old, new):
    """장마다 [삭제], [(앞 단락, 신설 묶음)], [문구], [이동]. 업데이트 단추는 문구만 바꾸므로 나머지는 편집기에서 한다. 유형이 바뀐 단락은 삭제 후 신설로 본다"""
    k = lambda e: (e['id'], e['type']); O_ = {c['key']: c['els'] for c in old}; plan = []
    for c in new:
        a, b = O_.get(c['key'], []), c['els']; A = {k(e): e for e in a}; B = {k(e) for e in b}; runs = []
        for n, e in enumerate(b):
            if k(e) in A: continue
            if runs and n and k(b[n - 1]) not in A: runs[-1][1].append(e)
            else: runs.append((b[n - 1]['id'] if n else None, [e]))
        ko = [k(e) for e in a if k(e) in B]; kn = [k(e) for e in b if k(e) in A]
        same = {kn[m.b + j] for m in difflib.SequenceMatcher(None, ko, kn, autojunk=False).get_matching_blocks() for j in range(m.size)}
        plan.append({'key': c['key'], 'title': c['title'], '삭제': [e for e in a if k(e) not in B], '신설': runs,
                     '문구': [(A[k(e)], e) for e in b if k(e) in A and A[k(e)]['content'] != e['content']], '이동': [e for e in b if k(e) in A and k(e) not in same]})
    return plan


def show(old, new, start=0):
    """계획을 보여주고 신설 묶음을 돌려준다. 장이 늘거나 줄면 아이템 이름이 밀리므로 자동으로 이어 갈 수 없다"""
    name = lambda L: [(c['key'], c['part'], c['title']) for c in L]; line = lambda e: f"{e['id']}  {plain(e['content'])[:70]}"; patches = []
    if [c['key'] for c in old] != [c['key'] for c in new]: print('!! 장이 늘거나 줄었습니다. 장 아이디가 밀리므로 아래 계획대로 하지 말고 먼저 사용자와 의논하세요'); print('  전', name(old)); print('  후', name(new))
    else:
        for x, y in zip(name(old), name(new)):
            if x != y: print('!! 편이나 장의 제목이 바뀜(편집기 밖 문서 목록에서 손으로):', x, '→', y)
    for p in compare(old, new):
        if not any(p[x] for x in ('삭제', '신설', '문구', '이동')): continue
        print(f"\n== {p['key']} {p['title']}")
        if p['삭제']: print(f"  [삭제 {len(p['삭제'])}]", *map(line, p['삭제']), sep='\n    ')
        for prev, els in p['신설']:
            patches.append(served(els)); print(f"  [신설 {len(els)}] patch-{start + len(patches)}.json을 {prev or '장 맨 앞'} 바로 뒤에", *map(line, els), sep='\n    ')
        if p['문구']: print(f"  [문구 {len(p['문구'])}] 단락 업데이트로")
        for a, b in p['문구']:
            x, y = plain(a['content']), plain(b['content']); print(f"    {b['id']}")
            for t, i, j, m, n in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
                if t != 'equal': print(f"      …{x[max(0, i - 12):i]}[{x[i:j]} → {y[m:n]}]{x[j:j + 12]}…")
            if x == y: print('      글은 같고 서식이나 링크만 바뀜')
        if p['이동']: print(f"  [이동 {len(p['이동'])}] 손으로", *map(line, p['이동']), sep='\n    ')
    return patches


if __name__ == '__main__':
    meta = json.loads((R / '규정조문/원문/목록.json').read_text(encoding='utf8')); print('법무포털에서 받은 날', meta['받은날'])
    save = next((x.partition('=')[2].replace(' ', '_') or '*' for x in sys.argv if x.startswith('--반영')), ''); D = {}
    regs = [*BOOKS, *dict.fromkeys(e['규정'] for e in meta['판'] if e['규정'] not in BOOKS)]
    for reg in regs:
        ed = next(e for e in meta['판'] if e['규정'] == reg and not e['예정']); soon = [e for e in meta['판'] if e['규정'] == reg and e['예정']]
        note = ' (시행 전인 개정판이 있음)' if soon else ''
        if reg not in BOOKS: k = next((k for k, v in MARKETS.items() if reg in v), ''); print(f'\n# {reg}: ' + ('유가 book은 아직 만들지 않음' if k == '유가' and KOSPI['book'] == 'BOOK' else f'{k} book의 규정' + (', --유가를 붙여 본다' if k == '유가' else '') if k else 'book 없음') + note); continue
        b = BOOKS[reg]; f = reg.replace(' ', '_'); snap = SNAP / (f + '.json'); old = json.loads(snap.read_text(encoding='utf8')) if snap.exists() else {'bookid': '', 'chs': []}
        got = old.get('가져온날') if old['bookid'] == ed['bookid'] and '--날짜갱신' not in sys.argv else None; got = got or meta['받은날']   # 개정이 없으면 안내의 날짜를 그대로 둔다
        chs = build(R / '규정조문' / (f + '.html'), reg, got); same = old['chs'] == chs; d = D.setdefault(b['dir'], {'chs': [], 'patches': [], 'items': []})
        print(f"\n# {reg}: 반영본 {old['bookid'] or '없음'}, 현행 {ed['bookid']}{note}", '→ 바뀐 것 없음' if same else '')
        if old['chs'] and not same: d['patches'] += show(old['chs'], chs, len(d['patches']))
        d['chs'] += chs; d['items'] += [{'id': f"{b['item']}-{c['key']}", 'name': f"{c['key']} {c['title']}"} for c in chs]
        if save in ('*', f) and '--준비' not in sys.argv: SNAP.mkdir(exist_ok=True); snap.write_text(json.dumps({'bookid': ed['bookid'], '가져온날': got, 'chs': chs}, ensure_ascii=False, indent=1), encoding='utf8', newline='\n'); print('반영본 저장', snap.name)
    for k, d in D.items():
        full = [e for c in d['chs'] for e in c['els']]; n = [e['id'] for e in full]; assert len(n) == len(set(n)), ('규정끼리 아이디 겹침', [i for i in n if n.count(i) > 1][:5])
        assert len({c['key'] for c in d['chs']}) == len(d['chs'])
        links = {i for e in full for i in re.findall(r'/r/document/always_present/\w+#([\w-]+)', e['content'])}; assert links <= set(n), ('없는 조문으로 가는 링크', sorted(links - set(n))[:10])
        if '--만들기' in sys.argv or '--준비' in sys.argv:
            assert '--준비' not in sys.argv or MARKET == '유가', '--준비는 --유가와 함께 쓴다'
            assert '--준비' in sys.argv or all(b['book'] != 'BOOK' for b in BOOKS.values()), 'book 아이디가 아직 없음'
            out = R / '규정조문/준비' / k if '--준비' in sys.argv else R / '공유페이지' / k; out.mkdir(exist_ok=True, parents='--준비' in sys.argv); w = lambda f, x: (out / f).write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding='utf8', newline='\n')
            for f in out.glob('patch*.json'): f.unlink()
            for c in d['chs']: w(c['key'] + '.json', {'elements': served(c['els'])})
            for m, els in enumerate(d['patches'], 1): w(f'patch-{m}.json', {'elements': els})
            w('elements.json', {'elements': served(full)}); w('items.json', {'items': d['items']})
            print(f"\nJSON 만듦({out.relative_to(R).as_posix()}): 장 {len(d['chs'])}개, {len(full)}단락, 신설 묶음 {len(d['patches'])}개")
