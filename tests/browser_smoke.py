"""Real-browser checks against an isolated temporary database, never personal data."""
import json
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.adapters import AuthRequired, RateLimited, browser_context_options, browser_launch, check_auth, collect, is_authenticated, navigate
from src.catalog import DEFAULTS
from src.server import make_handler
from src.storage import Store
from src.tasks import Tasks
from playwright.sync_api import sync_playwright


def main():
    artifacts = Path(__file__).resolve().parents[1] / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        store = Store(directory)
        store.save_settings({**DEFAULTS, "auto_refresh": False})
        store.ingest("deepseek", [
            {"external_id": "fixture-1", "company": "DeepSeek", "title": "测试数据 · Python 大模型工程师", "location": "杭州", "education":"本科", "experience":"3-5年", "recruitment_type":"campus", "recruitment_label":"2027秋季校园招聘", "department": "研究平台", "description": "测试数据，不是真实招聘。Python\n大模型训练与平台研发", "url": "https://example.test/job/1"},
            {"external_id": "fixture-2", "company": "DeepSeek", "title": "测试数据 · 产品经理", "recruitment_type":"intern", "location": "北京", "description": "测试数据，不是真实招聘。产品规划", "url": "https://example.test/job/2"},
        ])
        store.ingest('tencent',[{'external_id':'similar-fixture','company':'腾讯','title':'测试数据 · Python 大模型研究员','location':'深圳','education':'本科','description':'测试数据，不是真实招聘。Python 大模型训练与平台研发。任职要求：Python、大模型、算法研究。','url':'https://example.test/similar'}])
        tasks = Tasks(store)
        # Browser fixtures verify UI behavior without accessing real recruitment sites.
        tasks.searches.submit=lambda filters,**kwargs:{'query':filters.get('query',''),'keyword':filters.get('query',''),'queued':[],'reused':[],'cached':[],'cooldown':[],'skipped':[]}
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store, tasks, "test", 0))
        port = server.server_address[1]
        server.RequestHandlerClass = make_handler(store, tasks, "test", port)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        errors = []
        search_requests=[]
        try:
            with sync_playwright() as p:
                browser = browser_launch(p, headless=True)
                page = browser.new_page(viewport={"width": 1440, "height": 1080}, device_scale_factor=1)
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on('request',lambda request: search_requests.append(request.url) if request.url.endswith('/api/search') and request.method=='POST' else None)
                page.goto(f"http://127.0.0.1:{port}/")
                page.wait_for_function("() => document.querySelectorAll('.job-row').length>0 || !document.querySelector('#error').hidden")
                assert page.locator('#error').is_hidden(), page.locator('#error').inner_text()
                page.get_by_role("button", name="测试数据 · Python 大模型工程师", exact=True).wait_for()
                assert page.locator(".job-row").count() == 2
                assert page.locator('#preview-rules').count()==0
                assert page.get_by_role('button',name='搜索职位',exact=True).count()==1
                assert page.locator('#save-options').evaluate('(el)=>!el.closest(".filters-panel")')
                assert page.locator('#city').get_attribute('list') is None
                assert page.locator('#query').get_attribute('autocomplete')=='off'
                assert '例如' not in page.locator('#query').get_attribute('placeholder')
                assert page.locator('#city-options').count()==0
                page.locator('#choose-city').click()
                page.locator('#location-search').fill('浙江')
                page.locator('#location-cities [data-location="杭州"]').click()
                page.locator('#location-cities [data-location="浙江省"]').click()
                assert page.locator('#location-selected [data-location="浙江省"]').count()==1
                assert page.locator('#location-selected [data-location="杭州"]').count()==0
                assert page.locator('#location-cities [data-location="杭州"]').is_disabled()
                page.screenshot(path=str(artifacts/'province-desktop.png'))
                page.locator('#apply-locations').click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===1 && !document.querySelector('#search-submit').disabled")
                assert page.locator('#city').input_value()=='浙江省'
                page.locator('#reset-filters').click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===2 && !document.querySelector('#search-submit').disabled")
                page.locator('#choose-city').click()
                page.locator('#location-search').fill('广东')
                assert page.locator('#location-cities [data-location="深圳"]').count()==1
                page.locator('#location-search').fill('杭州')
                page.locator('#location-cities [data-location="杭州"]').click()
                page.locator('#location-search').fill('北京')
                page.locator('#location-cities [data-location="北京"]').click()
                assert page.locator('#location-count').inner_text()=='已选 2 个地点'
                page.screenshot(path=str(artifacts/'location-desktop.png'))
                page.set_viewport_size({'width':390,'height':844})
                assert page.locator('#location-dialog').evaluate('(el)=>el.scrollWidth<=el.clientWidth+1')
                page.screenshot(path=str(artifacts/'location-mobile.png'))
                page.set_viewport_size({'width':1440,'height':1080})
                page.locator('#apply-locations').click()
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                assert page.locator('#city').input_value()=='杭州、北京'
                assert page.locator('.job-row').count()==2
                page.locator('#choose-city').click()
                page.locator('#clear-locations').click()
                page.locator('#close-locations').click()
                assert page.locator('#city').input_value()=='杭州、北京'
                page.locator('#choose-city').click()
                page.locator('#clear-locations').click()
                page.locator('#apply-locations').click()
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                assert page.locator('#city').input_value()==''
                page.locator('#city').fill('杭州')
                page.locator('#city').press('Enter')
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===1 && !document.querySelector('#search-submit').disabled")
                page.locator('#reset-filters').click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===2 && !document.querySelector('#search-submit').disabled")
                assert page.locator('#query').bounding_box()['y'] < 450, page.locator('#query').bounding_box()
                assert page.locator('#rules textarea').count() == 0
                assert store.settings()['source_mode']=='auto'
                assert page.locator('#source-toggles').count()==0
                page.locator('#education').select_option('bachelor')
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===1")
                page.locator('#experience').select_option('mid')
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                assert page.locator('.job-row').count()==1
                page.locator('#include-unspecified').check()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===2")
                page.locator('#reset-filters').click()
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                page.locator('#recruitment-type').select_option('campus')
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===1")
                page.locator('#recruitment-season').select_option('autumn')
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                assert '秋招' in page.locator('#results').inner_text()
                assert page.locator('[data-clear-filter="recruitment_type"]').is_visible()
                page.locator('[data-clear-filter="recruitment_season"]').click()
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                assert page.locator('#recruitment-type').input_value()=='campus'
                assert page.locator('#recruitment-season').input_value()==''
                page.locator('#recruitment-season').select_option('autumn')
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                page.locator('#recruitment-type').select_option('intern')
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===0")
                page.locator('#recruitment-season').select_option('')
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===1")
                assert '产品经理' in page.locator('#results').inner_text()
                page.locator('#reset-filters').click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===2")
                # Immediate sorting must not submit pending manual keyword edits.
                page.locator('#query').fill('不应自动提交的关键词')
                page.locator('#sort').select_option('company')
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                assert page.locator('.job-row').count() == 2
                assert page.locator('#filter-status').is_visible()
                assert store.settings()['query'] == ''
                page.locator('#reset-filters').click()
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                page.locator('#query').fill('产品经理');page.locator('#search-submit').click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===1")
                assert page.locator('#results').inner_text().find('产品经理') >= 0
                page.locator('#reset-filters').click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===2")
                assert page.locator('#scope-options').is_hidden()
                assert page.locator('#scope-summary').is_visible()
                page.reload()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===2")
                assert page.locator('#toggle-scope').get_attribute('aria-expanded') == 'false'
                page.locator('#toggle-scope').click()
                assert page.locator('#scope-options').is_visible()
                assert page.locator('.preset-line').count()==0
                assert page.locator('.nav[data-view="subscriptions"]').count()==0
                assert page.locator('#collect-search').count()==0
                page.route('**/api/refresh',lambda route:route.fulfill(status=200,content_type='application/json',body='{"queued":[]}'))
                page.locator('#query').fill('Python')
                page.locator('#refresh').click()
                page.wait_for_function("() => !document.querySelector('#refresh').disabled")
                assert page.locator('#update-mode').count()==0
                assert store.settings()['collection_keywords']==[]
                page.unroute('**/api/refresh')
                for _ in range(2):
                    page.locator('#query').fill('Python')
                    page.locator('#search-submit').click()
                    page.wait_for_function("() => document.querySelectorAll('.job-row').length===1 && !document.querySelector('#search-submit').disabled")
                page.locator('.advanced-filters').evaluate('(e)=>e.open=true')
                page.locator('#query').fill('')
                page.locator('#add-rule').click()
                page.locator('#rules [data-terms]').fill('Python')
                page.locator('#search-submit').click()
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                page.locator('#rules .rule-remove').click()
                assert page.locator('#filter-status').is_visible()
                page.locator('#search-submit').click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===2")
                assert page.locator('#filter-status').is_hidden()
                page.locator('#city').fill('不存在的城市')
                page.locator('#query').fill('不存在的关键词')
                page.locator('#reset-filters').click()
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                assert page.locator('#city').input_value() == ''
                assert page.locator('#query').input_value() == ''
                assert page.locator('.job-row').count() == 2
                # Industry navigation does not alter company selection or lose focus.
                assert page.locator('#scope-title').inner_text()=='意向公司'
                selected_before=store.settings()['companies']
                page.locator('[data-category="0"]').click()
                assert store.settings()['companies']==selected_before
                company=page.locator('#company-groups [data-company="DeepSeek"]')
                company.click()
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled")
                assert page.locator('[data-category="0"]').get_attribute('aria-pressed')=='true'
                assert company.evaluate('(el)=>el===document.activeElement')
                company.click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===2")
                page.locator('#company-search').fill('腾讯')
                assert page.locator('[data-category="all"]').get_attribute('aria-pressed')=='true'
                assert page.locator('#company-groups [data-company="腾讯"]').count()==1
                for alias,company_name in [('Google','谷歌'),('Lenovo','联想'),('NVIDIA','英伟达')]:
                    page.locator('#company-search').fill(alias)
                    assert page.locator(f'#company-groups [data-company="{company_name}"]').count()==1
                page.locator('#company-search').fill('')
                page.locator('[data-category="selected"]').click()
                assert page.locator('#company-groups [data-company]').count()==2
                page.locator('[data-category="all"]').click()
                assert page.locator('.collection-options').count()==0
                page.get_by_role("button", name="＋ 添加关键词条件", exact=True).click()
                page.get_by_role("textbox", name="条件关键词", exact=True).fill("python")
                assert page.locator('#filter-status').is_visible()
                # Punctuation is literal text, not a user-authored expression.
                page.get_by_role('textbox', name='条件关键词', exact=True).fill('Python.*')
                page.locator('#search-submit').click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===0")
                page.get_by_role('textbox', name='条件关键词', exact=True).fill('python')
                requests_before=len(search_requests)
                page.get_by_role('textbox', name='条件关键词', exact=True).press('Control+Enter')
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===1")
                assert len(search_requests)==requests_before+1
                page.get_by_role("button", name="测试数据 · Python 大模型工程师", exact=True).click()
                page.locator("#job-dialog").wait_for(state='visible')
                page.locator('.detail-matching').evaluate('(el)=>el.open=true')
                assert "Python" in page.locator("#detail-evidence").inner_text()
                page.locator('.similar-job-title').first.wait_for()
                assert 'python' in page.locator('#similar-jobs').inner_text()
                assert page.locator('#job-dialog').bounding_box()['width']>1100
                page.evaluate('''()=>{
                    document.querySelector('#detail-description').textContent+='\\n'+Array(70).fill('岗位职责与任职要求：研发、协作、项目实践与技术成长。').join('\\n');
                    const list=document.querySelector('#similar-jobs'),sample=list.firstElementChild;
                    for(let i=1;i<6;i++)list.append(sample.cloneNode(true));
                }''')
                assert page.locator('html').evaluate('(el)=>getComputedStyle(el).overflowY')=='hidden'
                assert page.locator('#job-dialog').evaluate('(el)=>getComputedStyle(el).overflowY')=='hidden'
                assert page.locator('.similar-panel').evaluate('(el)=>getComputedStyle(el).overflowY')=='visible'
                assert page.locator('.detail-layout').evaluate('(el)=>el.scrollHeight>el.clientHeight')
                background_scroll=page.evaluate('scrollY')
                page.locator('.detail-main').hover();page.mouse.wheel(0,600)
                page.wait_for_function("()=>document.querySelector('.detail-layout').scrollTop>0")
                assert page.evaluate('scrollY')==background_scroll
                page.locator('.detail-layout').evaluate('(el)=>el.scrollTop=0')
                page.screenshot(path=str(artifacts/'detail-desktop.png'))
                page.locator('#detail-note').fill('推荐切换草稿')
                page.locator('.similar-job-title').first.click()
                page.wait_for_function("() => document.querySelector('#detail-title').textContent.includes('研究员')")
                assert page.locator('#detail-back').is_visible()
                page.locator('#detail-back').click()
                page.wait_for_function("() => document.querySelector('#detail-title').textContent.includes('工程师')")
                assert page.locator('#detail-note').input_value()=='推荐切换草稿'
                page.locator('#detail-note').fill('')
                for width in [768,390]:
                    page.set_viewport_size({'width':width,'height':900})
                    assert page.locator('#job-dialog').evaluate('(el)=>el.scrollWidth<=el.clientWidth')
                    assert page.locator('.detail-layout').evaluate('(el)=>el.scrollWidth<=el.clientWidth')
                    page.screenshot(path=str(artifacts/f'detail-{width}.png'))
                page.set_viewport_size({'width':1440,'height':1080})
                page.get_by_role("button", name="关闭职位详情", exact=True).click()
                page.get_by_role("button", name="收藏测试数据 · Python 大模型工程师", exact=True).click()
                page.get_by_role("button", name="取消收藏测试数据 · Python 大模型工程师", exact=True).wait_for()
                page.locator('#query').fill('发现页未提交的关键词')
                page.locator('.nav[data-view="favorites"]').click()
                page.wait_for_function("() => document.querySelector('#results').getAttribute('aria-busy')==='false'")
                page.get_by_role('button', name='测试数据 · Python 大模型工程师', exact=True).wait_for()
                assert page.locator('#favorites-form').is_visible()
                assert page.locator('.scope').is_hidden()
                assert store.settings()['query'] == ''
                page.locator('.nav[data-view="search"]').click()
                page.wait_for_function("() => document.querySelector('#results').getAttribute('aria-busy')==='false'")
                page.get_by_role('button', name='测试数据 · Python 大模型工程师', exact=True).wait_for()
                assert page.locator('#query').input_value() == '发现页未提交的关键词'
                assert page.locator('#filter-status').is_visible()
                page.locator('#query').fill('')
                page.get_by_role('button',name='测试数据 · Python 大模型工程师',exact=True).click()
                page.locator('#job-dialog').wait_for(state='visible')
                page.locator('#detail-workflow').select_option('applied')
                page.locator('#detail-note').fill('测试投递备注')
                page.keyboard.press('Escape')
                page.locator('#job-dialog').wait_for(state='hidden')
                page.get_by_role('button', name='测试数据 · Python 大模型工程师', exact=True).click()
                page.locator('#job-dialog').wait_for(state='visible')
                assert page.locator('#detail-note').input_value() == '测试投递备注'
                assert page.locator('#detail-workflow').input_value() == 'applied'
                assert page.locator('#note-draft-status').is_visible()
                page.get_by_role('button',name='保存记录',exact=True).click()
                page.wait_for_function("() => document.querySelector('#toast').textContent==='处理记录已保存'")
                page.get_by_role('button',name='关闭职位详情',exact=True).click()
                page.locator('#only-new').check()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===0")
                page.locator('#only-new').uncheck()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===1")
                page.get_by_role('button',name='测试数据 · Python 大模型工程师',exact=True).click()
                page.locator('#job-dialog').wait_for(state='visible')
                page.get_by_role('button',name='不感兴趣',exact=True).click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===0")
                page.locator('#show-ignored').check()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===1")
                page.get_by_role('button',name='测试数据 · Python 大模型工程师',exact=True).click()
                page.locator('#job-dialog').wait_for(state='visible')
                assert page.locator('#detail-note').input_value()=='测试投递备注'
                assert page.locator('#detail-workflow').input_value()=='applied'
                page.get_by_role('button',name='恢复显示',exact=True).click()
                page.locator('#show-ignored').uncheck()
                page.wait_for_function("() => !document.querySelector('#search-submit').disabled && document.querySelectorAll('.job-row').length===1")
                page.locator('#save-options').evaluate('(el)=>el.open=true')
                page.locator('#plan-name').fill('测试Python方案')
                before_save_requests=len(search_requests)
                applied_query=page.locator('#query').input_value()
                page.locator('#query').fill('未提交草稿')
                page.locator('#save-plan').click()
                assert not store.plans()
                assert len(search_requests)==before_save_requests
                page.locator('#query').fill(applied_query)
                page.get_by_role('button',name='另存搜索',exact=True).click()
                page.wait_for_function("() => document.querySelector('#saved-plan').value!=='' && !document.querySelector('#save-plan').disabled")
                assert len(search_requests)==before_save_requests
                page.reload()
                page.get_by_role('button',name='测试数据 · Python 大模型工程师',exact=True).wait_for()
                assert page.locator('#saved-plan').input_value()!=''
                page.locator('#save-options').evaluate('(el)=>el.open=true')
                page.get_by_role("button", name="查看被排除职位", exact=True).click()
                page.get_by_role("button", name="测试数据 · 产品经理", exact=True).wait_for()
                page.get_by_role("button", name="返回命中职位", exact=True).click()
                page.evaluate("() => scrollTo(0,0)")
                page.locator('#toggle-scope').click()
                assert page.locator('#scope-options').is_hidden()
                page.locator('#toast').wait_for(state='hidden')
                page.screenshot(path=str(artifacts / "desktop.png"), full_page=True)
                for width in [768, 390]:
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"overflow at {width}"
                    page.screenshot(path=str(artifacts / f"viewport-{width}.png"), full_page=True)
                page.set_viewport_size({"width": 1440, "height": 1080})
                page.locator('#toggle-scope').click()
                store.ingest('deepseek', [dict(external_id=f'large-{i}', company='DeepSeek',title=f'测试数据 · Python {i}',description='测试数据',url=f'https://example.test/{i}') for i in range(120)])
                page.get_by_role('button', name='搜索职位', exact=True).click()
                page.wait_for_function("() => document.querySelectorAll('.job-row').length===50")
                page.locator('#load-more').click()
                assert page.locator('.job-row').count() == 100
                page.locator('#clear-companies').click()
                page.get_by_role("heading",name="先设置意向公司", exact=True).wait_for()
                page.reload()
                page.get_by_role("heading",name="先设置意向公司", exact=True).wait_for()
                assert store.settings()["companies"] == []
                page.locator('.nav[data-view="sources"]').click()
                page.get_by_role("heading",name="网站与账号",exact=True).wait_for()
                assert page.locator('#source-list > .source-group').first.get_attribute('aria-labelledby')=='source-group-login'
                assert page.locator('#source-group-login').bounding_box()['y'] < page.locator('#source-group-official').bounding_box()['y']
                assert page.locator('[aria-labelledby="source-group-login"] [data-id="boss"]').count()>0
                assert page.locator('[data-action="boss-import"]').count()==1
                import base64
                with tasks.lock:
                    tasks.active['boss']={'login':True,'cancel':threading.Event(),'login_phase':'scan',
                        'qr_image':'data:image/jpeg;base64,'+base64.b64encode((Path(__file__).parent/'fixtures'/'boss_login.jpg').read_bytes()).decode()}
                store.set_source('boss','waiting_login','测试扫码流程')
                page.reload()
                page.get_by_role('heading',name='先设置意向公司',exact=True).wait_for()
                page.locator('.nav[data-view="sources"]').click()
                page.locator('.boss-qr').wait_for()
                page.wait_for_function("() => document.querySelector('.boss-qr').naturalWidth>0")
                assert page.locator('.boss-qr').get_attribute('src').startswith('data:image/jpeg;base64,')
                assert page.locator('[data-action="boss-import"]').is_disabled()
                assert page.locator('[data-action="complete"][data-id="boss"]').count()==0
                page.screenshot(path=str(artifacts/'boss-login-desktop.png'),full_page=True)
                with tasks.lock:tasks.active.pop('boss')
                store.set_source('boss','idle','测试扫码结束')
                page.reload()
                page.get_by_role('heading',name='先设置意向公司',exact=True).wait_for()
                page.locator('.nav[data-view="sources"]').click()
                page.locator('[data-action="boss-import"]').wait_for()
                original_probe=tasks.health.probe
                revision_before_health=store.job_revision()
                tasks.health.probe=lambda source,previous:('healthy','LIST_CONTRACT_OK','测试样本已验证',2)
                page.locator('[data-check-source="deepseek"]').click()
                page.locator('.source-row').filter(has=page.locator('[data-check-source="deepseek"]')).get_by_text('列表正常',exact=True).wait_for()
                tasks.health.probe=original_probe
                assert store.job_revision()==revision_before_health
                page.screenshot(path=str(artifacts/'sources-desktop.png'),full_page=True)
                page.locator("#interval").fill("30")
                page.get_by_role("button", name="保存设置", exact=True).click()
                page.wait_for_function("() => document.querySelector('#toast').textContent==='更新设置已保存'")
                assert store.settings()["interval_minutes"] == 30
                # Old direction presets migrate to the single keyword input, including after reload.
                legacy=store.save_plan('旧逆向搜索',{**DEFAULTS,'companies':['DeepSeek'],'sources':['deepseek'],'preset':'reverse'})
                page.reload()
                page.get_by_role('heading',name='先设置意向公司',exact=True).wait_for()
                page.locator('#save-options').evaluate('(el)=>el.open=true')
                page.locator('#saved-plan').select_option(str(legacy['id']))
                page.wait_for_function("() => document.querySelector('#query').value==='逆向岗' && !document.querySelector('#search-submit').disabled")
                assert page.locator('#rules .rule').count()==0
                page.reload()
                page.wait_for_function("() => document.querySelector('#query').value==='逆向岗' && !document.querySelector('#search-submit').disabled")
                assert page.locator('#rules .rule').count()==0
                # Exercise adapter parsing in a real browser with deterministic pages.
                fixture_context = browser.new_context(**browser_context_options())
                fixture_page = fixture_context.new_page()
                observed=fixture_page.evaluate('''() => ({language:navigator.language,timezone:Intl.DateTimeFormat().resolvedOptions().timeZone,viewport:[innerWidth,innerHeight],screen:[screen.width,screen.height],dpr:devicePixelRatio,ua:navigator.userAgent})''')
                assert observed['language']=='zh-CN'
                assert observed['timezone']==browser_context_options()['timezone_id']
                assert observed['viewport']==[1440,900] and observed['screen']==[1920,1080] and observed['dpr']==1
                (artifacts/'browser-environment.json').write_text(json.dumps(observed,ensure_ascii=False,indent=2),encoding='utf-8')
                public={'id':'deepseek','login':False}
                fixture_page.set_content('<p>岗位职责包含安全验证流程设计</p><div id="challenge-form" hidden></div>')
                check_auth(fixture_page,public)
                for html in ['<form id="challenge-form">challenge</form>','<h1>安全验证</h1>']:
                    fixture_page.set_content(html)
                    try:
                        check_auth(fixture_page,public)
                    except AuthRequired:
                        pass
                    else:
                        raise AssertionError('Visible challenge was not paused')
                fixture_context.route('**/*',lambda route:route.fulfill(status=429,body='Too many requests'))
                try:
                    navigate(fixture_page,'https://fixture.test/limited',public)
                except RateLimited:
                    pass
                else:
                    raise AssertionError('HTTP 429 was not stopped')
                fixture_context.unroute('**/*')
                fixture_context.route('**/*', lambda route: route.fulfill(content_type='text/html; charset=utf-8', body='<a href="https://fixture.test/#/job/one"><h2>Python工程师</h2><div>研发</div>北京市 杭州市</a><div>职位描述</div><p>Python模型训练</p>'))
                events=[]
                parsed = collect(fixture_page, {"id":"deepseek","url":"https://fixture.test/","login":False}, ["DeepSeek"], lambda:True,on_batch=lambda rows,phase:events.append((phase,[dict(r) for r in rows])))
                assert parsed[0]['title']=='Python工程师'
                assert parsed[0]['location']=='北京市 杭州市'
                assert 'Python模型训练' in parsed[0]['description']
                assert events[0][0]=='listing_complete' and not events[0][1][0]['description']
                assert events[-1][0]=='detail' and events[-1][1][0]['description_kind']=='full'
                resumed=collect(fixture_page,{'id':'deepseek','url':'https://fixture.test/','login':False},['DeepSeek'],lambda:True,resume={'listing_complete':True,'jobs':parsed,'completed_details':['one']})
                assert resumed[0]['description']==parsed[0]['description']
                fixture_context.unroute('**/*')
                fixture_context.route('**/*', lambda route: route.fulfill(content_type='text/html; charset=utf-8', body='<a href="https://fixture.test/position/one/detail"><div class="positionItem-title-text">算法工程师</div><div class="positionItem-subTitle"><span>上海</span><span class="infoText-category">研发</span></div><div class="positionItem-jobDesc">Python算法研发</div></a>'))
                parsed = collect(fixture_page, {"id":"bytedance","url":"https://fixture.test/","login":False}, ["字节跳动"], lambda:True)
                assert parsed[0]['location']=='上海'
                assert parsed[0]['description']=='Python算法研发'
                fixture_context.unroute('**/*')
                fixture_context.route('**/*', lambda route: route.fulfill(content_type='text/html; charset=utf-8', body='<a href="https://fixture.test/position/intern/detail"><div class="positionItem-title-text">2027届算法工程师</div><div class="positionItem-subTitle"><span>北京</span><span>日常实习生</span></div><div class="positionItem-jobDesc">研发秋季场景识别</div></a>'))
                parsed = collect(fixture_page, {'id':'momenta-campus','adapter':'feishu','company':'Momenta','url':'https://fixture.test/','login':False}, ['Momenta'], lambda:True)
                from src.recruitment import classify
                assert classify(parsed[0])['type']=='intern'
                assert classify(parsed[0])['season']=='unspecified'
                assert '日常实习生' in parsed[0]['recruitment_label']
                assert '场景识别' not in parsed[0]['recruitment_label']
                fixture_context.unroute('**/*')
                pagination_fixture='''<html><meta charset="utf-8"><body>
                <a id="job" href="https://fixture.test/position/one/detail"><div class="positionItem-title-text">第一页工程师</div><div class="positionItem-subTitle"><span>上海</span></div><div class="positionItem-jobDesc">岗位职责</div></a>
                <button class="atsx-pagination-next" onclick="document.querySelector('#job').href='https://fixture.test/position/two/detail';document.querySelector('.positionItem-title-text').textContent='第二页工程师';this.remove()">下一页</button>
                <div id="overlay" style="position:fixed;inset:0;background:white;z-index:10"><button onclick="document.querySelector('#overlay').remove()">稍后再说</button></div>
                </body></html>'''
                fixture_context.route('**/*',lambda route:route.fulfill(content_type='text/html; charset=utf-8',body=pagination_fixture))
                parsed=collect(fixture_page,{'id':'bytedance','url':'https://fixture.test/','login':False},['字节跳动'],lambda:True)
                assert [j['title'] for j in parsed]==['第一页工程师','第二页工程师']
                fixture_context.unroute('**/*')
                moka_fixture='''<html><meta charset="utf-8"><body>
                <aside><a href="#/job/sidebar"><span class="flex1-widget">最新职位推荐</span></a></aside>
                <a id="moka-card" href="#/job/first"><span class="title-fixture">逆向工程师</span><div class="info-fixture">全职 | 技术 | 北京市</div><div class="job-description-fixture">二进制分析</div></a>
                <button id="moka-next" class="sd-Pagination-forward-fixture">下一页</button>
                <script>document.querySelector('#moka-next').onclick=()=>{document.querySelector('#moka-card').remove();setTimeout(()=>{document.querySelector('aside').insertAdjacentHTML('afterend',`<a href="#/job/second"><span class="title-fixture">系统工程师</span><div class="info-fixture">上海市</div><div class="job-description-fixture">基础设施研发</div></a>`);document.querySelector('#moka-next').disabled=true},150)};</script>
                </body></html>'''
                fixture_context.route('**/*',lambda route:route.fulfill(content_type='text/html; charset=utf-8',body=moka_fixture))
                source={'id':'moonshot','adapter':'moka','company':'月之暗面','url':'https://fixture.test/moka','login':False}
                batches=[]
                parsed=collect(fixture_page,source,['月之暗面'],lambda:True,on_batch=lambda rows,phase:batches.append(phase))
                assert [j['external_id'] for j in parsed]==['first','second']
                assert parsed[0]['company']=='月之暗面' and parsed[0]['location']=='北京市'
                assert batches==['listing','listing','listing_complete']
                assert collect(fixture_page,source,['月之暗面'],lambda:True,resume={'listing_complete':True,'jobs':parsed})==parsed
                fixture_context.unroute('**/*')
                kwai_fixture='''<html><meta charset="utf-8"><body><input placeholder="搜索职位"><button class="ant-pagination-next" aria-disabled="false">下一页</button>
                <script>let current=1,term='';async function load(n){const q=new URLSearchParams({pageNum:n,pageSize:1,workLocationCode:'domestic',name:term});await fetch('/recruit/e/api/v1/open/positions/simple?'+q).then(r=>r.json());current=n;document.querySelector('button').setAttribute('aria-disabled',n>=2?'true':'false')}
                document.querySelector('input').onkeydown=e=>{if(e.key==='Enter'){term=e.target.value;load(1)}};document.querySelector('button').onclick=()=>load(current+1);load(1);</script></body></html>'''
                observed_requests=[]
                def kwai_route(route):
                    if '/open/positions/simple' in route.request.url:
                        query=parse_qs(urlsplit(route.request.url).query);number=int(query['pageNum'][0]);observed_requests.append(query)
                        payload={'code':0,'result':{'total':2,'pageNum':number,'pageSize':1,'list':[{'id':number,'name':'逆向工程师','workLocationsCode':['Beijing'],'description':'客户端分析','positionDemand':'熟悉 Frida'}]}}
                        route.fulfill(content_type='application/json',body=json.dumps(payload))
                    else:route.fulfill(content_type='text/html; charset=utf-8',body=kwai_fixture)
                fixture_context.route('**/*',kwai_route)
                source={'id':'kuaishou','adapter':'kuaishou','company':'快手','url':'https://zhaopin.kuaishou.cn/recruit/e/#/official/social/?workLocationCode=domestic','login':False}
                parsed=collect(fixture_page,source,['快手'],lambda:True,keywords=['逆向'])
                assert [j['external_id'] for j in parsed]==['1','2']
                assert all(j['location']=='北京' and j['description_kind']=='full' for j in parsed)
                assert observed_requests[-1]['name']==['逆向'] and observed_requests[-1]['pageNum']==['2']
                fixture_context.unroute('**/*')
                ctrip_requests=[]
                def ctrip_route(route):
                    if route.request.url.endswith('/api/hrrecruit/getJobAd'):
                        body=route.request.post_data_json;ctrip_requests.append(body)
                        number=int(body.get('pager',{}).get('index','1'))
                        data={'retCode':'201','retValue':{'total':21,'recruitJobAdList':[{'fromId':f'MJ{number}','jobTitle':'2027届秋招研发','cityName':'上海','requirements':'<p>职位描述</p><p>研发</p><p>任职资格</p><p>本科 Python</p>'}]}}
                        route.fulfill(content_type='application/json',body=json.dumps(data))
                    else:route.fulfill(content_type='text/html; charset=utf-8',body='<script>fetch("/api/hrrecruit/getJobAd",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({pager:{index:"1"}})})</script>携程招聘')
                fixture_context.route('**/*',ctrip_route)
                source={'id':'ctrip-campus','adapter':'ctrip','company':'携程','url':'https://fixture.test/campus','login':False,'recruitment_type':'campus','recruitment_category':2}
                parsed=collect(fixture_page,source,['携程'],lambda:True)
                assert [j['external_id'] for j in parsed]==['MJ1','MJ2']
                assert all(j['description_kind']=='full' for j in parsed)
                assert ctrip_requests[-1]['condition']['category']==2
                fixture_page.set_content('<div>请登录</div>')
                assert not is_authenticated(fixture_page, {'id':'boss'})
                fixture_page.set_content('<div class="nav-figure"><img src="data:," alt="用户头像"></div>')
                assert is_authenticated(fixture_page, {'id':'boss'})
                fixture_page.close()
                assert not errors, errors
                browser.close()
            print(json.dumps({"status": "passed", "checks": ["search", "regex", "evidence", "favorites", "plans", "unread", "ignore/restore", "notes/status", "stream/resume", "exclusions", "selection persistence", "schedule", "desktop/tablet/mobile overflow", "console"], "artifacts": str(artifacts)}, ensure_ascii=True))
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    main()
