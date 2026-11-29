"""Exercise the independent workspace against an isolated server and fixture data."""
import json
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.server import make_handler
from src.storage import Store
from src.tasks import Tasks
from src.catalog import DEFAULTS
from src.adapters.base import browser_launch
from src.public_sector import collect_source, SOURCES
from playwright.sync_api import sync_playwright


def main():
    artifacts=Path('artifacts');artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        store=Store(directory);store.save_settings({**DEFAULTS,'auto_refresh':False})
        original=store.settings();tasks=Tasks(store)
        server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(store,tasks,'test',0));port=server.server_port
        server.RequestHandlerClass=make_handler(store,tasks,'test',port)
        public=store.public_sector
        public.ingest('guopin-public',[{'external_id':'one','title':'测试数据 · 国企软件工程师','unit':'示例国企','sector':'state_owned','sector_evidence':'原站标注国企','kind':'job','url':'https://example.test/job/1','location':'北京','education':'本科','description':'测试数据，不是真实招聘。Python研发，计算机专业。','detail_kind':'full','deadline':'2030-01-01','registration_start':'2020-01-01','recruitment_label':'校园招聘'}])
        public.ingest('shanghai-public',[{'external_id':'two','title':'测试数据 · 研究院公开招聘公告','unit':'','sector':'institution','kind':'announcement','url':'https://example.test/notice','location':'上海','description':'测试数据，不是真实招聘。查看附件岗位表。','detail_kind':'full','deadline':'','attachments':[{'name':'岗位表.xlsx','url':'https://example.test/jobs.xlsx'}]}])
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        errors=[]
        try:
            with sync_playwright() as p:
                browser=browser_launch(p,True);page=browser.new_page(viewport={'width':1440,'height':1080})
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(f'http://127.0.0.1:{port}/public-sector')
                page.locator('.public-record').first.wait_for()
                assert page.locator('.public-record').count()==2
                assert page.locator('#companies').count()==0
                page.locator('#public-sector').select_option('institution')
                page.wait_for_function("()=>document.querySelectorAll('.public-record').length===1")
                page.get_by_role('button',name='测试数据 · 研究院公开招聘公告',exact=True).click()
                assert page.locator('#public-detail').is_visible()
                assert '时间待核对' in page.locator('#public-deadline-evidence').inner_text()
                assert page.locator('#public-attachment-list a').get_attribute('href')=='https://example.test/jobs.xlsx'
                page.locator('#public-note').fill('准备岗位表')
                page.locator('#public-close').click()
                page.get_by_role('button',name='测试数据 · 研究院公开招聘公告',exact=True).click()
                assert page.locator('#public-note').input_value()=='准备岗位表'
                page.locator('#public-save-note').click()
                page.wait_for_function("()=>document.querySelector('#public-note-status').textContent==='备注已保存'")
                page.locator('#public-detail-favorite').click()
                page.wait_for_function("()=>document.querySelector('#public-detail-favorite').textContent.includes('已关注')")
                page.locator('#public-close').click()
                page.locator('#public-reset').click()
                page.wait_for_function("()=>document.querySelectorAll('.public-record').length===2")
                page.locator('#public-favorites').click()
                page.wait_for_function("()=>document.querySelectorAll('.public-record').length===1")
                page.locator('#public-all').click()
                page.wait_for_function("()=>document.querySelectorAll('.public-record').length===2")
                page.locator('.public-regex summary').click()
                page.locator('#public-regex').fill('Python')
                page.locator('#public-search').click()
                page.wait_for_function("()=>document.querySelectorAll('.public-record').length===1")
                page.locator('#public-reset').click()
                page.wait_for_function("()=>document.querySelectorAll('.public-record').length===2")
                page.screenshot(path=str(artifacts/'public-sector-desktop.png'),full_page=True)
                page.set_viewport_size({'width':390,'height':844})
                page.screenshot(path=str(artifacts/'public-sector-mobile.png'),full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), 'Mobile overflow'
                page.locator('#source-guopin-public').uncheck()
                page.wait_for_function("()=>document.querySelectorAll('.public-record').length===1")
                assert public.settings()['sources']==[s['id'] for s in SOURCES if s['id']!='guopin-public']
                assert store.settings()==original
                page.reload();page.locator('.public-record').first.wait_for()
                assert not page.locator('#source-guopin-public').is_checked()
                assert not errors,errors
                context=browser.new_context();fixture=context.new_page();requests=[]
                def route_public(route):
                    if '/api/jobs/v1/list' in route.request.url:
                        body=route.request.post_data_json;number=body['page'];requests.append((number,route.request.headers.get('subsite')))
                        raw={'job_id':str(number),'job_name':'测试岗位','company_name':'示例单位','contents':'研发职责与要求','company_info':{'nature_cn':'国企' if number==1 else '事业单位'}}
                        items=[raw,dict(raw,job_id='private',company_info={'nature_cn':'民营企业'})] if number==1 else [raw]
                        route.fulfill(content_type='application/json',body=json.dumps({'code':200,'data':{'page':number,'total':21,'list':items}}))
                    else:
                        route.fulfill(content_type='text/html',body='''<script>fetch('/api/jobs/v1/list',{method:'POST',headers:{'Content-Type':'application/json','subsite':'fixture-site'},body:JSON.stringify({page:1,page_size:20})})</script>''')
                context.route('**/*',route_public);batches=[]
                collect_source(fixture,{'id':'guopin-public','adapter':'guopin','url':'https://gp-api.iguopin.com/fixture'},lambda:True,lambda rows:batches.extend(rows),lambda text:None,{})
                assert [r['external_id'] for r in batches]==['1','2']
                assert requests==[(1,'fixture-site'),(2,'fixture-site')]
                assert batches[1]['sector']=='institution'
                context.unroute('**/*')
                def regional_route(route):
                    if route.request.url.endswith('.png'):route.fulfill(status=404,body='')
                    elif route.request.url.endswith('/sydwgkzp/'):
                        route.fulfill(content_type='text/html; charset=utf-8',body='<a href="./202611/t20261129_fixture.html"><span>公开招聘公告</span><div>2026-11-29</div></a>')
                    else:route.fulfill(content_type='text/html; charset=utf-8',body='<div id="zoom">招聘海报<img src="/cmsres/poster.png"></div>')
                context.route('**/*',regional_route);batches=[]
                source=next(dict(s) for s in SOURCES if s['id']=='tianjin-public');source['url']='https://fixture.test/sydwgkzp/'
                collect_source(fixture,source,lambda:True,lambda rows:batches.extend(rows),lambda text:None,{})
                assert batches[-1]['title']=='公开招聘公告'
                assert batches[-1]['detail_kind']=='poster'
                assert batches[-1]['attachments'][0]['url']=='https://fixture.test/cmsres/poster.png'
                context.close()
                browser.close()
            print(json.dumps({'status':'passed','checks':['independent settings/data','sectors','unknown dates','details','attachments','note drafts','favorites','regex','source persistence','mobile overflow','console']}))
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__=='__main__':main()
