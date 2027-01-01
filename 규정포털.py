"""거래소 법무포털(rule.krx.co.kr)에서 규정 목록, 연혁, 본문을 읽는다(읽기만 함)"""
import requests,re,html,json
s=requests.Session(); s.headers['User-Agent']='Mozilla/5.0'; H='https://rule.krx.co.kr'; T=None
def post(u,**d):
    global T
    if not T: T=re.search(r'name="_csrf" content="([^"]+)',s.get(H+'/out/index.do',timeout=25).text)[1]
    r=s.post(H+u,data=dict(d,_csrf=T),timeout=40); r.encoding='utf-8'; return r.text
def tree(node): return json.loads(post('/out/regulation/getTreeNode.do',statecd='현행',mtype='htree',Menucd='BYLAW',webgbn='OUT',gbnid='0',gbn2='out',node=str(node),csrf='_csrf'))
def view(b,soon=False): return post('/out/regulation/regulationViewPop.do',bookid=str(b),noformyn='N',**({'oldyn':'N'} if soon else {}))   # soon: 시행예정 판
def hist(v): return re.findall(r"goRegulationView\('(\d+)','(\w)', '([^']*)'\)[\s\S]*?font-size:13px;\">([^<]+)",v)
def text(v):
    i=v.find('▶현행규정'); i=i if i>0 else v.find('▶'); x=re.sub(r'(?s)<(script|style).*?</\1>','',v[max(i,0):])
    x=re.sub(r'(?i)<br\s*/?>|</(p|div|tr|li|td|th)>','\n',x); x=html.unescape(re.sub(r'<[^>]+>','',x)).replace('\xa0',' ')
    return re.sub(r'\s*\n\s*','\n',x)
