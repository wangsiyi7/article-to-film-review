
"""Read-only integrity and accounting checks for the published evidence. Python 3.11+."""
import csv,json,hashlib,zipfile,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def rows(p):
    with (R/p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def read(p):return json.loads((R/p).read_text(encoding='utf8'))
def check(ok,msg):
    if not ok:raise ValueError(msg)
d=read('data/时间/案例.json')
timings=rows('data/时间/章节实测.csv')
check(len(timings)==14,'Chapter count')
for z,c in zip(timings,d['chapters']):
    r=(R/'data/原始打点'/('伴读版' if c['v'] else '电影版')/('chapter%02d.mp4.log'%c['ch'])).read_text().splitlines()[-1].split()
    check(float(r[3][:-1])==float(z['逐帧段实测秒'])==c['sec'] and int(r[2].split('/')[0])==int(z['帧数'])==c['frames'],'Tick mismatch')
    shots=[s for s in d['shots'] if (s['v'],s['ch'])==(c['v'],c['ch'])]
    check(sum(s['frames'] for s in shots)==c['frames'] and abs(sum(s['sec']for s in shots)-c['sec'])<.01,'Shot sum')
m=sum(x['sec'] for x in d['chapters'])
check(abs(m-14209.33)<.01 and len(d['shots'])==168,'Timing')
u=read('data/用量/summary.json')
for f in ('逐次响应','每分钟记录','分轮词元','词元分工','阶段词元'):
    a=rows('data/用量/'+f+'.csv')
    for k,c in zip(['input','cached','uncached','output','reasoning','total','calls'],['输入','其中缓存输入','未缓存输入','输出','其中推理输出','总词元','去重响应数']):
        check(sum(int(z[c]) for z in a)==u['total'][k],f+c)
check(sum(int(z['估算计费字符']) for z in rows('data/预算/语音批次.csv'))==4661,'TTS')
check(len(rows('background/原文段落.csv'))==38,'Text')
check(len(list((R/'data/镜头图').glob('*.jpg')))==168,'Frames')
check(len(rows('data/用量/账户快照.csv'))==690,'Quota observations')
with zipfile.ZipFile(R/'reports/制作复盘.xlsx')as z:check(z.testzip() is None,'XLSX')
for l in (R/'SHA256SUMS.txt').read_text('utf8').splitlines():
    sha,s=l.split('  ',1);p=(R/s).resolve()
    check(p.is_relative_to(R) and p.is_file(),'unsafe or missing')
    check(hashlib.sha256(p.read_bytes()).hexdigest()==sha,s)
print('PASS',len(d['shots']),'shots',round(m,2),'s',u['total']['total'],'tokens',u['total']['calls'],'responses')
