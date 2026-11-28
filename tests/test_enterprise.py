import json
import unittest
from unittest.mock import MagicMock, patch

from src.adapters import collect, RateLimited
from src.catalog import SOURCES


class EnterpriseTests(unittest.TestCase):
    def test_public_providers_normalize_full_jobs_and_resume(self):
        samples={
            'alibaba':{'success':True,'content':{'totalCount':1,'datas':[{'id':123,'name':'逆向工程师','workLocations':['杭州'],'description':'客户端分析','requirement':'熟悉 Frida'}]}},
            'aidc':{'success':True,'content':{'totalCount':1,'datas':[{'id':123,'name':'逆向工程师','workLocations':['杭州'],'description':'客户端分析','requirement':'熟悉 Frida'}]}},
            'meituan':{'status':1,'data':{'page':{'totalCount':1},'list':[{'jobUnionId':123,'name':'逆向工程师','cityList':[{'name':'北京'}],'jobDuty':'客户端分析','jobRequirement':'熟悉 Frida'}]}},
            'netease':{'code':200,'data':{'total':1,'list':[{'id':123,'name':'逆向工程师','workPlaceNameList':['杭州'],'description':'客户端分析','requirement':'熟悉 Frida'}]}},
            'jd':[{'requirementId':123,'reqName':'','positionNameOpen':'逆向工程师','positionName':'内部职位名称','workCity':'北京','workContent':'客户端分析','qualification':'熟悉 Frida'}],
        }
        for identity,payload in samples.items():
            with self.subTest(source=identity):
                source=next(s for s in SOURCES if s['id']==identity)
                page=MagicMock();response=MagicMock(status=200,ok=True)
                response.json.return_value=payload;page.request.post.return_value=response
                pending=page.expect_request.return_value.__enter__.return_value
                root=source['url'].split('/off-campus/')[0]
                pending.value.url=root+'/position/search?_csrf=fixture'
                pending.value.post_data=json.dumps({'channel':'fixture-channel','language':'zh'})
                events=[]
                with patch('src.adapters.enterprise.navigate'):
                    jobs=collect(page,source,[source['company']],lambda:True,keywords=['逆向'],on_batch=lambda rows,phase:events.append(phase))
                self.assertEqual(len(jobs),1)
                self.assertEqual(jobs[0]['company'],source['company'])
                self.assertEqual(jobs[0]['description_kind'],'full')
                self.assertEqual(jobs[0]['title'],'逆向工程师')
                self.assertIn('Frida',jobs[0]['description'])
                self.assertEqual(events,['listing','listing_complete'])
                self.assertNotIn('_csrf',jobs[0]['url'])
                if identity=='aidc':self.assertIn('/zh/off-campus/',jobs[0]['url'])
                page.request.post.reset_mock()
                self.assertEqual(collect(page,source,[source['company']],lambda:True,resume={'listing_complete':True,'jobs':jobs}),jobs)
                page.request.post.assert_not_called()

    def test_schema_changes_and_rate_limits_do_not_become_empty_success(self):
        source=next(s for s in SOURCES if s['id']=='netease');page=MagicMock()
        page.request.post.return_value=MagicMock(status=200,ok=True)
        page.request.post.return_value.json.return_value={'code':200,'data':{'total':'0','list':[]}}
        with self.assertRaises(RuntimeError):collect(page,source,['网易'],lambda:True)
        page.request.post.return_value=MagicMock(status=429)
        with self.assertRaises(RateLimited):collect(page,source,['网易'],lambda:True)


if __name__=='__main__':unittest.main()
