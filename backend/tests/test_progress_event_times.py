import sqlite3
import pytest
from pydantic import ValidationError

from app.schemas.progress import ProgressObservation,ProgressResultUpdate
from app.services.progress import ProgressStore


def observed(**changes):
    return ProgressObservation(company='示例公司',job_title='后端工程师',
        **({'signals':['resume_sent'],'resume_exchanged':True}|changes))


def test_missing_times_are_not_replaced_by_sync_time(tmp_path):
    store=ProgressStore(tmp_path)
    row=store.merge(observed())
    assert row['last_seen_at'] and row['resume_exchange_time'] is None and row['resume_view_time'] is None
    assert row['resume_view_status']=='not_observed'
    sent={'text':'11-20 15:05','basis':'preceding_group'}
    view={'text':'11-20 15:10','basis':'message_label'}
    row=store.merge(observed(signals=['resume_sent','resume_viewed'],resume_exchange_time=sent,resume_view_time=view),with_change=True)
    assert row['change']=='updated' and row['resume_view_status']=='viewed'
    assert row['resume_exchange_time']['text']=='11-20 15:05'
    assert row['resume_view_time']['text']=='11-20 15:10'
    first_capture=row['resume_exchange_time']['captured_at']
    # 再次同步既不抹掉历史查看证据，也不把旧事件改成当前同步时间。
    later=store.merge(observed(resume_exchange_time=sent),with_change=True)
    assert later['change']=='unchanged' and later['resume_view_status']=='viewed'
    assert later['resume_view_time']==row['resume_view_time']
    assert later['resume_exchange_time']['captured_at']==first_capture
    store.engine.dispose()


def test_old_database_adds_time_fields_without_losing_results(tmp_path):
    store=ProgressStore(tmp_path)
    row=store.merge(observed(interview_stage='detected',signals=['resume_sent','interview_record']))
    store.update_result(row['id'],ProgressResultUpdate(result='next_round',note='保留备注'))
    store.engine.dispose()
    with sqlite3.connect(tmp_path/'progress.db') as connection:
        connection.execute('ALTER TABLE job_progress DROP COLUMN resume_exchange_time')
        connection.execute('ALTER TABLE job_progress DROP COLUMN resume_view_time')
    reopened=ProgressStore(tmp_path)
    item=reopened.list()[0]
    assert item['id']==row['id'] and item['result']=='next_round' and item['note']=='保留备注'
    assert item['resume_exchange_time'] is None and item['resume_view_time'] is None
    reopened.engine.dispose()


def test_event_times_require_matching_platform_evidence():
    with pytest.raises(ValidationError):observed(resume_view_time={'text':'11-20 15:05','basis':'message_label'})
    with pytest.raises(ValidationError):observed(resume_exchange_time={'text':'PRIVATE_FILE.pdf','basis':'message_label'})
    # 只有查看标记也可保留，但不编造发送时间或发送成功信号。
    view_only=observed(resume_exchanged=False,signals=['resume_viewed'])
    assert not view_only.resume_exchanged and view_only.resume_exchange_time is None
