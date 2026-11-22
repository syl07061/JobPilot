import pytest
from pydantic import ValidationError

from app.schemas.progress import ProgressObservation, ProgressResultUpdate
from app.services.progress import ProgressStore


def observed(**changes):
    return ProgressObservation(company='示例公司',job_title='后端工程师',
        **({'resume_exchanged':True,'signals':['resume_sent']} | changes))


def test_conversation_and_resume_requests_are_not_confirmed_progress():
    with pytest.raises(ValidationError):observed(resume_exchanged=False,signals=[])
    with pytest.raises(ValidationError):observed(signals=[])
    with pytest.raises(ValidationError):observed(signals=['resume_requested'])
    with pytest.raises(ValidationError):observed(interview_stage='confirmed')


def test_deduplication_restart_and_manual_results_are_preserved(tmp_path):
    store=ProgressStore(tmp_path)
    row=store.merge(observed())
    with pytest.raises(ValueError):store.update_result(row['id'],ProgressResultUpdate(result='passed'))
    invite=observed(interview_stage='invited',signals=['resume_sent','interview_invited'])
    store.merge(invite)
    store.merge(observed(interview_stage='confirmed',signals=['resume_sent','interview_confirmed'],interview_time_text='11月24日 14:00'))
    store.update_result(row['id'],ProgressResultUpdate(result='next_round',note='第二轮待安排',manual_interview_stage='confirmed'))
    store.merge(invite)  # 旧列表不会回退进度，也不会覆盖用户填写的面试结果。
    store.engine.dispose()
    reopened=ProgressStore(tmp_path)
    rows=reopened.list()
    assert len(rows)==1 and rows[0]['interview_stage']=='confirmed'
    assert rows[0]['result']=='next_round' and rows[0]['note']=='第二轮待安排'
    assert rows[0]['manual_interview_stage']=='confirmed'
    assert rows[0]['interview_time_text']=='11月24日 14:00'
    assert set(rows[0]['signals'])=={'resume_sent','interview_invited','interview_confirmed'}
    reopened.merge(ProgressObservation(company='示例公司',job_title='前端工程师',resume_exchanged=True,signals=['resume_exchange_completed']))
    assert len(reopened.list())==2
    reopened.engine.dispose()


def test_interview_invitation_does_not_invent_resume_exchange(tmp_path):
    store=ProgressStore(tmp_path)
    row=store.merge(observed(resume_exchanged=False,interview_stage='invited',signals=['interview_invited']))
    assert not row['resume_exchanged'] and row['interview_stage']=='invited'
    store.engine.dispose()


def test_job_links_do_not_persist_session_parameters():
    row=observed(job_url='https://www.zhipin.com/job_detail/example.html?token=private#fragment')
    assert row.job_url=='https://www.zhipin.com/job_detail/example.html'
    for url in ('https://evil.invalid/job_detail/a.html','https://www.zhipin.com/web/geek/chat','https://user:password@www.zhipin.com/job_detail/a.html'):
        with pytest.raises(ValidationError):observed(job_url=url)
