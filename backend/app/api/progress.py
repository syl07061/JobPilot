from functools import lru_cache
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,ConfigDict,Field

from app.core.config import PROJECT_ROOT,get_settings
from app.schemas.progress import ManualProgressInput, ProgressResultUpdate
from app.services.progress import ProgressStore
from app.services.progress_sync import ProgressSync
from app.integrations.boss_direct.progress import BossProgressReader
from app.integrations.collector import CollectorError

router=APIRouter(prefix='/progress',tags=['progress'])


@lru_cache
def get_progress():
    settings=get_settings()
    root=PROJECT_ROOT/'data/progress'
    store=ProgressStore(root)
    return ProgressSync(store,BossProgressReader(str(settings.chrome_cdp_url),
        PROJECT_ROOT/'data/direct_collector',settings.collector_daily_limit),root)


class SyncRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    max_conversations:int=Field(default=5,ge=1,le=20,strict=True)


@router.get('')
def list_progress(service=Depends(get_progress)):
    return {'items':service.store.list(),'sync':dict(service.state),'budget':service.reader.budget.status()}


@router.post('',status_code=201)
def add_manual(body:ManualProgressInput,service=Depends(get_progress)):
    return service.store.save_manual(body)


@router.put('/{ident}/manual')
def edit_manual(ident:str,body:ManualProgressInput,service=Depends(get_progress)):
    try:return service.store.save_manual(body,ident)
    except KeyError:raise HTTPException(404,'求职进度记录不存在') from None
    except ValueError as exc:raise HTTPException(422,str(exc)) from None


@router.post('/sync',status_code=202)
async def start_sync(body:SyncRequest,service=Depends(get_progress)):
    try:return service.start(body.max_conversations)
    except CollectorError as exc:raise HTTPException(409,str(exc)) from None


@router.post('/sync/stop')
async def stop_sync(service=Depends(get_progress)):
    service.stop_event.set()
    return dict(service.state)


@router.put('/{ident}/result')
def update_result(ident:str,body:ProgressResultUpdate,service=Depends(get_progress)):
    try:return service.store.update_result(ident,body)
    except KeyError:raise HTTPException(404,'求职进度记录不存在') from None
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
