"""거래소 법무포털(rule.krx.co.kr)의 규정을 조·항·호·목마다 주소가 있는 페이지로 만든다. 포털은 읽기만 한다.
결과: 규정조문/<시장>_<규정>.html(현행), <시장>_<규정>_시행예정.html(확정됐지만 아직 시행 전인 판), index.html
주소: 유가증권시장_상장규정.html#제29조-제1항-제3호-가목-(4), 부칙은 #부칙-제2523호-제2조-제1항
실행: python -X utf8 규정조문_만들기.py          포털에서 새로 받아 만든다(개정되면 다시 실행)
      python -X utf8 규정조문_만들기.py --저장본  규정조문/원문에 받아 둔 것으로 화면만 다시 만든다"""
import base64, datetime, html, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from bs4 import BeautifulSoup, NavigableString, Tag

R = Path(__file__).parent; O = R / '규정조문'; W = O / '원문'
sys.path.insert(0, str(R))
import 규정포털 as g

REGS = ['유가증권시장 상장규정', '유가증권시장 상장규정 시행세칙', '유가증권시장 공시규정', '유가증권시장 공시규정 시행세칙', '코스닥시장 상장규정', '코스닥시장 상장규정 시행세칙', '코스닥시장 공시규정', '코스닥시장 공시규정 시행세칙']
E = html.escape
CIRCLED = {c: i for i, c in enumerate('①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳㉑㉒㉓㉔㉕㉖㉗㉘㉙㉚㉛㉜㉝㉞㉟', 1)}
fname = lambda reg, soon=False: reg.replace(' ', '_') + ('_시행예정' if soon else '') + '.html'
day = lambda s: datetime.date(*map(int, re.findall(r'\d+', s)[:3]))


# ---------- 받기 ----------
def collect():
    """규정마다 현행판과 시행예정판, 본문 그림, 법령 이름을 받아 규정조문/원문에 둔다"""
    W.mkdir(parents=True, exist_ok=True)
    found = {}
    def walk(node, depth=0):
        ts = g.tree(node)
        found.update({t['title'].strip(): t['bookid'] for t in ts if t['bookid']})
        sub = [t['id'] for t in ts if not t['leaf'] and t['cls'] == 'folder']
        if depth < 4:
            with ThreadPoolExecutor(3) as ex: list(ex.map(lambda n: walk(n, depth + 1), sub))
    walk(next(t['id'] for t in g.tree(0) if t['title'] == '업무규정'))
    today = datetime.date.today(); meta = {'받은날': str(today), '판': [], '법령': {}, '그림': {}}
    def one(reg):
        cur = g.view(found[reg]); h = g.hist(cur); now = re.search(r"printJo\('(\d+)'", cur)[1]
        rows = [(b, d) for b, _, _, d in h]; i = [b for b, _ in rows].index(now)
        out = [(reg, False, now, rows, cur)]
        if i > 1: print('!! 시행예정 판이 둘 이상:', reg, rows[:i], '- 가장 먼저 시행되는 판만 만듭니다')
        if i: out.append((reg, True, rows[i - 1][0], rows, g.view(rows[i - 1][0], True)))
        return out
    with ThreadPoolExecutor(3) as ex: eds = [e for r in ex.map(one, REGS) for e in r]
    for reg, soon, b, rows, v in eds:
        assert re.search(r"printJo\('(\d+)'", v)[1] == b, (reg, b, '요청한 판이 오지 않음')
        (W / f'{b}.html').write_text(v, encoding='utf8')
        meta['판'].append({'규정': reg, '예정': soon, 'bookid': b, '연혁': [x for x, _ in rows]})
    allv = ''.join(e[4] for e in eds)
    def law(q):
        t = g.s.get(f'https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq={q}', timeout=30).text
        return q, html.unescape(re.search(r'<title>([^<]*?)\s*(?:&gt;|>|\|)', t)[1]).strip()
    with ThreadPoolExecutor(4) as ex: meta['법령'] = dict(ex.map(law, sorted(set(re.findall(r"link_law\('(\d+)'", allv)))))
    for src in sorted(set(re.findall(r'src="(?:\.\./)*(dataFile/[^"]+)"', allv))):
        r = g.s.get(f'{g.H}/{src}', timeout=30); assert r.headers['Content-Type'].startswith('image/'), src
        meta['그림'][src] = f"data:{r.headers['Content-Type']};base64," + base64.b64encode(r.content).decode()
    (W / '목록.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf8')


# ---------- 바꾸기 ----------
class Page:
    def __init__(self, ed, meta, soons):
        self.reg, self.soon, self.meta, self.soons = ed['규정'], ed['예정'], meta, soons
        self.ids, self.toc, self.dup, self.xref = set(), [], [], []
        s = BeautifulSoup((W / f"{ed['bookid']}.html").read_text(encoding='utf8'), 'html.parser')
        self.body = s.find(id='innerbody'); self.info = s.find('p', class_='jang').get_text().strip()[1:-1]
        self.start = day(re.search(r'시행일\s*:\s*([^>]+)', self.info)[1])
        self.out = self.convert()

    def new(self, i, strict=True):
        """새 주소를 등록한다. 이미 있으면 주소를 붙이지 않는다"""
        if i in self.ids:
            if strict: self.dup.append(i)
            return ''
        self.ids.add(i); return i

    # 글자 안쪽(링크, 개정 표시, 음영, 그림, 표)
    def inline(self, n):
        if isinstance(n, NavigableString): return E(str(n), quote=False) if type(n) is NavigableString else ''
        kids = lambda: ''.join(self.inline(c) for c in n.children)
        if n.name == 'br': return '<br>'
        if n.name == 'img':
            if 'histIcon' in n.get('class', []): return ''
            src = re.sub(r'^(\.\./)+', '', n['src']); return f'<img src="{self.meta["그림"][src]}" alt="규정 원문의 그림">'
        if n.name == 'a':
            h = n.get('href', '')
            if m := re.search(r"link_law\('(\d+)','(\d{4})(\d\d)'", h): return self.law(kids(), n.get_text(), *m.groups())
            if m := re.search(r"=link\('(\d+)','(bon[\dbu]*)'", h): return self.rule(kids(), n.get_text(), *m.groups())
            return f'<i>{kids()}</i>' if 'jotag2' in n.get('class', []) else kids()
        if n.name == 'span':
            st = n.get('style', '')
            return f'<mark>{kids()}</mark>' if 'f1d0a7' in st else f'<i>{kids()}</i>' if 'blue' in st else kids()
        if n.name in ('table', 'tbody', 'tr', 'td', 'th'):
            sp = ''.join(f' {k}="{int(n[k])}"' for k in ('colspan', 'rowspan') if n.get(k, '1') != '1')
            return f'<{n.name}{sp}>{kids()}</{n.name}>'
        if n.name in ('p', 'div'): return f'<div>{kids()}</div>'
        return kids()

    def law(self, inner, text, seq, jo, br):
        u = 'https://www.law.go.kr/법령/' + re.sub(r'\s', '', self.meta['법령'][seq])
        if re.match(r'제\d+조', text.strip()): u += f'/제{int(jo)}조' + (f'의{int(br)}' if int(br) else '')
        return f'<a href="{E(u)}" target="_blank" rel="noopener">{inner}</a>'

    def rule(self, inner, text, book, bon):
        reg = next((e['규정'] for e in self.meta['판'] if book in e['연혁']), None)
        if not reg: return inner
        jo = self.jo(bon) if re.match(r'제\d+조', text.strip()) else ''
        self.xref.append((reg, jo))
        same = reg == self.reg
        return f'<a href="{"" if same else fname(reg, self.soon and reg in self.soons)}#{jo}">{inner}</a>'

    @staticmethod
    def jo(bon):
        a, _, b = bon[3:].partition('bu'); return f'제{a}조' + (f'의{b}' if b else '')

    def para(self, cls, i, inner):
        inner = re.sub(r'(\s|<br>)+$', '', inner.strip())
        btn = f'<button class="c" data-i="{E(i)}" title="{E(i)} 주소 복사">#</button>' if i else ''
        return f'<div class="{cls}"' + (f' id="{E(i)}"' if i else '') + f'>{btn}{inner}</div>\n' if inner else ''

    def article(self, box, base, strict=True):
        """조 하나(또는 부칙 하나)를 항·호·목·세목으로 나눈다. base는 주소 앞부분"""
        cur = {'hang': '', 'ho': '', 'mok': ''}; out = []; buf = []
        path = lambda *k: '-'.join([base] + [cur[x] for x in k if cur[x]])
        def flush():
            t = ''.join(buf); buf.clear(); plain = re.sub(r'<[^>]+>', '', t).strip()
            if plain[:1] in CIRCLED:
                cur['hang'] = f'제{CIRCLED[plain[0]]}항'; out.append(self.para('hang', self.new(path('hang'), strict), t))
            else: out.append(self.para('txt', '', t))
        for n in box.children:
            k = n.get('id') if isinstance(n, Tag) and n.name == 'div' else None
            if k not in ('hang', 'ho', 'mok', 'dan'): buf.append(self.inline(n)); continue
            flush(); t = n.get_text().strip(); i = ''
            if k == 'hang' and t[:1] in CIRCLED:
                cur.update(hang=f'제{CIRCLED[t[0]]}항', ho='', mok=''); i = path('hang')
            elif k == 'ho' and (m := re.match(r'(\d+)(의\d+)?\.', t)):
                cur.update(ho=f'제{m[1]}호{m[2] or ""}', mok=''); i = path('hang', 'ho')
            elif k == 'mok' and (m := re.match(r'([가-힣])\.', t)):
                cur['mok'] = m[1] + '목'; i = path('hang', 'ho', 'mok')
            elif k == 'dan' and (m := re.match(r'\(?(\d+|[가-힣])\)', t)):
                i = path('hang', 'ho', 'mok') + f'-({m[1]})'
            out.append(self.para(k, self.new(i, strict) if i else '', ''.join(self.inline(c) for c in n.children)))
        flush(); return ''.join(out)

    def convert(self):
        out, bu, bujo = [], '', ''
        for n in self.body.children:
            if isinstance(n, NavigableString):
                if type(n) is NavigableString and n.strip(): out.append(self.para('txt', '', self.inline(n)))
                continue
            c = ' '.join(n.get('class', [])); t = re.sub(r'\s+', ' ', n.get_text()).strip()
            if c in ('pyun', 'jang', 'jeol'):
                i = self.new(f'목차{len(self.toc)}'); self.toc.append((c, i, t)); out.append(f'<h2 class="{c}" id="{i}">{E(t)}</h2>\n')
            elif c == 'buchik_title':
                m = re.search(r'제([\d-]+)호', t); i = self.new('부칙-' + m[0] if m else re.sub(r'\W+', '-', t)); bu, bujo = i, ''
                if not any(x[0] == 'bu' for x in self.toc): self.toc.append(('pyun', i, '부칙'))
                self.toc.append(('bu', i, t.replace('부칙 <', '<')))
                out.append(f'<h2 class="bu" id="{i}">{E(t)}{self.copy(i)}</h2>\n')
            elif n.name == 'div' and (n.get('id') or '').isdigit():
                box = n.find('div', class_='Mjo'); a = box.find('a', attrs={'name': re.compile('^bon')}); jo = self.new(self.jo(a['name']))
                title = a.get_text().strip(); assert title.startswith(jo), (jo, title)
                a.extract(); body = self.article(box, jo)
                up = [box]   # 아이콘 img가 조문을 감싼 경우가 있어 바깥 단계까지 뒤따르는 글자를 모은다
                while up[-1].parent is not n: up.append(up[-1].parent)
                body += ''.join(self.para('txt', '', self.inline(x)) for y in up for x in y.next_siblings)
                self.toc.append(('jo', jo, title if '(' in title else f'{title} {box.get_text().strip()[:2]}'))
                out.append(f'<section id="{jo}"><h3>{E(title)}{self.copy(jo)}</h3>\n{body}</section>\n')
            elif n.name == 'div' and n.get('id') == 'jo':
                h = n.find('strong'); m = re.match(r'제\d+조(의\d+)?', (h.get_text() if h else n.get_text()).strip())
                if m:
                    bujo = self.new(f'{bu}-{m[0]}', False)
                    out.append(f'<section id="{E(bujo)}">' if bujo else '<section>')
                    if bujo: out.append(self.copy(bujo))
                out.append(self.article(n, bujo or bu, False)); out.append('</section>\n' if m else '')
            else: out.append(self.para('txt', '', self.inline(n)))
        return ''.join(out)

    @staticmethod
    def copy(i): return f'<button class="c" data-i="{E(i)}" title="{E(i)} 주소 복사">#</button>'

    def check(self):
        """만든 화면의 글자가 포털 원문과 같은지, 주소가 겹치지 않는지 본다"""
        z = lambda s: re.sub(r'\s+', '', s)
        src = BeautifulSoup((W / f"{next(e['bookid'] for e in self.meta['판'] if (e['규정'], e['예정']) == (self.reg, self.soon))}.html").read_text(encoding='utf8'), 'html.parser').find(id='innerbody')
        new = BeautifulSoup(self.out, 'html.parser')
        for b in new.find_all('button'): b.decompose()
        a, b = z(src.get_text()), z(new.get_text())
        k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        assert a == b, (self.reg, '원문과 다름', a[k - 40:k + 40], b[k - 40:k + 40])
        ids = [x['id'] for x in new.find_all(id=True)]; assert len(ids) == len(set(ids)), '주소 겹침'
        assert len(src.select('div.Mjo')) == sum(x[0] == 'jo' for x in self.toc)
        return len(a), sum(x[0] == 'jo' for x in self.toc), len(ids)


# ---------- 화면 ----------
CSS = '''*{box-sizing:border-box}html{scroll-padding-top:72px}body{margin:0;font:16px/1.75 "Pretendard","Malgun Gothic","Apple SD Gothic Neo",sans-serif;color:#1d2430;background:#fff;word-break:keep-all;overflow-wrap:anywhere}
a{color:#1f5fa8;text-underline-offset:3px}header{position:sticky;top:0;z-index:2;display:flex;gap:8px 16px;align-items:center;flex-wrap:wrap;padding:10px 20px;background:#fff;border-bottom:1px solid #d5dae2}
header b{font-size:17px}header form{margin-left:auto;display:flex;gap:6px}input,header button{font:inherit;font-size:15px;padding:5px 10px;border:1px solid #aab3c0;border-radius:6px;background:#fff;color:inherit}input{width:190px}header button{cursor:pointer}
.w{display:grid;grid-template-columns:300px minmax(0,1fr);max-width:1240px;margin:auto}nav{position:sticky;top:57px;height:calc(100vh - 57px);overflow:auto;padding:16px 12px 40px 20px;border-right:1px solid #e3e7ed;font-size:14px;line-height:1.5}
nav a{display:block;padding:3px 0 3px 12px;color:#3b4557;text-decoration:none}nav a:hover{text-decoration:underline}nav .pyun{font-weight:700;padding-left:0;margin-top:12px;color:#1d2430}nav .jang,nav .jeol{font-weight:600;padding-left:6px;margin-top:6px}
main{padding:20px 32px 60vh}.m{font-size:14px;color:#4a5568;background:#f5f6f8;border-radius:8px;padding:12px 16px;margin:0 0 20px}.m p{margin:0 0 4px}
h2{font-size:21px;margin:40px 0 12px}h2.jang{font-size:18px}h2.jeol{font-size:16px}h2.bu{font-size:16px;border-top:1px solid #e3e7ed;padding-top:20px}h3{font-size:17px;margin:0 0 4px}section{padding:10px 12px;margin:0 -12px 8px;border-radius:8px}
.hang,.txt,.ho,.mok,.dan{padding:2px 6px;border-radius:4px;margin:2px 0}.ho{margin-left:20px}.mok{margin-left:40px}.dan{margin-left:60px}i{font-style:normal;font-size:13px;color:#5c6f8c}mark{background:#fbe6c8;color:inherit}
:target{background:#fff6cf;box-shadow:inset 3px 0 #d9a400}.c{float:right;margin-left:8px;font:600 13px/1.6 monospace;color:#6b7789;background:none;border:1px solid transparent;border-radius:4px;padding:0 7px;cursor:pointer}.c:hover,.c:focus-visible{color:#1f5fa8;border-color:#1f5fa8;background:#fff}
table{border-collapse:collapse;margin:8px 0}td,th{border:1px solid #c5ccd6;padding:5px 12px;text-align:left}img{max-width:100%}#t{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);max-width:92vw;background:#1d2430;color:#fff;padding:10px 18px;border-radius:8px;font-size:14px}#t[hidden]{display:none}
@media(max-width:860px){.w{display:block}nav{display:none}main{padding:16px 18px 60vh}header{padding:8px 14px}header form{margin-left:0}html{scroll-padding-top:110px}.ho{margin-left:10px}.mok{margin-left:20px}.dan{margin-left:30px}}
@media print{header,nav,.c,#t{display:none!important}.w{display:block}main{padding:0}}'''
JS = '''const $=i=>document.getElementById(i),T=$('t');let k;function say(s){T.textContent=s;T.hidden=false;clearTimeout(k);k=setTimeout(()=>T.hidden=true,3500)}
const base=()=>decodeURI(location.href.split('#')[0]);
async function put(s){try{await navigator.clipboard.writeText(s);return true}catch(e){const x=document.createElement('textarea');x.value=s;document.body.append(x);x.select();const ok=document.execCommand('copy');x.remove();return ok}}
document.addEventListener('click',async e=>{const b=e.target.closest('.c');if(!b)return;const i=b.dataset.i;location.replace('#'+i);say(await put(base()+'#'+i)?'주소를 복사했습니다: '+i:'복사하지 못했습니다. 주소창의 주소를 쓰세요.')});
/* 29-1, 29조의2 1항 3호 가목, 제29조제1항제3호가목(4) → 주소 */
function parse(s){s=s.replace(/\\s/g,'');let m=s.match(/^(\\d+)(?:의(\\d+))?(?:-(\\d+))?(?:-(\\d+))?$/);if(m)return '제'+m[1]+'조'+(m[2]?'의'+m[2]:'')+(m[3]?'-제'+m[3]+'항':'')+(m[4]?'-제'+m[4]+'호':'');
m=s.match(/^제?(\\d+)조(의\\d+)?-?(?:제?(\\d+)항)?-?(?:제?(\\d+)호(의\\d+)?)?-?(?:([가-힣])목)?-?(\\(.+\\))?$/);return m&&'제'+m[1]+'조'+(m[2]||'')+(m[3]?'-제'+m[3]+'항':'')+(m[4]?'-제'+m[4]+'호'+(m[5]||''):'')+(m[6]?'-'+m[6]+'목':'')+(m[7]?'-'+m[7]:'')}
function near(i){let p=i;while(p&&!$(p))p=p.includes('-')?p.slice(0,p.lastIndexOf('-')):'';return p}
function open_(i){const p=near(i);if(p&&p!==i)say(i+'은(는) 이 판에 없어 '+p+'(으)로 이동했습니다.');else if(!p)say(i+'은(는) 이 판에 없습니다.');if(p)location.hash=p}
$('f').addEventListener('submit',e=>{e.preventDefault();const i=parse($('q').value);i?open_(i):say('예: 29-1, 제29조제1항제3호')});
function arrive(){const i=decodeURIComponent(location.hash.slice(1));if(i&&!$(i))open_(i);const o=$('o');if(o)o.href=o.href.split('#')[0]+(i?'#'+i:'')}
addEventListener('hashchange',arrive);arrive();'''


def render(p, other):
    kd = lambda d: f'{d.year}년 {d.month}월 {d.day}일'
    state = f'{kd(p.start)} 시행 예정인 판' if p.soon else '현행판'
    link = f'<p>{kd(other.start)}에 {"시행되는 개정판이 확정되어 있습니다" if other.soon else "시행된 현행판도 있습니다"}. <a id="o" href="{fname(p.reg, other.soon)}">{"시행예정판" if other.soon else "현행판"}의 같은 조문 보기</a></p>' if other else ''
    mk = '<p>음영은 법무포털 본문에 음영으로 표시된 부분입니다.</p>' if '<mark>' in p.out else ''
    toc = ''.join(f'<a class="{c}" href="#{E(i)}">{E(t)}</a>' for c, i, t in p.toc)
    return f'''<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{p.reg}{" (시행예정)" if p.soon else ""}</title><style>{CSS}</style></head><body>
<header><a href="index.html">목록</a><b>{p.reg}</b><span>{state}</span><form id="f"><input id="q" aria-label="조문 번호로 이동" placeholder="29-1, 제29조제1항"><button>이동</button></form></header>
<div class="w"><nav aria-label="목차">{toc}</nav><main>
<div class="m"><p>{E(p.info)}</p><p>{kd(day(p.meta["받은날"]))}에 <a href="https://rule.krx.co.kr" target="_blank" rel="noopener">KRX 법무포털</a>에서 받은 사본입니다. 효력이 있는 원문과 별표·서식은 법무포털에서 확인하세요.</p>{link}<p>오른쪽 #을 누르면 그 조·항·호·목의 주소가 복사됩니다.</p>{mk}</div>
{p.out}</main></div><div id="t" role="status" hidden></div><script>{JS}</script></body></html>'''


def main():
    if '--저장본' not in sys.argv: collect()
    meta = json.loads((W / '목록.json').read_text(encoding='utf8'))
    soons = {e['규정'] for e in meta['판'] if e['예정']}
    P = {(e['규정'], e['예정']): Page(e, meta, soons) for e in meta['판']}
    got = day(meta['받은날']); rows = []
    for (reg, soon), p in P.items():
        assert (p.start > got) == soon, (reg, p.start, '시행일과 현행/예정 구분이 맞지 않음')
        n, jo, ids = p.check()
        miss = sorted({x for x in p.xref if x[1] and x[1] not in P.get((x[0], soon), P[x[0], False]).ids})
        (O / fname(reg, soon)).write_text(render(p, P.get((reg, not soon))), encoding='utf8', newline='\n')
        rows.append(f'<tr><td><a href="{fname(reg, soon)}">{reg}</a></td><td>{"시행예정" if soon else "현행"}</td><td>{p.start}</td><td>{E(p.info.split(" <")[0])}</td></tr>')
        print(f'{fname(reg, soon)}: 조 {jo}, 주소 {ids}, 원문과 일치({n:,}자)', '| 겹친 번호', p.dup or '없음', '| 없는 조로 가는 링크', miss or '없음')
    for reg in REGS:   # 시행예정판이 현행이 되면 예전 주소는 현행판으로 넘긴다
        f = O / fname(reg, True)
        if reg not in soons and f.exists():
            f.write_text(f'<!DOCTYPE html><meta charset="utf-8"><title>{reg}</title><script>location.replace("{fname(reg)}"+location.hash)</script><a href="{fname(reg)}">{reg} 현행판</a>', encoding='utf8')
            print(f.name, '→ 현행판으로 넘김')
    (O / 'index.html').write_text(f'''<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>거래소 규정 조문 주소</title><style>{CSS}main{{max-width:900px;margin:auto;padding:32px 20px}}h1{{font-size:26px;margin:0 0 8px}}code{{background:#f0f2f5;padding:2px 6px;border-radius:4px}}</style></head><body><main>
<h1>거래소 규정 조문 주소</h1><p>두 시장의 상장규정과 공시규정, 각 시행세칙을 조·항·호·목마다 바로 열 수 있게 만든 사본입니다. {got}에 <a href="https://rule.krx.co.kr">KRX 법무포털</a>에서 받았습니다.</p>
<table><tr><th>규정</th><th>구분</th><th>시행일</th><th>개정</th></tr>{"".join(rows)}</table>
<h2>주소 쓰는 법</h2><p>파일 주소 뒤에 <code>#제29조</code>, <code>#제29조-제1항</code>, <code>#제29조-제1항-제3호-가목</code>처럼 붙입니다. 항 번호(①)가 없는 조는 유가증권시장 상장규정의 <code>#제18조-제1호</code>처럼 항 없이 씁니다. 조문 오른쪽의 #을 누르면 주소가 복사됩니다.</p></main></body></html>''', encoding='utf8', newline='\n')


if __name__ == '__main__': main()
