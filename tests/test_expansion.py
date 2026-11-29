import json
import unittest
from unittest.mock import MagicMock, patch

from src.adapters import collect
from src.adapters.apple import hydration, parse as parse_apple
from src.adapters.huawei import parse as parse_huawei
from src.catalog import SOURCES
from src.domain import automatic_sources, company_memberships


class ExpansionTests(unittest.TestCase):
    def source(self,name):return next(s for s in SOURCES if s['id']==name)

    def test_sources_preserve_huawei_units_and_separate_recruitment_types(self):
        self.assertEqual(set(automatic_sources(['苹果','惠普','迈威尔'])),{'apple','hp','marvell'})
        self.assertEqual(set(automatic_sources(['华为云'])),{'huawei','huawei-campus','huawei-intern'})
        self.assertEqual([self.source(s)['recruitment_type'] for s in ['huawei','huawei-campus','huawei-intern']],['social','campus','intern'])
        self.assertIn('华为云',company_memberships({'company':'华为','department':'云计算BU'}))
        self.assertNotIn('华为云',company_memberships({'company':'华为','department':'终端BG'}))

    def test_apple_decodes_json_without_executing_script(self):
        data={'loaderData':{'search':{'searchResults':[],'totalRecords':0}}}
        content='<script>window.__staticRouterHydrationData = JSON.parse('+json.dumps(json.dumps(data))+');</script>'
        self.assertEqual(hydration(content),data['loaderData'])
        with self.assertRaises(RuntimeError):hydration('<script>arbitraryCode()</script>')
        with self.assertRaises(json.JSONDecodeError):hydration('window.__staticRouterHydrationData=JSON.parse("not-json")')

    def test_apple_country_and_detail_cache(self):
        source=self.source('apple')
        row={'id':'123-3715','positionId':'123','postingTitle':'Security Engineer','transformedPostingTitle':'security-engineer',
             'locations':[{'countryID':'iso-country-CHN','name':'上海'},{'countryID':'iso-country-USA','name':'Cupertino'}],
             'team':{'teamName':'Software'},'jobSummary':'summary'}
        job=parse_apple(source,row)
        self.assertEqual(job['location'],'上海');self.assertIn('/details/123/',job['url'])
        page=MagicMock()
        data={'search':{'searchResults':[row],'totalRecords':1}}
        cache={'123-3715':{'description':'full','description_kind':'full','detail_fetched_at':'2026-11-29'}}
        with patch('src.adapters.apple.fetch',return_value=data) as fetch:
            jobs=collect(page,source,['苹果'],lambda:True,keywords=['security'],detail_cache=cache)
        self.assertEqual(len(jobs),1);self.assertEqual(jobs[0]['description_kind'],'full')
        self.assertIn('location=china-CHNC',fetch.call_args.args[1]);self.assertIn('search=security',fetch.call_args.args[1])
        with patch('src.adapters.apple.fetch',side_effect=[data,{'jobDetails':{'jobsData':{'jobNumber':'123','description':'职责','minimumQualifications':'要求'}}}]):
            jobs=collect(page,source,['苹果'],lambda:True)
        self.assertEqual(jobs[0]['description_kind'],'full');self.assertIn('要求',jobs[0]['description'])

    def test_huawei_expands_specific_directions_and_excludes_overseas(self):
        row={'advertisementId':123,'jobId':456,'jobName':'安全工程师','mainBusiness':'请您详见岗位意向中的岗位职责',
             'jobRequire':'请您详见岗位意向中的岗位要求','jobAddress':'China\\Shanghai-Shanghai','workPlace':'上海','scenarioName':'应届生'}
        source=self.source('huawei-campus');base=parse_huawei(source,row)
        self.assertEqual(base['description_kind'],'listing')
        directions=[{'positionIntentionId':1,'positionIntention':'移动端逆向','jobPlace':'China\\Shanghai-Shanghai','jobPlaceName':'上海',
                     'jobResponsibilities':'二进制分析','jobDemand':'熟悉 Frida','deptName':'终端BG'},
                    {'positionIntentionId':2,'positionIntention':'海外业务','jobPlace':'Germany\\Munich','jobPlaceName':'慕尼黑','jobResponsibilities':'中国业务','jobDemand':'软件工程'}]
        page=MagicMock()
        with patch('src.adapters.huawei.navigate'),patch('src.adapters.huawei.request',side_effect=[{'result':[row],'pageVO':{'totalRows':1}},directions]) as request:
            jobs=collect(page,source,['华为'],lambda:True,keywords=['安全'])
        self.assertEqual(len(jobs),1);self.assertEqual(jobs[0]['external_id'],'123:1')
        self.assertEqual(jobs[0]['title'],'安全工程师 · 移动端逆向')
        self.assertEqual(jobs[0]['description_kind'],'full');self.assertEqual(jobs[0]['recruitment_type'],'campus')
        self.assertEqual(request.call_args_list[0].args[2]['recruitmentType'],['FRESH_GRADUATE'])
        self.assertEqual(request.call_args_list[0].args[2]['keyWord'],'安全')

    def test_huawei_workplace_uses_country_fields_and_preserves_city_alignment(self):
        row={'advertisementId':123,'jobName':'工程师','mainBusiness':'职责','jobRequire':'要求','jobAddress':'Germany\\Munich,China\\Shanghai-Shanghai','workPlace':'慕尼黑/上海'}
        job=parse_huawei(self.source('huawei'),row)
        self.assertEqual(job['location'],'上海');self.assertEqual(job['recruitment_type'],'social')

    def test_workday_country_facet_names_and_country_only_location_evidence(self):
        page=MagicMock()
        initial={'facets':[{'facetParameter':'Country','values':[{'descriptor':'China','id':'cn'}]}]}
        listing={'jobPostings':[{'externalPath':'/job/Beijing/Engineer_2605027'}],'total':1}
        info={'jobPostingInfo':{'jobReqId':'2605027','title':'Engineer','location':'Beijing Shi','country':{'descriptor':'China'},'jobDescription':'<p>full</p>'}}
        with patch('src.adapters.international.request_json',side_effect=[initial,listing,info]) as request:
            jobs=collect(page,self.source('marvell'),['迈威尔'],lambda:True)
        self.assertEqual(request.call_args_list[1].kwargs['body']['appliedFacets'],{'Country':['cn']})
        self.assertEqual(len(jobs),1);self.assertIn('北京',jobs[0]['location'])


if __name__=='__main__':unittest.main()
