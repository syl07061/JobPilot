"""本机求职进度库：同步只合并观测到的状态，不删除未出现在本次页面的历史记录。"""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

from sqlalchemy import Boolean, Column, String, Text, create_engine, select
from sqlalchemy.orm import Session, declarative_base

from app.schemas.progress import ProgressObservation, ProgressResultUpdate

Base = declarative_base()


class ProgressRecord(Base):
    __tablename__ = 'job_progress'
    id = Column(String, primary_key=True)
    company = Column(String, nullable=False)
    job_title = Column(String, nullable=False)
    job_url = Column(String)
    resume_exchanged = Column(Boolean, nullable=False, default=False)
    interview_stage = Column(String, nullable=False, default='none')
    manual_interview_stage = Column(String)
    interview_time_text = Column(String)
    signals = Column(Text, nullable=False, default='[]')
    result = Column(String, nullable=False, default='pending')
    note = Column(Text, nullable=False, default='')
    first_seen_at = Column(String, nullable=False)
    last_seen_at = Column(String, nullable=False)
    resume_exchange_time=Column(Text)
    resume_view_time=Column(Text)


class ProgressCheckpoint(Base):
    __tablename__='progress_sync_checkpoints'
    id=Column(String,primary_key=True)
    revision=Column(String,nullable=False)
    record_id=Column(String)


class ProgressStore:
    def __init__(self, root: Path):
        root.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine('sqlite:///' + str(root/'progress.db'),
                                    connect_args={'check_same_thread':False, 'timeout':15})
        Base.metadata.create_all(self.engine)
        # 增量增加可空列，已有进度、检查点和手工结果均保留。
        with self.engine.begin() as connection:
            connection.exec_driver_sql('BEGIN IMMEDIATE')
            columns={row[1] for row in connection.exec_driver_sql('PRAGMA table_info(job_progress)')}
            for column in ('resume_exchange_time','resume_view_time'):
                if column not in columns:connection.exec_driver_sql(f'ALTER TABLE job_progress ADD COLUMN {column} TEXT')

    @staticmethod
    def view(row):
        return {key:getattr(row,key) for key in ('id','company','job_title','job_url','resume_exchanged',
            'interview_stage','manual_interview_stage','interview_time_text','result','note','first_seen_at','last_seen_at')} | {
            'signals':json.loads(row.signals), 'source':'boss_chat_dom',
            'resume_exchange_time':json.loads(row.resume_exchange_time) if row.resume_exchange_time else None,
            'resume_view_time':json.loads(row.resume_view_time) if row.resume_view_time else None,
            'resume_view_status':'viewed' if 'resume_viewed' in json.loads(row.signals) else 'not_observed'}

    def list(self):
        with Session(self.engine) as session:
            return [self.view(row) for row in session.scalars(select(ProgressRecord).order_by(ProgressRecord.last_seen_at.desc()))]

    def is_synced(self, key, revision):
        with Session(self.engine) as session:
            row=session.get(ProgressCheckpoint,key)
            return bool(row and row.revision==revision)

    def remember_skipped(self,key,revision):
        with Session(self.engine) as session:
            previous=session.get(ProgressCheckpoint,key)
            if previous:previous.revision=revision
            else:session.add(ProgressCheckpoint(id=key,revision=revision))
            session.commit()

    def merge(self, observation: ProgressObservation, *, with_change=False):
        identity = json.dumps([observation.company, observation.job_url or observation.job_title], ensure_ascii=False)
        ident = hashlib.sha256(identity.encode()).hexdigest()[:32]
        now = datetime.now(timezone.utc).isoformat()
        with Session(self.engine) as session:
            checkpoint=session.get(ProgressCheckpoint,observation.sync_key) if observation.sync_key else None
            # 同一会话后来出现公开岗位链接时仍关联原岗位，避免仅因链接从无到有产生重复。
            associated=session.get(ProgressRecord,checkpoint.record_id) if checkpoint and checkpoint.record_id else None
            if associated and associated.company==observation.company and associated.job_title==observation.job_title:ident=associated.id
            row = session.get(ProgressRecord, ident)
            before=self.view(row) if row else None
            if row is None:
                row = ProgressRecord(id=ident, company=observation.company, job_title=observation.job_title,
                    job_url=observation.job_url, resume_exchanged=False, interview_stage='none',
                    signals='[]', result='pending', note='', first_seen_at=now, last_seen_at=now)
                session.add(row)
            row.resume_exchanged = row.resume_exchanged or observation.resume_exchanged
            if observation.job_url and not row.job_url:row.job_url=observation.job_url
            # 不因重读旧邀请把“已确认”回退；明确取消事件可以更新为取消。
            rank={'none':0,'detected':1,'invited':2,'confirmed':3,'cancelled':4}
            if rank[observation.interview_stage] >= rank[row.interview_stage]:
                row.interview_stage = observation.interview_stage
                if observation.interview_time_text:row.interview_time_text=observation.interview_time_text
            row.signals=json.dumps(sorted(set(json.loads(row.signals)) | set(observation.signals)))
            row.last_seen_at=now
            for field in ('resume_exchange_time','resume_view_time'):
                event_time=getattr(observation,field)
                if event_time is not None:
                    old=json.loads(getattr(row,field)) if getattr(row,field) else None
                    # 没有实际时间则不回填；原文未变时保留原采集日期，避免“昨天”随同步漂移。
                    if old is None or any(old.get(key)!=value for key,value in event_time.model_dump().items()):
                        setattr(row,field,json.dumps({**event_time.model_dump(),'captured_at':now},ensure_ascii=False))
            if observation.sync_key:
                session.merge(ProgressCheckpoint(id=observation.sync_key,revision=observation.sync_revision,record_id=ident))
            view=self.view(row)
            change='new' if before is None else 'updated' if any(before[k]!=view[k] for k in ('resume_exchanged','interview_stage','interview_time_text','signals','job_url','resume_exchange_time','resume_view_time')) else 'unchanged'
            session.commit()
            return view | ({'change':change} if with_change else {})

    def update_result(self, ident: str, update: ProgressResultUpdate):
        with Session(self.engine) as session:
            row=session.get(ProgressRecord,ident)
            if row is None:raise KeyError(ident)
            if row.interview_stage=='none':raise ValueError('尚无面试记录，不能填写面试结果')
            row.result,row.note=update.result,update.note
            if update.manual_interview_stage is not None:
                row.manual_interview_stage=None if update.manual_interview_stage=='auto' else update.manual_interview_stage
            session.commit()
            return self.view(row)
