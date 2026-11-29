import unittest
from unittest.mock import MagicMock, patch

from src.adapters import CollectionStopped, collect
from src.adapters.international import china_location, location_label, make_job, load_lenovo
from src.catalog import SOURCES
from src.domain import automatic_sources, COMPANY_ALIASES


class InternationalTests(unittest.TestCase):
    def source(self,identity):
        return next(s for s in SOURCES if s['id']==identity)

    def test_sources_and_location_fields(self):
        self.assertEqual(set(automatic_sources(['联想','谷歌','英伟达'])),{'lenovo','google','nvidia'})
        self.assertEqual([COMPANY_ALIASES[v] for v in ['lenovo','google','nvidia']],['联想','谷歌','英伟达'])
        for location in ['Shanghai, China','China, Shenzhen','中国上海']:
            self.assertTrue(china_location(location))
        for location in ['US, CA, Santa Clara','Singapore','Chinatown, USA','3 Locations']:
            self.assertFalse(china_location(location))
        self.assertIn('上海',location_label('Shanghai, China'))
        self.assertNotIn('西安',location_label('Xiangyang, China'))

    def test_google_filters_geography_not_title_and_preserves_resume(self):
        page=MagicMock();page.locator.return_value.inner_text.return_value='3 jobs matched'
        rows=[{'title':'Engineer','url':'https://www.google.com/about/careers/applications/jobs/results/123-engineer',
               'location':'Beijing, China / Singapore','department':'Google','description':'Python'},
              {'title':'China sales','url':'https://www.google.com/about/careers/applications/jobs/results/124-sales',
               'location':'Singapore','department':'Google','description':'Work with China customers'}]
        cache={'123':{'description':'full requirements','description_kind':'full','detail_fetched_at':'2026-11-29'}}
        with patch('src.adapters.international.navigate'),patch('src.adapters.international.listing_rows',return_value=rows):
            jobs=collect(page,self.source('google'),['谷歌'],lambda:True,detail_cache=cache)
        self.assertEqual(len(jobs),1)
        self.assertIn('北京',jobs[0]['location']);self.assertNotIn('Singapore',jobs[0]['location'])
        self.assertEqual(jobs[0]['description_kind'],'full')
        page.reset_mock()
        collect(page,self.source('google'),['谷歌'],lambda:True,resume={'listing_complete':True,'jobs':jobs,'completed_details':['123']})
        page.goto.assert_not_called();page.context.new_page.assert_not_called()

    def test_lenovo_official_links_allow_omitted_title_slug(self):
        row={'title':'安全测试专家','url':'https://jobs.lenovo.com/en_US/careers/JobDetail/82826',
             'location':'China, Shanghai','department':'Security','description':''}
        self.assertEqual(make_job(self.source('lenovo'),row)['external_id'],'82826')

    def test_lenovo_reads_server_rendered_jobs_without_external_scripts(self):
        page=MagicMock();response=MagicMock(ok=True,status=200,url='https://jobs.lenovo.com/en_US/careers/SearchJobs/China')
        response.text.return_value='<html><script src="https://slow.example/tracker.js"></script><body><article>中国区岗位</article><img src="https://slow.example/pixel"></body></html>'
        page.request.get.return_value=response
        with patch('src.adapters.international.check_auth'):
            load_lenovo(page,response.url,self.source('lenovo'))
        content=page.set_content.call_args.args[0]
        self.assertIn('中国区岗位',content);self.assertNotIn('<script',content);self.assertNotIn('<img',content)
        page.goto.assert_not_called()

    def test_workday_dynamic_country_facet_and_multi_location_validation(self):
        page=MagicMock();calls=[]
        def post(url,data,params,timeout):
            calls.append(data)
            if not data['appliedFacets']:
                result={'facets':[{'facetParameter':'locationMainGroup','values':[{'facetParameter':'locationHierarchy1','values':[{'descriptor':'China','id':'current-cn-id'}]}]}]}
            else:
                result={'total':2,'jobPostings':[{'externalPath':'/job/US/Engineer_JR1-1'}, {'externalPath':'/job/US/China-Sales_JR2'}]}
            response=MagicMock(ok=True,status=200);response.json.return_value=result;return response
        def get(url,params,timeout):
            identity='JR1' if url.endswith('JR1-1') else 'JR2'
            info={'jobReqId':identity,'title':'China engineer','location':'US, CA, Santa Clara',
                  'additionalLocations':['China, Shenzhen',{'descriptor':'China, Shanghai'}] if identity=='JR1' else [],'jobDescription':'<p>Security requirements</p>'}
            response=MagicMock(ok=True,status=200);response.json.return_value={'jobPostingInfo':info};return response
        page.request.post.side_effect=post;page.request.get.side_effect=get
        jobs=collect(page,self.source('nvidia'),['英伟达'],lambda:True)
        self.assertEqual(calls[1]['appliedFacets'],{'locationHierarchy1':['current-cn-id']})
        self.assertEqual(len(jobs),1);self.assertEqual(jobs[0]['external_id'],'JR1')
        self.assertIn('上海',jobs[0]['location']);self.assertNotIn('US',jobs[0]['location'])
        self.assertIn('深圳',jobs[0]['location'])
        self.assertEqual(jobs[0]['description_kind'],'full')

    def test_workday_missing_china_and_cancellation_stop_without_global_fallback(self):
        page=MagicMock();response=MagicMock(ok=True,status=200);response.json.return_value={'facets':[]}
        page.request.post.return_value=response
        with self.assertRaisesRegex(RuntimeError,'中国区筛选项'):
            collect(page,self.source('nvidia'),['英伟达'],lambda:True)
        self.assertEqual(page.request.post.call_count,1)
        page.reset_mock()
        with self.assertRaises(CollectionStopped):collect(page,self.source('nvidia'),['英伟达'],lambda:False)
        page.request.post.assert_not_called()


if __name__=='__main__':unittest.main()
