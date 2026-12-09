"""Competition edition: persisted confirmation, scoped sharing, traceable rule workflow.
All demo signals are explicitly labelled. No emergency services are contacted.
"""
import base64
import copy
import math
import os
import subprocess
import tempfile
import re
import time
import uuid
import threading
from functools import wraps
from typing import Literal
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from ..database import get_db, SessionLocal
from ..deps import get_current_user
from ..models import User, Member, Event
from ..care_models import CareState, EventDetail, Audit, Notice
from ..serializers import member_to_dict, event_to_dict
from ..services import fraud, assistant, llm, notify as notify_svc
from ..security import hash_password

router = APIRouter(prefix='/api/care', tags=['care'])
_event_lock = threading.RLock()
def serialized(fn):
    @wraps(fn)
    def call(*args, **kwargs):
        with _event_lock: return fn(*args, **kwargs)
    return call
def now(): return int(time.time()*1000)
def uid(): return uuid.uuid4().hex[:16]
def level(score): return fraud.level_of(score)['key']
def own(u, m): return u.role == 'admin' or m.owner_id == u.id
def permitted(u, m):
    if own(u, m): return True
    if m.id not in {x.id for x in u.members}: return False
    return bool((m.permissions or {}).get('events', False)) and (u.role != 'community' or bool((m.permissions or {}).get('community', False)))
def member(db, u, mid, owner=False):
    m = db.get(Member, mid)
    if not m or not (own(u,m) if owner else permitted(u,m)): raise HTTPException(403, '该成员未授权当前账号访问')
    return m
def log(db, u, mid, action):
    db.add(Audit(ts=now(), member_id=mid, actor=u.name if u else '风险规则引擎', action=action))
def state(db, mid):
    row = db.get(CareState, mid)
    if not row:
        row = CareState(member_id=mid, data={'trip':None,'checkin':None,'sentinel':False,'sensor':False,'baselineSamples':[]})
        db.add(row); db.flush()
    return row
def detail(db,e):
    row = db.get(EventDetail,e.id)
    if not row:
        row = EventDetail(event_id=e.id,data={'source':'seed','history':[{'ts':e.ts,'score':e.score,'action':'演示历史事件','actor':'示例数据'}], 'deadline':None,'shared':True})
        db.add(row); db.flush()
    return row
def visible_event(db,u,m,e):
    if not permitted(u,m): return False
    if own(u,m): return True
    d=detail(db,e).data
    return d.get('shared',False) and (u.role!='community' or e.status in ('pending','processing'))
def notify(db,m,e):
    sent=[]
    text=f'{m.name}：{e.title}'
    for u in m.watchers:
        if permitted(u,m) and (u.role != 'community' or e.status in ('pending','processing')):
            if not db.query(Notice).filter_by(user_id=u.id,event_id=e.id).first():
                db.add(Notice(user_id=u.id,member_id=m.id,event_id=e.id,ts=now(),text=text))
            sent.append(u.name)
            # 真实外部通道（未配置则静默跳过，仅站内通知）
            if notify_svc.send_sms(u.phone, text):
                sent.append(u.name+'·短信')
            if notify_svc.make_call(u.phone, text):
                sent.append(u.name+'·电话')
    return sent
def calibration(db):
    """统计校准：基于已处置事件，统计本人确认安全（误报）与真实告警（有效）的比例。"""
    fp=tp=0
    for e in db.query(Event).filter(Event.status.in_(('done','closed'))).all():
        d=db.get(EventDetail,e.id)
        actions=[h.get('action','') for h in ((d.data.get('history') if d else None) or [])]
        if any(a.startswith('本人确认安全') for a in actions):
            fp+=1
        elif any(a.startswith('本人需要帮助') or a.startswith('确认超时') or a.startswith('守护人接单') for a in actions):
            tp+=1
    total=fp+tp
    return {'total':total,'falsePositive':fp,'truePositive':tp,'falsePositiveRate':(fp/total) if total else None}

def history(db,e,action,actor,**updates):
    row=detail(db,e); d=copy.deepcopy(row.data); d.update(updates)
    d['history'].append({'ts':now(),'score':e.score,'action':action,'actor':actor})
    row.data=d
def new_event(db,u,m,kind,title,score,desc,source='simulation',confirm=True,shared=False,steps=None):
    e=Event(id='e'+uid(),ts=now(),type=kind,title=title,score=score,level=level(score),status='pending',desc=desc,location=m.home if (m.permissions or {}).get('location') else '',member_id=m.id,agent_steps=steps or [
        {'name':'感知分析','desc':f'{"演示信号" if source=="simulation" else "用户输入"}：{title}'},
        {'name':'风险分析','desc':desc},
        {'name':'风险决策','desc':f'规则评分 {score}；与该成员基线和授权配置核对'},
        {'name':'协同处置','desc':'等待本人二次确认，超时升级' if confirm else '按本人指令生成事件'}])
    db.add(e); db.flush()
    db.add(EventDetail(event_id=e.id,data={'source':source,'shared':shared,'deadline':now()+60000 if confirm else None,'history':[{'ts':now(),'score':score,'action':'发起二次确认' if confirm else '创建事件','actor':u.name if u else '规则引擎'}]}))
    db.flush()
    if shared: notify(db,m,e)
    log(db,u,m.id,title)
    return e
@serialized
def sweep(db):
    t=now()
    for d in db.query(EventDetail).all():
        if not d.data.get('deadline') or d.data['deadline']>t: continue
        e=db.get(Event,d.event_id)
        if not e or e.status!='pending': continue
        m=db.get(Member,e.member_id)
        e.score=max(78,e.score); e.level=level(e.score)
        history(db,e,'确认超时，风险升级','风险规则引擎',deadline=None,shared=True)
        notify(db,m,e); log(db,None,m.id,'确认超时升级，生成站内通知')
    for s in db.query(CareState).all():
        d=copy.deepcopy(s.data)
        if d.get('sentinel') and d.get('nextCheckin',t+1)<=t and not d.get('sentinelEvent'):
            m=db.get(Member,s.member_id)
            e=new_event(db,None,m,'sentinel','平安签到逾期',44,'超过本人设定的签到周期，先进行安全确认。',source='timer')
            d['sentinelEvent']=e.id; s.data=d
    db.commit()
def tick():
    with SessionLocal() as db: sweep(db)
def bootstrap(db):
    community=db.query(User).filter_by(username='community').first()
    if not community:
        community=User(username='community',password_hash=hash_password('community123'),role='community',name='社区关怀员')
        db.add(community); db.flush()
        community.members=[m for m in db.query(Member).all() if m.id in ('m1','m2')]
    for m in db.query(Member).all():
        state(db,m.id)
    for e in db.query(Event).all(): detail(db,e)
    db.commit()

@router.get('/snapshot')
def snapshot(u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    sweep(db)
    ms=[m for m in db.query(Member).all() if permitted(u,m)]
    if u.role=='community':
        ms=[m for m in ms if any(visible_event(db,u,m,e) for e in db.query(Event).filter_by(member_id=m.id))]
    members=[]; events=[]; states={}
    for m in ms:
        p=m.permissions or {}; md=member_to_dict(m); is_owner=own(u,m)
        md['canEdit']=is_owner
        md['watchers']=[{'username':w.username,'name':w.name,'role':w.role} for w in m.watchers] if is_owner else []
        if not is_owner and not p.get('location'):
            md.update(pos=None,home='未授权位置',safeZone=None)
        if not is_owner:
            md['phone']=''; md['contacts']=[]
        if u.role=='community': md['baseline']={}; md['age']=None
        members.append(md)
        sd=copy.deepcopy(state(db,m.id).data)
        if not is_owner and not p.get('travel'): sd['trip']=None
        if not is_owner and not p.get('location') and sd.get('trip'):
            sd['trip']={k:v for k,v in sd['trip'].items() if k not in ('origin','target','lastPosition','destination','route','track')}
        if u.role=='community': sd={'trip':None}
        states[m.id]=sd
        for e in db.query(Event).filter_by(member_id=m.id).all():
            if not visible_event(db,u,m,e): continue
            ed=event_to_dict(e); ed.update(copy.deepcopy(detail(db,e).data))
            if not is_owner and not p.get('location'): ed['location']='未授权位置'
            if not is_owner and not p.get('location'):
                # Free-text notes may themselves contain locations. Do not leak them
                # through explanations or history after location consent is revoked.
                ed['desc']='位置共享已撤销。为避免自由文本泄露位置，仅展示事件类型、风险等级和处理状态。'
                ed['agentSteps']=[{'name':x.get('name','处理步骤'),'desc':'详细摘要随位置授权撤销而隐藏'} for x in ed['agentSteps']]
                ed['history']=[{**x,'action':'事件记录更新（详细文本已隐藏）'} for x in ed['history']]
            events.append(ed)
    ids={m.id for m in ms}; allowed_events={e['id'] for e in events}
    audits=[{'ts':a.ts,'actor':a.actor,'action':a.action if own(u,db.get(Member,a.member_id)) or (db.get(Member,a.member_id).permissions or {}).get('location') else '操作记录更新（详细文本已隐藏）','memberId':a.member_id} for a in db.query(Audit).filter(Audit.member_id.in_(ids)).order_by(Audit.ts.desc()).limit(50)] if u.role!='community' else []
    notices=[{'id':n.id,'text':n.text,'ts':n.ts,'eventId':n.event_id} for n in db.query(Notice).filter_by(user_id=u.id).order_by(Notice.ts.desc()).limit(50) if n.event_id in allowed_events]
    db.commit()
    return {'members':members,'events':sorted(events,key=lambda e:e['ts'],reverse=True),'states':states,'audits':audits,'notices':notices,'serverTime':now(),'modelConfigured':llm.is_available(),'asrConfigured':llm.asr_available(),'smsConfigured':notify_svc.sms_enabled(),'callConfigured':notify_svc.call_enabled(),'calibration':calibration(db),'mode':'比赛演示数据 · 站内通知'}

class Signal(BaseModel):
    member_id:str
    kind:Literal['fall','motion','deviation','stay','end','geofence','sos','night','sentinel']
    source:Literal['simulation','sensor','user']='simulation'
    magnitude:float|None=Field(None,ge=0,le=1000)

@router.post('/signal')
def signal(b:Signal,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,b.member_id,owner=True)
    titles={'fall':'疑似跌倒信号','motion':'异常运动信号','deviation':'陪行路线偏离','stay':'陪行异常停留','end':'陪行异常结束','geofence':'离开儿童安全区域','sos':'主动紧急求助','night':'夜间活动偏离基线','sentinel':'独居签到异常'}
    baseline=m.baseline or {}; score=96 if b.kind=='sos' else 48
    if b.kind=='night': score=58 if baseline.get('nightOut') in ('never','rare') else 25
    if b.source=='sensor' and not state(db,m.id).data.get('sensor'): raise HTTPException(403,'请先开启本机运动感知')
    habit={'never':'通常不外出','rare':'偶尔外出','often':'经常外出'}.get(baseline.get('nightOut'),'尚未建立')
    desc=f'{titles[b.kind]}；个人夜间活动基线：{habit}。单一信号不构成事实认定。'
    if b.magnitude is not None: desc+=f'本机加速度模长 {b.magnitude:.1f} m/s²。'
    # Only combine comparable acquisition modes; demo signals must never amplify
    # an actual sensor incident. Preserve the first confirmation deadline.
    if b.kind!='sos':
        recent=db.query(Event).filter(Event.member_id==m.id,Event.status=='pending',Event.ts>=now()-120000).order_by(Event.ts.desc()).all()
        for existing in recent:
            prior=detail(db,existing).data
            if prior.get('source')!=b.source or not prior.get('deadline'): continue
            signal_kinds=list(dict.fromkeys(prior.get('signals',[existing.type])+[b.kind]))
            count=prior.get('signalCount',1)+1
            existing.score=max(existing.score,64 if len(signal_kinds)>1 else 55)
            if len(signal_kinds)>=3: existing.score=max(existing.score,78)
            existing.level=level(existing.score)
            history(db,existing,'连续异常信号追加：'+titles[b.kind],u.name,signals=signal_kinds,signalCount=count)
            log(db,u,m.id,'异常信号合并，保留原确认截止时间'); db.commit()
            return {'id':existing.id,'merged':True}
    e=new_event(db,u,m,b.kind,titles[b.kind],score,desc,source=b.source,confirm=b.kind!='sos',shared=b.kind=='sos')
    db.commit(); return {'id':e.id}

class EventAction(BaseModel):
    action:Literal['safe','help','share','processing','done','closed','demo_timeout']
    note:str=Field('',max_length=500)

@router.post('/events/{eid}/action')
@serialized
def event_action(eid:str,b:EventAction,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    e=db.get(Event,eid)
    if not e: raise HTTPException(404,'事件不存在')
    m=member(db,u,e.member_id)
    if not visible_event(db,u,m,e): raise HTTPException(403,'事件未分享')
    d=detail(db,e).data; a=b.action
    if a in ('safe','help','share','demo_timeout') and not own(u,m): raise HTTPException(403,'只有本人或演示管理员可执行该操作')
    if e.status=='closed': raise HTTPException(409,'已关闭的事件不能继续变更')
    if a in ('safe','help','demo_timeout') and (e.status!='pending' or not d.get('deadline')): raise HTTPException(409,'此事件当前不在二次确认阶段')
    updates={}; label=b.note
    if a=='safe':
        e.score=8; e.level='normal'; e.status='done'; updates={'deadline':None}; label='本人确认安全，避免误报升级。'+b.note
    elif a in ('help','demo_timeout'):
        if a=='demo_timeout' and d.get('source')!='simulation': raise HTTPException(400,'仅演示信号可以加速超时')
        e.score=92 if a=='help' else 78; e.level=level(e.score); updates={'deadline':None,'shared':True}; label='本人需要帮助' if a=='help' else '演示加速至确认超时'
        notify(db,m,e)
    elif a=='share':
        if not (m.permissions or {}).get('events'): raise HTTPException(403,'请先开启事件共享授权')
        updates={'shared':True}; notify(db,m,e); label='本人授权分享给守护联系人'
    else:
        if u.role=='elder': raise HTTPException(403,'请由授权守护人完成处置')
        transitions={'pending':'processing','processing':'done','done':'closed'}
        if transitions.get(e.status)!=a: raise HTTPException(409,'请依次完成 待确认 → 处理中 → 已处理 → 已关闭')
        if d.get('deadline'): raise HTTPException(409,'请先完成本人确认或等待确认超时')
        if not b.note.strip(): raise HTTPException(422,'请填写处置记录')
        e.status=a; label={'processing':'守护人接单','done':'完成处置','closed':'复核关闭'}[a]+'：'+b.note
    history(db,e,label,u.name,**updates); log(db,u,m.id,label); db.commit(); return {'ok':True}

class Privacy(BaseModel):
    location:bool
    events:bool
    travel:bool
    audio:bool
    community:bool=False

@router.put('/members/{mid}/privacy')
def privacy(mid:str,b:Privacy,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,mid,owner=True); m.permissions=b.model_dump()
    log(db,u,mid,'更新授权：'+ '、'.join(k for k,v in b.model_dump().items() if v)); db.commit(); return {'ok':True}

class Preference(BaseModel):
    role_type:Literal['老人','独居','儿童','残障']|None=None
    nightOut:Literal['never','rare','often']='rare'
    reply:Literal['fast','normal','slow']='normal'
    moveRange:int=Field(18,ge=1,le=100)
    radius:int=Field(500,ge=100,le=5000)
    sentinel:bool=False
    checkinHours:int=Field(12,ge=1,le=48)
    sensor:bool=False

@router.put('/members/{mid}/preferences')
def preferences(mid:str,b:Preference,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,mid,owner=True); m.baseline={k:v for k,v in b.model_dump().items() if k in ('nightOut','reply','moveRange')}
    if b.role_type: m.role_type=b.role_type
    m.safe_zone={**(m.safe_zone or {}),'radiusMeters':b.radius}
    s=state(db,mid); s.data={**s.data,'sentinel':b.sentinel,'sensor':b.sensor,'checkinHours':b.checkinHours,'nextCheckin':now()+b.checkinHours*3600000}
    log(db,u,mid,'更新个人基线与守护规则'); db.commit(); return {'ok':True}

@router.post('/members/{mid}/checkin')
@serialized
def checkin(mid:str,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,mid,owner=True); s=state(db,mid); d=copy.deepcopy(s.data)
    pending=db.get(Event,d['sentinelEvent']) if d.get('sentinelEvent') else None
    if pending and pending.member_id==mid and pending.type=='sentinel' and pending.status=='pending':
        pending.score=8; pending.level=level(8); pending.status='done'
        history(db,pending,'本人确认安全：平安签到',u.name,deadline=None)
    samples=(d.get('baselineSamples',[])+[now()])[-30:]
    d.update(checkin=now(),baselineSamples=samples,nextCheckin=now()+d.get('checkinHours',12)*3600000,sentinelEvent=None)
    s.data=d; log(db,u,mid,'本人平安签到'); db.commit(); return {'ok':True}

class Travel(BaseModel):
    destination:str=Field(min_length=1,max_length=80)
    source:Literal['simulation','gps']='simulation'
    latitude:float|None=Field(None,ge=-90,le=90)
    longitude:float|None=Field(None,ge=-180,le=180)
    destination_latitude:float|None=Field(None,ge=-90,le=90)
    destination_longitude:float|None=Field(None,ge=-180,le=180)

@router.post('/members/{mid}/travel')
def travel(mid:str,b:Travel,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,mid,owner=True); p=m.permissions or {}
    if not p.get('location') or not p.get('travel'): raise HTTPException(403,'陪行需要位置和出行授权')
    s=state(db,mid)
    if s.data.get('trip') and s.data['trip']['status']=='active': raise HTTPException(409,'已有进行中的陪行')
    if (b.latitude is None)!=(b.longitude is None): raise HTTPException(422,'出发点经纬度须成对提供')
    if (b.destination_latitude is None)!=(b.destination_longitude is None): raise HTTPException(422,'目的地经纬度须成对提供')
    s.data={**s.data,'trip':{'id':uid(),'destination':b.destination,'source':b.source,'startedAt':now(),'status':'active','origin':{'lat':b.latitude,'lon':b.longitude},'target':{'lat':b.destination_latitude,'lon':b.destination_longitude},'lastPosition':None,'points':0,'track':[]}}
    log(db,u,mid,'开启安全陪行'); db.commit(); return {'ok':True}

@router.post('/members/{mid}/arrive')
def arrive(mid:str,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,mid,owner=True); s=state(db,mid); d=copy.deepcopy(s.data)
    if not d.get('trip') or d['trip']['status']!='active': raise HTTPException(409,'没有进行中的陪行')
    d['trip'].update(status='arrived',endedAt=now()); s.data=d; log(db,u,mid,'本人确认抵达，陪行结束'); db.commit(); return {'ok':True}

class Position(BaseModel):
    latitude:float=Field(ge=-90,le=90)
    longitude:float=Field(ge=-180,le=180)
    accuracy:float=Field(ge=0,le=100000)
def distance(a,b):
    r=math.pi/180; p1,p2=a['lat']*r,b['lat']*r
    v=math.sin((p2-p1)/2)**2+math.cos(p1)*math.cos(p2)*math.sin((b['lon']-a['lon'])*r/2)**2
    return 6371000*2*math.asin(min(1,math.sqrt(v)))

@router.post('/members/{mid}/position')
def position(mid:str,b:Position,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,mid,owner=True)
    if not (m.permissions or {}).get('location') or not (m.permissions or {}).get('travel'): raise HTTPException(403,'位置或出行授权已撤销')
    s=state(db,mid); d=copy.deepcopy(s.data); t=d.get('trip')
    if not t or t['status']!='active' or t['source']!='gps': raise HTTPException(409,'请先开启本机定位陪行')
    point={'lat':b.latitude,'lon':b.longitude,'accuracy':b.accuracy,'ts':now()}
    if t['origin']['lat'] is None: t['origin']=point
    previous=t.get('lastPosition'); t['lastPosition']=point; t['points']+=1
    t['track']=(t.get('track') or [])+[[b.latitude,b.longitude]]
    if len(t['track'])>600: t['track']=t['track'][-600:]
    target=t.get('target') or {}
    if target.get('lat') is not None and b.accuracy<60 and distance(target,point)<100:
        if t.get('arrivalSince') and now()-t['arrivalSince']>=10000:
            t.update(status='arrived',endedAt=now()); log(db,u,mid,'定位连续抵达目的地范围，自动结束陪行')
        else: t['arrivalSince']=t.get('arrivalSince') or now()
    else: t['arrivalSince']=None
    if previous and distance(previous,point)<20: t['stillSince']=t.get('stillSince') or now()
    else: t['stillSince']=None
    if t.get('stillSince') and now()-t['stillSince']>600000 and not t.get('stayEvent'):
        e=new_event(db,u,m,'stay','陪行停留超过10分钟',45,'本机定位持续停留，需本人确认。','gps'); t['stayEvent']=e.id
    radius=(m.safe_zone or {}).get('radiusMeters',500)
    if m.role_type=='儿童' and b.accuracy<100 and distance(t['origin'],point)>radius+b.accuracy and not t.get('zoneEvent'):
        e=new_event(db,u,m,'geofence','离开出发点安全区域',52,'超出以本次出发点为中心的授权安全半径。','gps'); t['zoneEvent']=e.id
    d['trip']=t; s.data=d; db.commit(); return {'ok':True,'status':t['status'],'point':point,'origin':t['origin'],'target':t.get('target'),'track':t.get('track') or [],'points':t['points']}

class Analyze(BaseModel):
    member_id:str
    text:str=Field(min_length=1,max_length=8000)
    source:Literal['text','ocr','voice']='text'
    create_event:bool=False

@router.post('/analyze')
def analyze(b:Analyze,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,b.member_id,owner=True)
    result=fraud.analyze_fraud(b.text)
    result['agentSteps'][0]['desc']=f'{b.source}输入解析；命中 {len(result["matched"])} 类规则。'
    result['agentSteps'][2]['desc']=f'确定性规则评分 {result["score"]}；尚未对该评分进行统计校准。'
    if b.create_event:
        e=new_event(db,u,m,'fraud','可疑信息风险分析',result['score'],result['explanation'],b.source,confirm=False,shared=False,steps=result['agentSteps'])
        result['eventId']=e.id; db.commit()
    return result

@router.post('/assistant')
def chat(b:Analyze,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,b.member_id,owner=True)
    return assistant.respond(b.text,m.name)

class ImageInput(BaseModel):
    image:str=Field(max_length=8000000)

class VoiceInput(BaseModel):
    audio:str=Field(max_length=8000000)

@router.post('/ocr')
def ocr(b:ImageInput,u:User=Depends(get_current_user)):
    try:
        raw=base64.b64decode(b.image.split(',',1)[-1],validate=True)
        if len(raw)>5000000 or not (raw.startswith(b'\x89PNG') or raw.startswith(b'\xff\xd8')): raise ValueError()
    except Exception: raise HTTPException(422,'请上传小于5MB的PNG或JPEG图片')
    if os.name!='nt': raise HTTPException(503,'当前服务器没有配置OCR引擎；请粘贴截图中的文本。Windows版本支持系统OCR。')
    path=None
    try:
        with tempfile.NamedTemporaryFile(suffix='.png',delete=False) as f: f.write(raw); path=f.name
        script=Path(__file__).resolve().parents[2]/'ocr.ps1'
        result=subprocess.run(['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',str(script),path],capture_output=True,timeout=25)
        text=result.stdout.decode('utf-8',errors='replace').strip()
        text=re.sub(r'(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])','',text)
        if result.returncode or not text: raise ValueError()
        corrected=(llm.correct_ocr(text) or '').strip() or None
        return {'text':text,'corrected':corrected,'engine':'Windows 本地 OCR；已用大模型校对识别文字' if corrected else 'Windows 本地 OCR；请核对识别文本'}
    except Exception: raise HTTPException(503,'本机OCR未识别出文本，请检查系统语言包，或粘贴截图文字继续分析。')
    finally:
        if path and os.path.exists(path): os.unlink(path)

@router.post('/voice')
def voice(b:VoiceInput,u:User=Depends(get_current_user)):
    try:
        raw=base64.b64decode(b.audio.split(',',1)[-1],validate=True)
        if len(raw)>4000000 or not raw.startswith(b'RIFF'): raise ValueError()
    except Exception: raise HTTPException(422,'请上传小于4MB的 WAV 音频')
    if not llm.asr_available(): raise HTTPException(503,'当前服务器没有配置语音识别；请改用文本输入。')
    text=llm.transcribe_audio(raw)
    if not text: raise HTTPException(503,'语音识别未返回文本，请重试，或改用文本输入。')
    corrected=(llm.correct_ocr(text) or '').strip() or None
    return {'text':text,'corrected':corrected,'engine':'智谱语音识别；已用大模型校对转写文字' if corrected else '智谱语音识别；请核对转写文本'}

@router.delete('/members/{mid}/activity')
def erase(mid:str,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,mid,owner=True)
    ids=[e.id for e in db.query(Event).filter_by(member_id=mid)]
    db.query(EventDetail).filter(EventDetail.event_id.in_(ids)).delete(synchronize_session=False)
    db.query(Event).filter_by(member_id=mid).delete(); db.query(Notice).filter_by(member_id=mid).delete()
    db.query(Audit).filter_by(member_id=mid).delete(); s=state(db,mid); s.data={'trip':None,'checkin':None,'sentinel':False,'sensor':False,'baselineSamples':[]}
    log(db,u,mid,'本人删除事件、出行与签到数据'); db.commit(); return {'ok':True}

class WatcherInput(BaseModel):
    username:str=Field(min_length=3,max_length=64)
    remove:bool=False

@router.post('/members/{mid}/watchers')
def watchers(mid:str,b:WatcherInput,u:User=Depends(get_current_user),db:Session=Depends(get_db)):
    m=member(db,u,mid,owner=True)
    w=db.query(User).filter_by(username=b.username).first()
    if not w or w.role not in ('family','community'): raise HTTPException(422,'该账号不是家属或社区账号')
    if b.remove:
        if w in m.watchers: m.watchers.remove(w)
        log(db,u,mid,'移除守护人 '+w.name)
    elif w not in m.watchers:
        m.watchers.append(w); log(db,u,mid,'本人绑定守护人 '+w.name)
    db.commit(); return {'ok':True}
