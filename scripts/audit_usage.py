"""仅汇总时标、Token 计数与账户窗口。输出无会话 ID、正文、账号或设备信息。"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter,defaultdict
import argparse,json,csv,sys,os

names={'main':'主导演','voice':'普通话旁白','editor':'原作校勘','eco':'白鹤资料','score':'配乐','sound':'自然声与拟音','hui':'慧与舞蹈','rain':'雨夜房屋','flora':'芦苇与红蓼','island':'落星墩','blends':'工程导出','witness':'联老与行人','winterplum':'冬梅'}
keys=['input','cached','uncached','output','reasoning','total','calls']
titles=['输入','其中缓存输入','未缓存输入','输出','其中推理输出','总词元','去重响应数']
tz=timezone(timedelta(hours=8))
def time(s):
    return datetime.fromisoformat(s.replace('Z','+00:00')).astimezone(tz)
def iso(d):return d.isoformat(timespec='milliseconds')
def brief(d):return d.strftime('%m-%d %H:%M:%S')
def numbers(u):
    assert u['input_tokens']+u['output_tokens']==u['total_tokens']
    assert u['input_tokens']>=u['cached_input_tokens'] and u['output_tokens']>=u['reasoning_output_tokens']
    return dict(input=u['input_tokens'],cached=u['cached_input_tokens'],uncached=u['input_tokens']-u['cached_input_tokens'],output=u['output_tokens'],reasoning=u['reasoning_output_tokens'],total=u['total_tokens'],calls=1)
def read(f):
    with f.open('rb') as h:
        for row in h:
            head=row[:224]
            if b'"session_meta"' not in head and b'"token_usage_record"' not in head and not (b'"event_msg"' in head and (b'"task_started"' in head or b'"task_complete"' in head or b'"token_count"' in head)):continue
            item=json.loads(row)
            yield time(item['timestamp']),item['type'],item['payload']
def run(root,sub,out):
    out=Path(out).resolve()
    if os.name=='nt' and out.drive.upper()!='D:':raise RuntimeError('本机仅向 D 盘输出')
    out.mkdir(parents=True,exist_ok=True)
    def dest(name):
        f=(out/name).resolve()
        if f.parent!=out or (f.exists() and f.stat().st_nlink>1):raise RuntimeError('输出路径不安全')
        return f
    def save(name,data):
        with dest(name+'.csv').open('w',encoding='utf-8-sig',newline='')as h:csv.writer(h).writerows(data)
    seen=set()
    rates=[];allrows=[];counter=defaultdict(Counter);group=defaultdict(Counter)
    agents=[];model=Counter();dups=0
    for f in [root]+sub:
        meta=next(read(f))[2]
        if f==root:
            parent=meta['id'];name='main'
            for t,k,a in read(f):
                if k=='event_msg' and a['type']=='task_started':
                    ref=a['root_turn_id'];begin=t
                elif k=='event_msg' and a['type']=='task_complete':
                    assert ref==a['root_turn_id']
                    end=t
                    break
        else:
            assert meta['source']['subagent']['thread_spawn']['parent_thread_id']==parent
            name=meta['agent_path'].split('/')[-1]
        assert name in names
        total=Counter();last=None;turns={};calls=0;first=None;final=None
        for d,k,a in read(f):
            if d>end:break
            if d<begin:continue
            if k=='event_msg' and a['type']=='token_count' and f==root:
                s=a.get('rate_limits')or {}
                q=s.get('primary')or {}
                if q:
                    z=s.get('credits')or {}
                    rates.append([iso(d),q['window_minutes'],q['used_percent'],brief(datetime.fromtimestamp(q['resets_at'],tz)),q['resets_at'],z.get('balance')])
                continue
            if k!='token_usage_record' or a['root_turn_id']!=ref:continue
            assert a['thread_id']==meta['id']
            sid=a['response_id']
            assert sid
            if sid in seen:dups+=1;continue
            seen.add(sid);model[a['model']]+=1
            if first is None:first=d
            final=d;last=a['thread_token_usage']
            turn=turns.setdefault(a['turn_id'],1+len(turns))
            val=numbers(a['usage'])
            total.update(val)
            minute=int((d-begin).total_seconds()//60)
            counter[minute].update(val)
            group[(name,turn)].update(val)
            allrows.append([iso(d),names[name],turn,a['model'],*[val[x] for x in keys]])
        assert last and all(total[z]==numbers(last)[z]for z in keys[:-1]),name
        agents.append(dict(id=name,name=names[name],turns=len(turns),start=iso(first),end=iso(final),**total))
    assert set(z['id']for z in agents)==set(names) and len(agents)==13
    acc=lambda data:{k:sum(z[k] for z in data)for k in keys}
    def windows():
        clusters=[]
        for x in rates:
            if not clusters or abs(x[4]-clusters[-1][-1][4])>600:clusters.append([])
            clusters[-1].append(x)
        return [dict(start=b[0][0],end=b[-1][0],startUsed=b[0][2],endUsed=b[-1][2],windowMins=b[0][1],observations=len(b),lowest=min(z[2]for z in b),highest=max(z[2]for z in b))for b in clusters]
    data=dict(main=acc(agents[:1]),agents=acc(agents[1:]),total=acc(agents),models=dict(model),threads=agents,turns=len(group),start=iso(begin),end=iso(end),duplicates=dups,quota=windows(),snapshotCount=len(rates),accountShare=None,apiEquivalent=None)
    assert data['total']['calls']==len(seen)
    save('词元分工',[['角色','工作轮数','首次响应','最后响应']+titles]+[[z['name'],z['turns'],z['start'],z['end'],*[z[k]for k in keys]]for z in agents])
    save('分轮词元',[['角色','线程内轮次']+titles]+[[names[n],i,*[z[k]for k in keys]]for(n,i),z in group.items()])
    save('逐次响应',[['本地记录时刻','角色','线程内轮次','机型']+titles]+sorted(allrows))
    save('账户快照',[['本地时刻','窗口分钟','账户已用百分数','重置锚点(北京时间)','重置纪元秒','账户点数字段']]+rates)
    save('每分钟记录',[['第几分钟(从零开始)','分段起点','分段终点']+titles]+[[i,iso(begin+timedelta(minutes=i)),iso(min(end,begin+timedelta(minutes=i+1))),*[counter[i][k]for k in keys]] for i in range(1+int((end-begin).total_seconds()//60))])
    dest('summary.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
    # Case-specific stage boundaries in elapsed seconds, measured relative to the first task start.
    if iso(begin)=='2026-12-14T23:52:43.720+08:00':
        bounds=[0,2625.227,6901.246,13507.81,13523.377,21429.492,24589.635]
        stage=[]
        for i,nm in enumerate(['前期探索','三维联调','电影版录制窗口','切换版本','原作伴读录制窗口','交付收尾']):
            lo,hi=(iso(begin+timedelta(seconds=v)) for v in bounds[i:i+2])
            selection=[x for x in allrows if lo<=x[0]<hi]
            stage.append([nm,lo,hi,*[sum(row[j] for row in selection) for j in range(4,11)]])
        assert sum(row[-2] for row in stage)==data['total']['total']
        save('阶段词元',[['按响应落盘时刻归档','开始','结束',*titles],*stage])
    print({k:v for k,v in data.items()if k not in ['threads']})
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--root-session',type=Path,required=True)
    p.add_argument('--agent-sessions',type=Path,nargs=12,required=True)
    p.add_argument('--out',type=Path,required=True)
    arg=p.parse_args()
    run(arg.root_session,arg.agent_sessions,arg.out)
