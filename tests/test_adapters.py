import unittest
from unittest.mock import MagicMock

from src.adapters import collect, REGISTRY, RateLimited
from src.catalog import SOURCES


class AdapterTests(unittest.TestCase):
    def test_new_company_sources_are_automatic_and_individually_optional(self):
        from src.domain import automatic_sources, COMPANY_ALIASES
        expected={'momenta','momenta-campus','papergames','papergames-campus'}
        self.assertEqual(set(automatic_sources(['Momenta','叠纸游戏'])),expected)
        self.assertEqual(set(automatic_sources(['Momenta'],disabled=['momenta-campus'])),{'momenta'})
        self.assertEqual(COMPANY_ALIASES['papergames'],'叠纸游戏')

    def test_sunborn_shiyue_mobvoi_sources_keep_separate_portals(self):
        from src.domain import automatic_sources, COMPANY_ALIASES
        self.assertEqual(set(automatic_sources(['散爆网络','诗悦网络','出门问问'])),
                         {'sunborn','sunborn-campus','shiyue','shiyue-campus','mobvoi'})
        self.assertEqual(automatic_sources(['散爆网络'],disabled=['sunborn']),['sunborn-campus'])
        self.assertEqual([COMPANY_ALIASES[n] for n in ['sunborn','shiyue','mobvoi']],['散爆网络','诗悦网络','出门问问'])

    def test_xiaomi_type_paging_and_full_job_links(self):
        page=MagicMock();requests=[]
        def get(url,params,timeout):
            requests.append(params)
            row={'jobPostId':'post-'+str(params['pageNum']),'title':'汽车工程师','cityZhNames':['北京'],'type':3,'description':'职责','requirement':'在校大学生','url':'https://xiaomi.jobs.f.mioffice.cn/index/position/123/detail'}
            response=MagicMock(status=200,ok=True);response.json.return_value={'code':0,'data':{'list':[row],'total':21}};return response
        page.request.get.side_effect=get
        source=next(s for s in SOURCES if s['id']=='xiaomi-intern')
        jobs=collect(page,source,['小米'],lambda:True)
        self.assertEqual([r['pageNum'] for r in requests],[1,2])
        self.assertTrue(all(j['recruitment_type']=='intern' and j['description_kind']=='full' for j in jobs))
        self.assertEqual(requests[0]['type'],3)

    def test_xiaohongshu_autumn_project_and_valid_empty(self):
        page=MagicMock();response=MagicMock(status=200,ok=True)
        response.json.return_value={'statusCode':200,'data':{'list':[{'positionId':1,'positionName':'2027校招工程师','duty':'职责','qualification':'本科','workplace':'上海'}],'total':1}}
        page.request.post.return_value=response
        source=next(s for s in SOURCES if s['id']=='xiaohongshu-campus-2027')
        job=collect(page,source,['小红书'],lambda:True)[0]
        self.assertEqual(job['recruitment_label'],'2027秋季校园招聘')
        self.assertEqual(page.request.post.call_args.kwargs['data']['jobProjects'],['campus_autumn_27'])
        response.json.return_value={'statusCode':200,'data':{'list':[],'total':0}}
        self.assertEqual(collect(page,source,['小红书'],lambda:True),[])
        response.json.return_value={'statusCode':200,'data':{}}
        with self.assertRaises(RuntimeError):collect(page,source,['小红书'],lambda:True)
    def test_unknown_adapter_fails_without_using_another_website(self):
        page=MagicMock()
        with self.assertRaisesRegex(ValueError,'未注册'):
            collect(page,{'id':'unknown','adapter':'unknown'},[],lambda:True)
        page.goto.assert_not_called()
        self.assertTrue(all(s['adapter'] in REGISTRY or s.get('transport')=='boss-cli' for s in SOURCES if s['adapter']))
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
