from functools import lru_cache
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import PROJECT_ROOT
from app.api.resumes import get_resume_parser
from app.services.job_library import JobLibrary

router=APIRouter(prefix='/library',tags=['library'])


@lru_cache
def get_library():
    return JobLibrary(PROJECT_ROOT/'data/library',PROJECT_ROOT/'data/direct_tasks',PROJECT_ROOT/'data/ai_reviews',
                      lambda:get_resume_parser().view())


class LibrarySettingsUpdate(BaseModel):
    model_config=ConfigDict(extra='forbid')
    score_threshold:int=Field(ge=0,le=100,strict=True)


@router.get('/settings')
def settings(service=Depends(get_library)):
    return {'score_threshold':service.threshold(),'comparison':'strictly_greater'}


@router.put('/settings')
def configure(body:LibrarySettingsUpdate,service=Depends(get_library)):
    return service.reconcile(body.score_threshold)


@router.post('/import-scored')
def import_scored(service=Depends(get_library)):
    if not service.current_profile():raise HTTPException(422,'请先解析最新简历；不把旧档案的评分当作当前有效评分。')
    return service.reconcile()


@router.get('')
def list_library(q:str=Query(default='',max_length=200),offset:int=Query(default=0,ge=0),
                 limit:int=Query(default=30,ge=1,le=100),service=Depends(get_library)):
    return service.list(q.strip(),offset,limit)


@router.get('/{ident}')
def detail(ident:str,service=Depends(get_library)):
    try:return service.get(ident)
    except KeyError:raise HTTPException(404,'精选岗位不存在或已不符合当前入库规则。') from None


@router.delete('/{ident}')
def remove(ident:str,service=Depends(get_library)):
    try:return service.remove(ident)
    except KeyError:raise HTTPException(404,'精选岗位不存在。') from None
