"""Explain source readiness and search limits to external callers."""
from .catalog import SOURCES


def source_readiness(store, tasks):
    states = store.sources()
    health = tasks.health.snapshot()
    with store.connect() as db:
        latest = {r['source']:dict(r) for r in db.execute('SELECT source,id,error_code,status FROM runs WHERE id IN (SELECT max(id) FROM runs GROUP BY source)')}
    rows=[]
    for source in SOURCES:
        row={**source,**states[source['id']],
             'retrieval_mode':tasks.searches.retrieval.mode(source),
             'inventory':tasks.searches.retrieval.state(source['id'])}
        saved=tasks.sessions.path(source['id']).exists()
        last=latest.get(source['id'],{})
        if not source['adapter']:
            readiness='not_implemented'
        elif row['status'] in {'running','waiting_login'}:
            readiness=row['status']
        elif row['status']=='needs_login' or (source['login'] and not saved):
            readiness='login_required'
        elif row['status']=='error':
            readiness='network_blocked' if last.get('error_code')=='NETWORK_ACCESS_DENIED' else 'error'
        else:
            readiness='ready'
        rows.append({**row,'session_saved':saved,'readiness':readiness,'last_task_id':last.get('id'),'error_code':last.get('error_code'),'health':health[source['id']]})
    return rows


def explain_search(result, coverage, sources):
    selected={s['id'] for s in coverage['sources']}
    observations=[s for s in sources if s['id'] in selected]
    warnings,actions=[],[]
    for source in observations:
        ready=source['readiness']
        if ready=='ready':
            continue
        codes={'network_blocked':'NETWORK_ACCESS_DENIED','login_required':'AUTH_REQUIRED','not_implemented':'SOURCE_NOT_IMPLEMENTED','running':'COLLECTION_RUNNING','waiting_login':'LOGIN_IN_PROGRESS','error':'COLLECTION_FAILED'}
        code=codes[ready]
        warnings.append({'code':code,'source':source['id'],'task_id':source.get('last_task_id'),'message':source.get('message') or {'AUTH_REQUIRED':'账号持有人需要登录','SOURCE_NOT_IMPLEMENTED':'来源尚未接入'}.get(code,'任务进行中')})
        if ready=='login_required':
            if source['login']:
                actions.append({'type':'owner_login','method':'POST','path':f"/api/v1/sources/{source['id']}/login",'body':{},'requires_user':True})
            else:
                actions.append({'type':'open_source','source':source['id'],'url':source['url'],'requires_user':True,'message':'请先核对原站的验证提示，再手动刷新该来源'})
        elif ready in {'running','waiting_login'} and source.get('last_task_id'):
            actions.append({'type':'poll_task','method':'GET','path':f"/api/v1/collections/{source['last_task_id']}",'requires_user':False})
        elif ready=='network_blocked':
            actions.append({'type':'check_runtime_network','source':source['id'],'requires_user':True,'message':'先修复产品运行环境的外网访问，再重试采集；重复本地搜索不会新增职位'})
    if coverage['uncovered_companies']:
        warnings.append({'code':'COMPANIES_NOT_COVERED','companies':coverage['uncovered_companies'],'message':'部分公司没有匹配的已启用来源'})
    if coverage['missing_description']:
        warnings.append({'code':'MISSING_DESCRIPTIONS','count':coverage['missing_description'],'message':'描述缺失可能导致正则漏报'})
    if coverage.get('incomplete_details'):
        warnings.append({'code':'DETAILS_INCOMPLETE','count':coverage['incomplete_details'],'message':'部分职位仍为摘要或旧版详情，可能缺少任职要求'})
    if coverage.get('stale_count'):
        warnings.append({'code':'STALE_OBSERVATIONS','count':coverage['stale_count'],'message':'部分职位超过7天未观察到，投递前请核对原站'})
    has_data=coverage['scope_count']>0
    status='matches' if result['jobs'] else 'no_match' if has_data else 'no_data'
    bad=any(s['readiness'] in {'network_blocked','login_required','not_implemented','error'} for s in observations) or bool(coverage['uncovered_companies'])
    if has_data:
        data_status='partial' if warnings else 'available'
    elif any(s['readiness'] in {'running','waiting_login'} for s in observations):
        data_status='pending'
    else:
        data_status='unavailable' if bad else 'not_collected'
    return {'search_status':status,'data_status':data_status,'warnings':warnings,'next_actions':actions}
