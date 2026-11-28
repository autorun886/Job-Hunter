import unittest
from unittest.mock import MagicMock
from src.adapters import collect, CollectionStopped, RateLimited
from src.catalog import SOURCES


class MiHoYoTests(unittest.TestCase):
    def setUp(self):
        self.source=next(s for s in SOURCES if s['id']=='mihoyo')

    def test_keyword_description_hits_details_dedup_and_resume(self):
        page=MagicMock();events=[]
        def request(url,data,params,timeout):
            row={'id':'123','title':'游戏安全开发','addressDetailList':[{'addressDetail':'上海'}],'competencyType':'技术','projectName':'社会招聘'}
            if url.endswith('/list'):
                self.assertEqual(data['jobName'],'逆向')
                value={'list':[row,row],'total':1}
            else:value={**row,'description':'客户端分析','jobRequire':'熟悉 Frida 及逆向'}
            response=MagicMock(status=200,ok=True);response.json.return_value={'code':0,'success':True,'data':value};return response
        page.request.post.side_effect=request
        jobs=collect(page,self.source,['米哈游'],lambda:True,keywords=['逆向'],on_batch=lambda rows,phase:events.append(phase))
        self.assertEqual(len(jobs),1);self.assertIn('Frida',jobs[0]['description'])
        self.assertEqual(jobs[0]['description_kind'],'full')
        self.assertEqual(jobs[0]['url'],'https://jobs.mihoyo.com/#/position/123')
        self.assertEqual(events,['listing','listing_complete','detail'])
        page.request.post.reset_mock()
        self.assertEqual(collect(page,self.source,['米哈游'],lambda:True,keywords=['逆向'],resume={'listing_complete':True,'jobs':jobs,'completed_details':['123']}),jobs)
        page.request.post.assert_not_called()

    def test_valid_empty_schema_failure_cancel_and_rate_limit(self):
        page=MagicMock();response=MagicMock(status=200,ok=True);page.request.post.return_value=response
        response.json.return_value={'code':0,'success':True,'data':{'list':[],'total':0}}
        self.assertEqual(collect(page,self.source,['米哈游'],lambda:True),[])
        response.json.return_value={'code':0,'success':True,'data':{}}
        with self.assertRaises(RuntimeError):collect(page,self.source,['米哈游'],lambda:True)
        with self.assertRaises(CollectionStopped):collect(page,self.source,['米哈游'],lambda:False)
        response.status=429
        with self.assertRaises(RateLimited):collect(page,self.source,['米哈游'],lambda:True)
