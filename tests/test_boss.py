import copy
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch, AsyncMock

from boss_cli.auth import Credential
from boss_cli.exceptions import SessionExpiredError, RateLimitError
from src.boss import cookie_values, native_filters
from src.catalog import DEFAULTS, SOURCES
from src.storage import Store
from src.tasks import Tasks
from src.adapters import AuthRequired, RateLimited, CollectionStopped


class BossTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(self.temp.name)
        self.tasks=Tasks(self.store)
        self.boss=self.tasks.boss
        self.source=next(s for s in SOURCES if s['id']=='boss')
        self.config={**copy.deepcopy(DEFAULTS),'companies':['腾讯'],'sources':['boss'],
                     'query':'逆向','collection_keywords':['逆向'],'city':'深圳','education':'bachelor','auto_refresh':False}
        self.tasks.sessions.save('boss',{'cookies':{'wt2':'fixture-session'}})
        self.sdk=MagicMock()
        self.sdk.credential=Credential({'wt2':'rotated-fixture'})
        self.sdk.search_jobs.return_value={'jobList':[self.row()]}

    def tearDown(self):
        self.tasks.stop.set()
        self.tasks.active.clear()
        self.temp.cleanup()

    def row(self,**fields):
        return {'encryptJobId':'fixture-id','jobName':'逆向工程师','brandName':'腾讯','cityName':'深圳',
                'jobDegree':'本科','jobExperience':'3-5年','salaryDesc':'20-30K','skills':['IDA','Frida'],**fields}

    def client(self):
        return patch('boss_cli.client.BossClient',return_value=MagicMock(__enter__=MagicMock(return_value=self.sdk)))

    def test_native_filters_and_cache_keys_preserve_semantics(self):
        self.assertEqual(native_filters(self.config),{'city':'101280600','degree':'203'})
        self.assertEqual(native_filters({**self.config,'city':'广东省','include_unspecified':True}),{'city':'100010000'})
        self.assertEqual(native_filters({**self.config,'city':'深圳、杭州'})['city'],'100010000')
        key=self.tasks.searches.scope(self.source,['腾讯'],'逆向',self.config)
        self.assertNotEqual(key,self.tasks.searches.scope(self.source,['腾讯'],'逆向',{**self.config,'city':'杭州'}))
        self.assertNotEqual(key,self.tasks.searches.scope(self.source,['腾讯'],'逆向',{**self.config,'education':'master'}))
        self.assertEqual(key,self.tasks.searches.scope(self.source,['腾讯'],'逆向',{**self.config,'sort':'recent'}))

    def test_search_normalizes_results_without_browser_or_account_actions(self):
        self.sdk.search_jobs.return_value={'jobList':[self.row(),self.row(encryptJobId='other',brandName='其他公司')]}
        with self.client() as factory,patch('src.tasks.browser_launch') as browser:
            rows=self.boss.collect(self.config,lambda:True)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['external_id'],'fixture-id')
        self.assertEqual(rows[0]['company'],'腾讯')
        self.assertEqual(rows[0]['url'],'https://www.zhipin.com/job_detail/fixture-id.html')
        self.sdk.search_jobs.assert_called_once_with('腾讯 逆向',page=1,page_size=20,city='101280600',degree='203')
        self.assertEqual([call[0] for call in self.sdk.method_calls],['search_jobs'])
        self.assertEqual(factory.call_args.kwargs['max_retries'],1)
        browser.assert_not_called()
        self.assertEqual(cookie_values(self.tasks.sessions.load('boss')),{'wt2':'rotated-fixture'})

    def test_sdk_errors_map_to_product_states_without_exposing_credentials(self):
        for error,expected in [(SessionExpiredError(),AuthRequired),(RateLimitError(),RateLimited)]:
            self.sdk.search_jobs.side_effect=error
            with self.client(),self.assertRaises(expected) as raised:self.boss.collect(self.config,lambda:True)
            self.assertNotIn('fixture-session',str(raised.exception))

    def test_health_reads_only_without_browser_or_credential_write(self):
        self.store.save_settings(self.config)
        before=(self.store.job_revision(),self.tasks.sessions.path('boss').read_bytes())
        with self.client(),patch('src.tasks.browser_launch') as browser:
            result=self.tasks.health.probe(self.source,{})
        self.assertEqual(result[0],'healthy')
        browser.assert_not_called()
        self.assertEqual(before,(self.store.job_revision(),self.tasks.sessions.path('boss').read_bytes()))

    def test_import_verifies_before_encrypting_and_preserves_old_state_on_failure(self):
        path=Path(self.temp.name)/'upstream.json'
        path.write_text(json.dumps({'cookies':{'wt2':'import-fixture'}}))
        before=self.tasks.sessions.path('boss').read_bytes()
        with patch('boss_cli.auth.CREDENTIAL_FILE',path),patch.object(self.boss,'verify',side_effect=AuthRequired('expired')):
            with self.assertRaises(AuthRequired):self.boss.login(lambda:True,True)
        self.assertEqual(before,self.tasks.sessions.path('boss').read_bytes())
        with patch('boss_cli.auth.CREDENTIAL_FILE',path),patch.object(self.boss,'verify'):
            self.boss.login(lambda:True,True)
        self.assertEqual(cookie_values(self.tasks.sessions.load('boss')),{'wt2':'import-fixture'})
        self.assertNotIn(b'import-fixture',self.tasks.sessions.path('boss').read_bytes())

    def test_qr_uses_upstream_helpers_without_global_credential_files(self):
        self.tasks.active['boss']={'login':True,'cancel':threading.Event()}
        image=MagicMock(content=b'\x89PNG\r\n\x1a\nfixture')
        http=MagicMock()
        http.get=AsyncMock(return_value=image)
        async_context=MagicMock(__aenter__=AsyncMock(return_value=http),__aexit__=AsyncMock(return_value=None))
        with patch('httpx.AsyncClient',return_value=async_context), \
             patch('boss_cli.auth._get_qr_session',AsyncMock(return_value={'qrId':'fixture-qr'})), \
             patch('boss_cli.auth._wait_for_scan',AsyncMock(return_value=True)), \
             patch('boss_cli.auth._wait_for_confirm',AsyncMock(return_value=True)), \
             patch('boss_cli.auth._dispatch_login',AsyncMock(return_value=Credential({'wt2':'new-fixture','__zp_stoken__':'fixture-token'}))), \
             patch('boss_cli.auth.save_credential') as save_global,patch.object(self.boss,'verify'):
            self.boss.login(lambda:True)
        save_global.assert_not_called()
        self.assertEqual(self.boss.login_status()['qr_image'],'')
        self.assertEqual(self.boss.login_status()['phase'],'verifying')
        self.assertEqual(cookie_values(self.tasks.sessions.load('boss')),{'wt2':'new-fixture','__zp_stoken__':'fixture-token'})

    def test_cancel_prevents_network_and_login_save(self):
        with self.client(),self.assertRaises(CollectionStopped):self.boss.collect(self.config,lambda:False)
        self.sdk.search_jobs.assert_not_called()

    def test_dispatch_missing_stoken_completes_web_session(self):
        import asyncio
        import httpx
        http=MagicMock(cookies=httpx.Cookies({'wt2':'fixture','zp_at':'fixture','wbg':'fixture'}))
        completed=Credential({**dict(http.cookies),'__zp_stoken__':'fixture-token'})
        with patch('boss_cli.auth._dispatch_login',AsyncMock(side_effect=RuntimeError('缺少关键 Cookie: __zp_stoken__'))), \
             patch.object(self.boss,'complete_web_session',AsyncMock(return_value=completed)) as hydrate:
            result=asyncio.run(self.boss.dispatch_login(http,'fixture-qr',lambda:True))
        self.assertIs(result,completed)
        hydrate.assert_awaited_once()

    def test_dispatch_does_not_swallow_unrelated_errors(self):
        import asyncio
        with patch('boss_cli.auth._dispatch_login',AsyncMock(side_effect=RuntimeError('dispatcher unavailable'))):
            with self.assertRaisesRegex(RuntimeError,'dispatcher unavailable'):
                asyncio.run(self.boss.dispatch_login(MagicMock(),'fixture',lambda:True))

    def test_web_session_collects_script_cookie_and_closes_browser(self):
        import asyncio
        self.tasks.active['boss']={'login':True,'cancel':threading.Event()}
        page=MagicMock(goto=AsyncMock(return_value=MagicMock(status=200)),url='https://www.zhipin.com/web/geek/jobs')
        context=MagicMock(add_cookies=AsyncMock(),new_page=AsyncMock(return_value=page),
                          cookies=AsyncMock(return_value=[{'name':'wt2','value':'fixture'},{'name':'__zp_stoken__','value':'script-token'}]))
        browser=MagicMock(new_context=AsyncMock(return_value=context),close=AsyncMock())
        p=MagicMock()
        p.chromium.launch=AsyncMock(return_value=browser)
        manager=MagicMock(__aenter__=AsyncMock(return_value=p),__aexit__=AsyncMock(return_value=None))
        with patch('playwright.async_api.async_playwright',return_value=manager):
            result=asyncio.run(self.boss.complete_web_session(Credential({'wt2':'fixture'}),lambda:True))
        self.assertEqual(result.cookies['__zp_stoken__'],'script-token')
        browser.close.assert_awaited_once()

    def test_failed_session_completion_does_not_save_credentials(self):
        with patch.object(self.boss,'qr_login',AsyncMock(side_effect=AuthRequired('网页会话未补全'))):
            with self.assertRaises(AuthRequired):self.boss.login(lambda:True)
        self.assertEqual(cookie_values(self.tasks.sessions.load('boss')),{'wt2':'fixture-session'})

    def test_debug_response_does_not_log_secrets(self):
        import asyncio
        import httpx
        response=httpx.Response(200,json={'code':0,'message':'secret-message','qrId':'secret-qr'},
                                headers={'set-cookie':'wt2=secret-cookie; Path=/'},
                                request=httpx.Request('GET','https://www.zhipin.com/test?token=secret-query#secret-fragment'))
        asyncio.run(self.boss.debug_response(response))
        content=(self.store.directory/'logs'/'boss-login-debug.log').read_text(encoding='utf-8')
        self.assertIn('wt2',content)
        self.assertIn('http_response',content)
        self.assertNotIn('secret-',content)

    def test_worker_and_native_cache_use_cli_transport(self):
        with self.client(),patch('src.tasks.browser_launch') as browser:
            result=self.tasks.searches.submit(self.config)
            self.assertEqual(len(result['queued']),1)
            deadline=time.monotonic()+5
            while self.tasks.active and time.monotonic()<deadline:time.sleep(.01)
            self.assertFalse(self.tasks.active)
            browser.assert_not_called()
        self.assertEqual(len(self.store.jobs(self.config)),1)
        self.assertEqual(self.tasks.searches.submit(self.config)['cached'],['boss'])


if __name__=='__main__':unittest.main()
