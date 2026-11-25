import type {Result,Stage} from '../api/progress'

export const stages:Record<Stage,string>={none:'尚无面试记录',detected:'面试状态待确认',invited:'收到面试邀请',confirmed:'已约面',cancelled:'面试已取消'}
export const results:Record<Result,string>={pending:'待填写',next_round:'进入下一轮',passed:'面试通过',rejected:'未通过',offer:'收到 Offer',withdrawn:'已退出流程'}
