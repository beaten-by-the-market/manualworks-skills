"""매뉴얼웍스 해설서를 읽어 고칠 단락을 찾고, 고치기 전후를 비교하고, 가이드 원문을 찾는다. 읽기만 하며 웹은 고치지 않는다.

python -X utf8 mw.py 찾기 <책> "<문구>" ["<문구>" …]  문구가 있는 단락(띄어쓰기 무시). 여러 문구는 한 번에 넣는다
python -X utf8 mw.py 보기 <책> <단락아이디|링크> [--html]   지금 웹에 있는 단락 하나와 앞뒤 단락
python -X utf8 mw.py 저장 <책> <장아이디> <파일.json>       고치기 전 장 전체를 파일로 남긴다
python -X utf8 mw.py 비교 <책> <파일.json>                 저장한 장과 지금 웹을 견줘 바뀐 단락을 모두 보인다
python -X utf8 mw.py 링크 <단락아이디|링크>                 네 책에서 그 단락으로 오는 링크를 모두 찾는다(단락을 지우거나 옮기기 전)
python -X utf8 mw.py 가이드 "<검색어>"                     두 가이드에서 찾는다(작업 폴더에 사본 정리/1_원문이 있으면 사본에서, 없으면 웹에서)
python -X utf8 mw.py 원문 <6.0|거래소> [장아이디|장제목 일부]  가이드 웹 원문. 장을 생략하면 차례

책: 유가, 유가qna, 코스닥, 코스닥qna (또는 웹 주소의 이름)
"""
import sys,re,json,html,difflib,urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
S='http://44.241.50.73:1975'; G='https://3rabbitz.com'
BOOK={'유가':'kospi_disclosure','유가qna':'kospi_disclosure_qna','실무사례':'kospi_disclosure_qna','코스닥':'kosdaq_disclosure','코스닥qna':'kosdaq_disclosure_qna'}
GUIDE={'6.0':(G,'a2a24884f329ef95','book_user_guide_6_0_ko'),'거래소':(S,'cd0d8a4aeafc54b3','krx_manualwriting_guide')}
SRC=Path('정리')/'1_원문'

def get(u):
    r=urllib.request.Request(u,headers={'X-Requested-With':'XMLHttpRequest','User-Agent':'Mozilla/5.0'})
    return urllib.request.urlopen(r,timeout=60).read().decode('utf8')
def text(h):
    h=re.sub(r'<sup class="footnote">(.*?)</sup>',r'[주석\1]',h or '')
    h=re.sub(r'</(p|li|tr|div|h\d)>|<br\s*/?>','\n',h); h=re.sub(r'</t[dh]>',' | ',h)
    return re.sub(r'\n\s*\n+','\n',html.unescape(re.sub(r'<[^>]+>','',h))).strip()
key=lambda s:re.sub(r'\s+','',s)
def book(b):
    slug=BOOK.get(b,b); return slug,re.search(r'data-book-id="(\w+)"',get(f'{S}/{slug}'))[1]
def flat(l,path=()):
    for c in l:
        p=path+(text(re.sub(r'(</span>)',r'\1 ',c['name'])),); yield c['id'],' > '.join(p); yield from flat(c.get('chapters',[]),p)
def chapter(I,c,host=S): return json.loads(get(f'{host}/r/viewer/content/{I}/{c}'))
def chapters(I):
    L=list(flat(json.loads(get(f'{S}/r/viewer/chapters/{I}'))))
    with ThreadPoolExecutor(3) as ex: return [(p,j) for (_,p),j in zip(L,ex.map(lambda x:chapter(I,x[0]),L))]
def notes(e): return e.get('footnote') or ''
def full(e): return (text(e['html'])+'\n'+text(notes(e))).strip()
def rows(j):
    """단락 목록에 장 끝에 모인 주석을 한 줄로 덧붙인다"""
    R=[(e['id'],e['type'],full(e),e['html']+notes(e)) for e in j.get('elements',[])]
    f=j.get('footnotes')
    if f: f=f if isinstance(f,str) else json.dumps(f,ensure_ascii=False); R.append(('(장 끝 주석)','footnotes',text(f),f))
    return R
def head(slug,p,j,i,t):
    print(f"■ {p}\n  유형 {t} | 단락 {i}\n  보기   {S}/r/a/{slug}/{i}\n  편집기 {S}/r/editor/edit/{j.get('originalId') or j['id']}   (장 {j['id']})")

def find(b,*Q):
    slug,I=book(b); C=chapters(I)
    for q in Q:
        n=0; print(f'=== "{q}"')
        for p,j in C:
            sec=[]
            for i,t,x,_ in rows(j):
                m=re.match(r'heading(\d)',t)
                if m: sec=sec[:int(m[1])-1]+[x]
                c=key(x).count(key(q))
                if c: n+=1; head(slug,' > '.join([p]+sec),j,i,t); print(f'  {c}곳\n'+'\n'.join('    '+l for l in x[:1500].split('\n'))+'\n')
        print(f'단락 {n}개'+('' if n else '. 이미 고쳐졌거나 문구가 다를 수 있음')+'\n')
def show(b,i,raw):
    i=i.rstrip('/').split('/')[-1].split('#')[-1]; slug,I=book(b)
    for p,j in chapters(I):
        R=rows(j)
        for n,r in enumerate(R):
            if r[0]==i:
                head(slug,p,j,i,r[1])
                for k in range(max(0,n-1),min(len(R),n+2)): print(('▶ ' if k==n else '  ')+f'[{R[k][1]}] '+(R[k][2] if k==n else R[k][2][:200]))
                if raw: print('\nHTML\n'+r[3])
                return
    sys.exit('단락을 찾지 못함. 지워졌거나 책이 다름')
def save(b,c,f):
    _,I=book(b); j=chapter(I,c)
    if not j.get('elements'): sys.exit('단락이 없는 장')
    if Path(f).exists(): sys.exit(f'{f} 파일이 이미 있음. 고치기 전 기록을 덮어쓰지 않도록 다른 이름을 쓸 것')
    Path(f).write_text(json.dumps(j,ensure_ascii=False),encoding='utf8'); print(f"{text(j['title'])}: 단락 {len(j['elements'])}개를 {f}에 저장")
def diff(b,f):
    _,I=book(b); a=json.loads(Path(f).read_text(encoding='utf8')); A=rows(a); B=rows(chapter(I,a['id'])); da={r[0]:r for r in A}; db={r[0]:r for r in B}; n=0
    for r in A:
        if r[0] not in db: n+=1; print(f'− 없어짐 {r[0]} [{r[1]}] {r[2][:300]}\n')
    for r in B:
        o=da.get(r[0])
        if not o: n+=1; print(f'＋ 새로 생김 {r[0]} [{r[1]}] {r[2][:300]}\n'); continue
        if o[1]==r[1] and o[3]==r[3]: continue
        n+=1; print(f'● 바뀜 {r[0]} [{o[1]}'+(f' → {r[1]}' if o[1]!=r[1] else '')+']')
        if o[2]==r[2]: print('  글은 같고 서식이나 옵션이 다름')
        for x,y,h in ((o[2],r[2],'글'),(o[3],r[3],'HTML')):
            for t,i1,i2,j1,j2 in difflib.SequenceMatcher(None,x,y,autojunk=False).get_opcodes():
                if t!='equal': print(f'  {h}: …{x[max(0,i1-15):i1]}「{x[i1:i2]}」{x[i2:i2+10]}… → 「{y[j1:j2]}」')
        print()
    same=[i for i,*_ in A if i in db]; now=[i for i,*_ in B if i in da]
    if same!=now: n+=1; print('↕ 단락 순서가 바뀜\n')
    print(f'바뀐 곳 {n}개')
def linked(i):
    i=i.rstrip('/').split('/')[-1].split('#')[-1]; n=0
    for name in ('유가','유가qna','코스닥','코스닥qna'):
        slug,I=book(name)
        for p,j in chapters(I):
            for k,t,x,h in rows(j):
                for m in re.finditer(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>',h,re.S):
                    if k!=i and re.search(rf'[#/]{re.escape(i)}$',m[1]): n+=1; print(f'{name} {p}\n  {S}/r/a/{slug}/{k}  "{text(m[2])}"')
    print(f'{i}(으)로 오는 링크 {n}개. 감춘 단락과 네 책 밖의 링크는 보지 못한다')
def guide(q):
    n=0
    if SRC.is_dir(): D=[(f.relative_to(SRC).as_posix(),f.read_text(encoding='utf8')) for f in sorted(SRC.rglob('*.md'))]
    else:
        D=[]
        for g,(host,I,_) in GUIDE.items():
            L=list(flat(json.loads(get(f'{host}/r/viewer/chapters/{I}'))))
            read=lambda x:(json.loads(get(f'{host}/r/markdown/chapter/{I}/{x[0]}')).get('md') or '') if g=='6.0' else '\n'.join(full(e) for e in chapter(I,x[0],host).get('elements',[]))
            with ThreadPoolExecutor(3) as ex: D+=[(f'{g} {i} {p}',t) for (i,p),t in zip(L,ex.map(read,L))]
    for f,t in D:
        for k,l in enumerate(t.split('\n'),1):
            if key(q).lower() in key(l).lower():
                n+=1
                if n<=60: print(f'{f}:{k}: {l.strip()[:220]}')
    print(f'{n}줄'+(' (60줄까지만 표시)' if n>60 else ''))
def origin(g,c=None):
    host,I,slug=GUIDE[g]; L=list(flat(json.loads(get(f'{host}/r/viewer/chapters/{I}'))))
    if not c: print('\n'.join(f'{i}  {p}' for i,p in L)); return
    M=[x for x in L if x[0]==c] or [x for x in L if key(c) in key(x[1].split(' > ')[-1])]
    if len(M)!=1: sys.exit('장을 하나로 정할 수 없음:\n'+'\n'.join(f'{i}  {p}' for i,p in M))
    i,p=M[0]; print(f'# {p}\n원문 {host}/{slug}/{i}\n')
    if g=='6.0': print(json.loads(get(f'{host}/r/markdown/chapter/{I}/{i}')).get('md') or '(마크다운 없음)'); return
    for e in chapter(I,i,host)['elements']:
        print(f"[{e['type']}] {full(e)}"+''.join(f'\n  그림 {host}{u}' if u.startswith('/') else f'\n  그림 {u}' for u in re.findall(r'<img[^>]*?src="([^"]+)"',e['html']))+'\n')

if __name__=='__main__':
    a=sys.argv[1:]
    try:
        {'찾기':lambda:find(a[1],a[2],*a[3:]),'보기':lambda:show(a[1],a[2],'--html' in a),'저장':lambda:save(*a[1:4]),'비교':lambda:diff(*a[1:3]),
         '링크':lambda:linked(a[1]),'가이드':lambda:guide(a[1]),'원문':lambda:origin(*a[1:3])}[a[0]]()
    except (IndexError,KeyError,TypeError) as x:
        if a and len(a)>1: print('오류:',repr(x),file=sys.stderr)
        sys.exit(__doc__)
