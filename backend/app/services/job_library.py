"""精选岗位库：仅持久化高于阈值的有效评分，不调用浏览器或大模型。"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import Column, Integer, String, Text, Float, create_engine, select, delete, func, or_, text
from sqlalchemy.orm import Session, declarative_base

from app.core.redaction import scrub
from app.schemas.search import DirectSearchTask, JobView
from app.services.ai_review import REVIEW_RULE_VERSION, Requirement, score, named_company

Base=declarative_base()


class LibrarySettings(Base):
    __tablename__='library_settings'
    id=Column(Integer,primary_key=True)
    score_threshold=Column(Integer,nullable=False)


class CuratedJob(Base):
    __tablename__='curated_jobs'
    id=Column(String,primary_key=True)
    url=Column(String,nullable=False,unique=True)
    title=Column(String,nullable=False)
    company=Column(String,nullable=False)
    score=Column(Integer,nullable=False)
    job_json=Column(Text,nullable=False)
    requirements_json=Column(Text,nullable=False)
    task_id=Column(String,nullable=False)
    resume_version=Column(Integer,nullable=False)
    resume_parsed_at=Column(String,nullable=False)
    rule_version=Column(String,nullable=False)
    model=Column(String)
    reviewed_at=Column(String)
    order_at=Column(Float,nullable=False)
    first_added_at=Column(String,nullable=False)
    updated_at=Column(String,nullable=False)


class LibraryDismissal(Base):
    """仅保留岗位URL摘要，避免用户删掉的岗位被历史整理或后续复筛重新加入。"""
    __tablename__='library_dismissals'
    id=Column(String,primary_key=True)
    deleted_at=Column(String,nullable=False)


def public_job_url(value):
    if not isinstance(value,str):raise ValueError('missing URL')
    u=urlsplit(value)
    if (u.scheme!='https' or u.hostname not in {'www.zhipin.com','zhipin.com'} or u.username or u.password
            or u.port not in (None,443) or not u.path.startswith('/job_detail/') or not u.path.endswith('.html')):
        raise ValueError('invalid URL')
    return urlunsplit(('https','www.zhipin.com',u.path,'',''))


def candidates(task,review,profile,fallback_time):
    """只接纳当前档案和当前规则的成功评分，重新计算分数防止不完整记录混入。"""
    if (task.state!='completed' or review.get('state')!='completed'
            or review.get('rule_version')!=REVIEW_RULE_VERSION
            or review.get('resume_version')!=profile['version']
            or review.get('resume_parsed_at')!=profile['parsed_at']):
        return [],1
    reviewed_at=review.get('completed_at')
    order_at=fallback_time
    if reviewed_at:
        stamp=datetime.fromisoformat(reviewed_at)
        if stamp.tzinfo is None:raise ValueError('missing review timezone')
        order_at=stamp.timestamp()
    jobs={job.id:job for job in task.jobs}
    output=[];skipped=0
    for match in review.get('matches',[]):
        try:
            job=jobs[match['id']].model_copy(deep=True)
            company=named_company(job.fields.get('company'))
            if not company or not job.fields.get('title') or not isinstance(job.fields.get('jd'),str) or not job.fields['jd'].strip():
                raise ValueError('missing fields')
            url=public_job_url(job.fields.get('url'))
            requirements=[Requirement.model_validate(item) for item in match['requirements']]
            requirements=[item for item in requirements if item.category!='软性要求']
            value=match['score']
            if not requirements or type(value) is not int or not 0<=value<=100 or score(requirements)!=value:
                raise ValueError('invalid score')
            ident=hashlib.sha256(url.encode()).hexdigest()[:32]
            job.fields['url']=url
            job.id=ident
            output.append({'id':ident,'url':url,'title':job.fields['title'],'company':company,'score':value,
                'job_json':json.dumps(scrub(job.model_dump(mode='json')),ensure_ascii=False),
                'requirements_json':json.dumps([item.model_dump() for item in requirements],ensure_ascii=False),
                'task_id':task.id,'resume_version':profile['version'],'resume_parsed_at':profile['parsed_at'],
                'rule_version':REVIEW_RULE_VERSION,'model':review.get('model'),'reviewed_at':reviewed_at,'order_at':order_at})
        except (ValueError,KeyError,TypeError,AttributeError):skipped+=1
    return output,skipped


class JobLibrary:
    def __init__(self,root:Path,tasks_root:Path,reviews_root:Path,profile_reader):
        root.mkdir(parents=True,exist_ok=True)
        self.engine=create_engine('sqlite:///'+str(root/'library.db'),connect_args={'check_same_thread':False,'timeout':15})
        Base.metadata.create_all(self.engine)
        with self.engine.begin() as connection:
            connection.exec_driver_sql('INSERT OR IGNORE INTO library_settings (id,score_threshold) VALUES (1,80)')
        self.tasks_root,self.reviews_root,self.profile_reader=tasks_root,reviews_root,profile_reader
        self.lock=Lock()

    def threshold(self):
        with Session(self.engine) as session:return session.get(LibrarySettings,1).score_threshold

    def current_profile(self):
        view=self.profile_reader()
        return view['profile'] if view.get('is_current') else None

    @staticmethod
    def item(row,*,detail=False):
        job=JobView.model_validate_json(row.job_json)
        body={key:getattr(row,key) for key in ('id','url','title','company','score','task_id','resume_version',
            'resume_parsed_at','rule_version','model','reviewed_at','first_added_at','updated_at')}
        body['fields']=job.fields
        if detail:
            body.update(job=job.model_dump(mode='json'),requirements=json.loads(row.requirements_json))
        return body

    def list(self,query='',offset=0,limit=30):
        profile=self.current_profile()
        with Session(self.engine) as session:
            threshold=session.get(LibrarySettings,1).score_threshold
            base=select(CuratedJob).where(CuratedJob.score>threshold,CuratedJob.rule_version==REVIEW_RULE_VERSION)
            if profile:
                base=base.where(CuratedJob.resume_version==profile['version'],CuratedJob.resume_parsed_at==profile['parsed_at'])
            else:base=base.where(False)
            all_count=session.scalar(select(func.count()).select_from(CuratedJob))
            current_count=session.scalar(select(func.count()).select_from(base.subquery()))
            if query:
                base=base.where(or_(CuratedJob.title.contains(query,autoescape=True),CuratedJob.company.contains(query,autoescape=True)))
            count=session.scalar(select(func.count()).select_from(base.subquery()))
            rows=session.scalars(base.order_by(CuratedJob.score.desc(),CuratedJob.updated_at.desc()).offset(offset).limit(limit))
            return {'items':[self.item(row) for row in rows],'total':count,'offset':offset,'limit':limit,
                    'score_threshold':threshold,'stale_count':all_count-current_count,'profile_current':bool(profile)}

    def get(self,ident):
        with Session(self.engine) as session:
            row=session.get(CuratedJob,ident)
            if row is None:raise KeyError(ident)
            item=self.item(row,detail=True)
            profile=self.current_profile()
            item['stale']=not profile or row.resume_version!=profile['version'] or row.resume_parsed_at!=profile['parsed_at'] or row.rule_version!=REVIEW_RULE_VERSION
            return item

    def remove(self,ident):
        with self.lock, Session(self.engine) as session:
            session.execute(text('BEGIN IMMEDIATE'))
            row=session.get(CuratedJob,ident)
            dismissed=session.get(LibraryDismissal,ident)
            if row is None and dismissed is None:raise KeyError(ident)
            if dismissed is None:
                session.add(LibraryDismissal(id=ident,deleted_at=datetime.now(timezone.utc).isoformat()))
            if row is not None:session.delete(row)
            session.commit()
        return {'id':ident,'deleted':True}

    def _apply(self,values,new_threshold=None):
        now=datetime.now(timezone.utc).isoformat()
        latest={}
        for value in values:
            if value['id'] not in latest or value['order_at']>latest[value['id']]['order_at']:latest[value['id']]=value
        summary={'added':0,'updated':0,'removed':0}
        with Session(self.engine) as session:
            session.execute(text('BEGIN IMMEDIATE'))
            settings=session.get(LibrarySettings,1)
            if new_threshold is not None:settings.score_threshold=new_threshold
            threshold=settings.score_threshold
            profile=self.current_profile()
            for value in latest.values():
                if not profile or value['resume_version']!=profile['version'] or value['resume_parsed_at']!=profile['parsed_at']:continue
                if session.get(LibraryDismissal,value['id']) is not None:continue
                row=session.get(CuratedJob,value['id'])
                if row and row.rule_version==value['rule_version'] and row.resume_version==value['resume_version'] and row.resume_parsed_at==value['resume_parsed_at'] and row.order_at>value['order_at']:continue
                if value['score']<=threshold:
                    if row:session.delete(row);summary['removed']+=1
                    continue
                if row:
                    changed=any(getattr(row,key)!=item for key,item in value.items())
                    if not changed:continue
                    for key,item in value.items():setattr(row,key,item)
                    row.updated_at=now;summary['updated']+=1
                else:
                    session.add(CuratedJob(**value,first_added_at=now,updated_at=now));summary['added']+=1
            session.flush()
            removed=session.execute(delete(CuratedJob).where(CuratedJob.score<=threshold))
            summary['removed']+=removed.rowcount
            session.commit()
            return {**summary,'score_threshold':threshold}

    def reconcile(self,new_threshold=None):
        """用户触发的本地整理，旧评分不匹配当前简历／规则时不冒充有效评分。"""
        with self.lock:
            profile=self.current_profile();values=[];skipped=0
            if profile:
                for path in sorted(self.reviews_root.glob('*.json')):
                    try:
                        task=DirectSearchTask.model_validate_json((self.tasks_root/path.name).read_text(encoding='utf-8'))
                        if task.id!=path.stem:raise ValueError('task identity')
                        with path.open(encoding='utf-8') as stream:
                            review=json.load(stream)
                            fallback_time=os.fstat(stream.fileno()).st_mtime
                        found,invalid=candidates(task,review,profile,fallback_time)
                        values.extend(found);skipped+=invalid
                    except (OSError,ValueError,KeyError,TypeError,AttributeError):skipped+=1
            result=self._apply(values,new_threshold)
            return {**result,'skipped':skipped,'profile_current':bool(profile),
                    'message':'已按当前有效评分整理精选岗位，未调用模型。' if profile else '阈值已保存；请先解析最新简历，再整理已有评分。'}

    async def review_completed(self,task,review):
        from starlette.concurrency import run_in_threadpool
        def ingest():
            with self.lock:
                profile=self.current_profile()
                if not profile:return {'state':'skipped','message':'简历已变化，未自动入库；请先解析并重新复筛。'}
                values,skipped=candidates(task,review,profile,datetime.now(timezone.utc).timestamp())
                return {'state':'completed',**self._apply(values),'skipped':skipped}
        return await run_in_threadpool(ingest)
