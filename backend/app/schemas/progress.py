"""平台观测与手动进度分别校验；手动填写不作为平台证据。"""
from typing import Literal
from urllib.parse import urlsplit, urlunsplit
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator, field_validator

InterviewStage = Literal['none', 'detected', 'invited', 'confirmed', 'cancelled']
InterviewResult = Literal['pending', 'next_round', 'passed', 'rejected', 'offer', 'withdrawn']


class BossEventTime(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    text:str=Field(min_length=1,max_length=60,pattern=r'^[\d\s年月日昨天今前周星期一二三四五六七上下午夜早晚午:：./-]+$')
    basis:Literal['message_label','preceding_group']


class ProgressObservation(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    company: str = Field(min_length=1, max_length=300)
    job_title: str = Field(min_length=1, max_length=300)
    job_url: str | None = Field(default=None, max_length=1000)
    resume_exchanged: bool = False
    interview_stage: InterviewStage = 'none'
    interview_time_text: str | None = Field(default=None, max_length=200)
    resume_exchange_time: BossEventTime | None = None
    resume_view_time: BossEventTime | None = None
    signals: list[Literal['resume_sent', 'resume_exchange_completed', 'interview_invited',
                          'interview_confirmed', 'interview_cancelled', 'interview_record', 'resume_viewed']] = Field(max_length=10)
    sync_key: str | None = Field(default=None,pattern=r'^[a-f0-9]{64}$')
    sync_revision: str | None = Field(default=None,pattern=r'^[a-f0-9]{64}$')

    @field_validator('job_url')
    @classmethod
    def public_job_url(cls, value):
        if value is None:return None
        url=urlsplit(value)
        if (url.scheme!='https' or url.hostname not in {'www.zhipin.com','zhipin.com'}
                or not url.path.startswith('/job_detail/') or not url.path.endswith('.html')
                or url.username or url.password or url.port not in (None,443)):
            raise ValueError('仅接受BOSS公开岗位详情链接')
        return urlunsplit(('https',url.hostname,url.path,'',''))

    @model_validator(mode='after')
    def confirmed_signals(self):
        if bool(self.sync_key)!=bool(self.sync_revision):raise ValueError('同步标识与状态摘要须同时提供')
        if self.resume_exchange_time and not self.resume_exchanged:raise ValueError('交换时间须有发送成功证据')
        if self.resume_view_time and 'resume_viewed' not in self.signals:raise ValueError('查看时间须有明确的简历查看证据')
        if self.resume_exchanged != bool(set(self.signals) & {'resume_sent', 'resume_exchange_completed'}):
            raise ValueError('简历交换状态必须有明确的平台证据')
        signal = {'detected':'interview_record', 'invited':'interview_invited', 'confirmed':'interview_confirmed', 'cancelled':'interview_cancelled'}.get(self.interview_stage)
        if signal and signal not in self.signals:raise ValueError('面试状态必须有明确的平台证据')
        if not self.resume_exchanged and self.interview_stage == 'none' and 'resume_viewed' not in self.signals:raise ValueError('仅沟通不计入求职进度')
        return self


class ProgressResultUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    result: InterviewResult
    note: str = Field(default='', max_length=2000)
    manual_interview_stage: Literal['auto','invited','confirmed','cancelled'] | None = None
    interview_at: AwareDatetime | None = None


class ManualProgressInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    company: str = Field(min_length=1, max_length=300)
    job_title: str = Field(default='', max_length=300)
    channel: str = Field(default='', max_length=100)
    interview_at: AwareDatetime | None = None
    interview_stage: Literal['detected','invited','confirmed','cancelled'] = 'invited'
    result: InterviewResult = 'pending'
    note: str = Field(default='', max_length=2000)
