import unittest
from unittest.mock import MagicMock

from src.adapters import collect, REGISTRY, RateLimited
from src.catalog import SOURCES


class AdapterTests(unittest.TestCase):
    def test_unknown_adapter_fails_without_using_another_website(self):
        page=MagicMock()
        with self.assertRaisesRegex(ValueError,'未注册'):
            collect(page,{'id':'unknown','adapter':'unknown'},[],lambda:True)
        page.goto.assert_not_called()
        self.assertTrue(all(s['adapter'] in REGISTRY for s in SOURCES if s['adapter']))
        with self.assertRaisesRegex(ValueError,'所属公司'):
            collect(page,{'id':'new-company','adapter':'feishu'},[],lambda:True)
        page.goto.assert_not_called()

    def test_tencent_pages_details_and_stable_identity(self):
        page=MagicMock();events=[]
        def request(url,params,timeout):
            response=MagicMock(status=200,ok=True)
            if url.endswith('/Query'):
                identity=str(params['pageIndex'])
                data={'Count':21,'Posts':[{'PostId':identity,'RecruitPostName':'逆向工程师','LocationName':'深圳','Responsibility':'客户端二进制分析','BGName':'IEG'}]}
            else:
                data={'PostId':params['postId'],'Responsibility':'客户端分析','Requirement':'熟悉 Frida'}
            response.json.return_value={'Code':200,'Data':data}
            return response
        page.request.get.side_effect=request
        source=next(s for s in SOURCES if s['id']=='tencent')
        jobs=collect(page,source,['腾讯'],lambda:True,keywords=['逆向'],on_batch=lambda rows,phase:events.append((phase,list(rows))))
        self.assertEqual([j['external_id'] for j in jobs],['1','2'])
        self.assertTrue(all(j['company']=='腾讯' and j['description_kind']=='full' for j in jobs))
        self.assertIn('Frida',jobs[0]['description'])
        self.assertEqual([phase for phase,_ in events],['listing','listing','listing_complete','detail','detail'])
        page.request.get.reset_mock()
        resumed=collect(page,source,['腾讯'],lambda:True,keywords=['逆向'],resume={'listing_complete':True,'jobs':jobs,'completed_details':['1','2']})
        self.assertEqual(resumed,jobs)
        page.request.get.assert_not_called()

    def test_tencent_valid_empty_and_rate_limit_are_distinct(self):
        source=next(s for s in SOURCES if s['id']=='tencent')
        page=MagicMock()
        page.request.get.return_value=MagicMock(status=200,ok=True)
        page.request.get.return_value.json.return_value={'Code':200,'Data':{'Count':0,'Posts':[]}}
        self.assertEqual(collect(page,source,['腾讯'],lambda:True),[])
        page.request.get.return_value=MagicMock(status=429)
        with self.assertRaises(RateLimited):collect(page,source,['腾讯'],lambda:True)

    def test_didi_full_list_keeps_only_job_fields_and_resumes(self):
        page=MagicMock()
        page.request.get.return_value=MagicMock(status=200,ok=True)
        page.request.get.return_value.json.return_value={'meta':{'code':0},'data':{'total':1,'items':[{'jdId':123,'jobName':'安全工程师','workArea':'北京市','deptName':'安全中心','jobDuty':'<p>客户端分析</p>','jobQualification':'熟悉 Frida','recruiterName':'not-a-job-field'}]}}
        source=next(s for s in SOURCES if s['id']=='didi')
        jobs=collect(page,source,['滴滴'],lambda:True)
        self.assertEqual(jobs[0]['url'],'https://talent.didiglobal.com/social/p/123')
        self.assertEqual(jobs[0]['description_kind'],'full')
        self.assertIn('Frida',jobs[0]['description'])
        self.assertNotIn('recruiterName',jobs[0])
        page.request.get.reset_mock()
        self.assertEqual(collect(page,source,['滴滴'],lambda:True,resume={'listing_complete':True,'jobs':jobs}),jobs)
        page.request.get.assert_not_called()


if __name__=='__main__':unittest.main()
