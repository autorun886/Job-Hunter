import tempfile
import unittest
import hashlib
from unittest.mock import MagicMock, patch
from datetime import datetime
from src.public_sector import PublicSector, TZ, extract_deadline, guopin_record, registration, notice_kind, collect_source, stamp, beijing_record, clean_notice_title
from src.storage import Store
from src.catalog import DEFAULTS


class PublicSectorTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.public=PublicSector(self.directory.name)

    def row(self,**changes):
        return {'external_id':'one','title':'软件工程师','unit':'示例国企','sector':'state_owned','kind':'job','url':'https://example.test/job/1',
                'location':'北京','description':'计算机本科，Python安全开发','detail_kind':'full','education':'本科','recruitment_label':'校园招聘',
                'deadline':'2027-01-20 17:00:00','registration_start':'2026-11-01 09:00:00','attachments':[],**changes}

    def test_dates_require_registration_evidence_and_keep_unknown(self):
        self.assertEqual(extract_deadline('考试时间：2027年1月4日。报名资格：2027年毕业。')[0],'')
        date,evidence=extract_deadline('报名时间：即日起至2026年12月4日。')
        self.assertEqual(date,'2026-12-04T23:59:59+08:00');self.assertIn('报名',evidence)
        self.assertEqual(extract_deadline('报名截止2026年12月4日17:30。')[0],'2026-12-04T17:30:00+08:00')
        self.assertEqual(extract_deadline('报名截至12月4日。')[0],'')
        self.assertEqual(extract_deadline('甲报名至2026年12月4日；乙报名至2026年12月8日')[0],'')
        now=datetime(2026,11,29,tzinfo=TZ)
        self.assertEqual(registration({},now),'unknown')
        self.assertEqual(registration(self.row(deadline='2026-11-30'),now),'closing')
        self.assertEqual(registration(self.row(deadline='2026-11-28'),now),'closed')
        self.assertEqual(registration(self.row(registration_start='2026-12-01'),now),'upcoming')

    def test_explicit_ownership_only_and_no_invented_central_classification(self):
        raw={'job_id':'123','job_name':'算法工程师','company_name':'示例公司','contents':'<p>研发</p>','company_info':{'nature_cn':'民营企业'}}
        self.assertIsNone(guopin_record(raw))
        raw['company_info']['nature_cn']='国企'
        row=guopin_record(raw);self.assertEqual(row['sector'],'state_owned')
        self.assertEqual(row['description'],'研发');self.assertEqual(row['deadline'],'')
        self.assertNotIn('contact_user',row)
        raw['company_info']['nature_cn']='事业单位'
        self.assertEqual(guopin_record(raw)['sector'],'institution')

    def test_data_settings_and_favorites_are_separate_from_enterprise(self):
        enterprise=Store(self.directory.name);enterprise.save_settings({**DEFAULTS,'companies':['DeepSeek'],'auto_refresh':False})
        before=enterprise.settings()
        self.public.ingest('guopin-public',[self.row()])
        row=self.public.search({})['records'][0]
        self.public.update_record(row['id'],{'favorite':True,'note':'准备材料'})
        self.public.save_settings({'sources':['guopin-public']})
        self.assertEqual(enterprise.settings(),before)
        with enterprise.connect() as db:self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],0)
        self.public.ingest('guopin-public',[self.row(description='',detail_kind='missing')])
        row=self.public.search({'favorite':True})['records'][0]
        self.assertEqual(row['description'],'计算机本科，Python安全开发');self.assertEqual(row['note'],'准备材料')
        self.assertEqual(self.public.search({'sources':[]})['total'],0)

    def test_notices_regex_filters_and_paging(self):
        self.public.ingest('guopin-public',[self.row(),self.row(external_id='two',title='财务岗',education='硕士')])
        self.public.ingest('shanghai-public',[self.row(external_id='three',kind='notice',sector='institution',title='拟聘人员公示')])
        self.assertEqual(self.public.search({})['total'],2)
        self.assertEqual(self.public.search({'include_notices':True})['total'],3)
        self.assertEqual(self.public.search({'regex':'软件|Python','exclude_regex':'财务','education':'本科','include_unspecified':False})['total'],1)
        self.assertEqual(self.public.search({'limit':1,'offset':1})['records'][0]['title'],'财务岗')
        self.assertEqual(self.public.search({'recruitment_type':'campus'})['total'],2)
        self.assertEqual(notice_kind('招聘补充公告'),'notice')
        with self.assertRaises(ValueError):self.public.search({'regex':'['})
        with self.assertRaises(ValueError):self.public.search({'sources':['unknown']})
        with self.assertRaises(ValueError):self.public.search({'limit':True})

    def test_disabled_sources_and_bad_record_updates_are_rejected(self):
        self.public.save_settings({'sources':[]})
        with self.assertRaises(ValueError):self.public.submit(['guopin-public'])
        with self.assertRaises(ValueError):self.public.save_settings({'sources':'all'})
        self.public.ingest('guopin-public',[self.row()])
        row=self.public.records()[0]
        with self.assertRaises(ValueError):self.public.update_record(row['id'],{'favorite':'true'})
        with self.assertRaises(ValueError):self.public.update_record(row['id'],{'source':'other'})

    def test_deadline_order_uses_times_instead_of_mixed_string_formats(self):
        self.public.ingest('guopin-public',[
            self.row(external_id='early',deadline='2027-01-20T09:00:00+08:00'),
            self.row(external_id='late',deadline='2027-01-20 17:00:00'),
            self.row(external_id='unknown',deadline=''),
        ])
        self.assertEqual([r['external_id'] for r in self.public.search({'sort':'deadline'})['records']],['early','late','unknown'])

    def test_notice_cache_does_not_consume_new_body_budget(self):
        page=MagicMock();batches=[]
        items=[{'title':f'单位{i}公开招聘公告','url':f'https://example.test/tzpgg_17408/202611/{i}.html','text':'2026-11-29'} for i in range(20)]
        page.locator.return_value.evaluate_all.return_value=items[:4]+items
        cached={hashlib.sha256(r['url'].encode()).hexdigest():{'description':'原文','detail_kind':'full','detail_fetched_at':stamp()} for r in items[:15]}
        detail=page.context.new_page.return_value
        detail.locator.return_value.first.inner_text.return_value='报名时间：即日起至2030年1月2日。'+'招聘职责与资格条件。'*20
        detail.locator.return_value.first.locator.return_value.evaluate_all.return_value=[]
        with patch('src.public_sector.navigate'):
            collect_source(page,{'id':'shanghai-public','adapter':'notice','name':'示例公告','url':'https://example.test/list'},lambda:True,lambda rows:batches.append(rows),lambda text:None,cached)
        self.assertEqual(len(batches[0]),20)
        self.assertEqual(page.context.new_page.call_count,5)
        self.assertEqual(len(batches),6)

    def test_beijing_public_fields_dates_and_attachments(self):
        raw={'termId':'one','title':'卫生系统公开招聘','publishUrl':'/fwcj/zhaopin/zpdw/one.html',
             'contentHtml':'<p>公开招聘资格条件，详见岗位表。</p>'*20+'<a href="https://example.test/table.xlsx">岗位表</a><a href="javascript:alert(1)">无效</a>',
             'termBasicInfo':{'l1':'2026-12-04 00:00:00','l2':'2026-11-30 00:00:00','l7':'社会人员','area':'西城区','websitename':'发布部门','attachments':'https://example.test/table.xlsx','t1':'岗位表'}}
        row=beijing_record(raw)
        self.assertEqual(row['unit'],'');self.assertEqual(row['publisher'],'发布部门')
        self.assertEqual(row['location'],'');self.assertEqual(row['region'],'北京')
        self.assertEqual(row['deadline'],'2026-12-04')
        self.assertEqual(row['registration_start'],'2026-11-30')
        precise=beijing_record({**raw,'termBasicInfo':{**raw['termBasicInfo'],'l1':'2026-12-04 17:30:00'}})
        self.assertEqual(precise['deadline'],'2026-12-04 17:30:00')
        self.assertEqual(len(row['attachments']),1);self.assertNotIn('<p>',row['description'])
        self.assertEqual(registration(row,datetime(2026,12,4,12,tzinfo=TZ)),'closing')
        self.assertEqual(registration(row,datetime(2026,12,5,tzinfo=TZ)),'closed')
        self.public.ingest('beijing-public',[row])
        self.assertEqual(self.public.search({'city':'北京'})['total'],1)
        self.assertEqual(self.public.search({'recruitment_type':'social'})['total'],1)
        self.assertEqual(self.public.search({'sources':['guopin-public']})['total'],0)
        self.assertEqual(clean_notice_title('• 上海国企校园招聘\n2026-11-29'),'上海国企校园招聘')

    def test_regional_source_does_not_imply_company_ownership_or_work_city(self):
        page=MagicMock();batches=[]
        page.locator.return_value.evaluate_all.return_value=[{'title':'• 企业招聘\n2026-11-29','url':'https://example.test/one.html','text':'2026-11-29'}]
        source={'id':'shanghai-sasac-public','adapter':'notice','name':'上海国资委国企招聘','url':'https://example.test/list','list_selector':'a.job','detail_selector':'#body','sector':'state_owned','region':'上海'}
        detail=page.context.new_page.return_value
        detail.locator.return_value.first.inner_text.return_value='公开招聘，条件与岗位表。'*20
        detail.locator.return_value.first.locator.return_value.evaluate_all.return_value=[]
        with patch('src.public_sector.navigate'):
            collect_source(page,source,lambda:True,lambda rows:batches.extend(rows),lambda text:None,{})
        row=batches[-1]
        self.assertEqual(row['sector'],'state_owned');self.assertEqual(row['location'],'')
        self.assertEqual(row['region'],'上海');self.assertEqual(row['title'],'企业招聘')
        detail.locator.assert_called_with('#body')

    def test_mixed_audiences_match_both_without_pretending_one_type(self):
        row=beijing_record({'termId':'mixed','title':'研究院公开招聘','content':'资格条件。'*30,
                            'termBasicInfo':{'l7':'应届毕业生 社会人员 不限'}})
        self.public.ingest('beijing-public',[row])
        for kind in ['social','campus']:
            result=self.public.search({'recruitment_type':kind})
            self.assertEqual(result['total'],1)
            self.assertEqual(result['records'][0]['recruitment']['type'],'multiple')
        self.assertEqual(self.public.search({'recruitment_type':'unspecified'})['total'],0)

    def test_poster_only_notices_preserve_original_image_links_and_cache(self):
        page=MagicMock();batches=[]
        item={'title':'校园招聘启动','url':'https://example.test/poster.html','text':'2026-11-29'}
        page.locator.return_value.evaluate_all.return_value=[item]
        detail=page.context.new_page.return_value
        container=detail.locator.return_value.first
        container.inner_text.return_value='校园招聘启动'
        def locator(selector):
            result=MagicMock()
            result.evaluate_all.return_value=[{'name':'招聘海报','url':'https://example.test/poster.jpg'}] if selector=='img[src]' else []
            return result
        container.locator.side_effect=locator
        source={'id':'shanghai-sasac-public','adapter':'notice','name':'国企招聘','url':'https://example.test/list','list_selector':'a','detail_selector':'#body','sector':'state_owned'}
        with patch('src.public_sector.navigate'):
            collect_source(page,source,lambda:True,lambda rows:batches.extend(rows),lambda text:None,{})
        row=batches[-1]
        self.assertEqual(row['detail_kind'],'poster');self.assertEqual(len(row['attachments']),1)
        self.public.ingest(source['id'],[row])
        self.public.ingest(source['id'],[{**row,'detail_kind':'missing','description':'','attachments':[]}])
        saved=self.public.records()[0]
        self.assertEqual(saved['detail_kind'],'poster');self.assertEqual(len(saved['attachments']),1)

    def test_local_ownership_requires_an_explicit_recruitment_subject(self):
        self.public.ingest('shanghai-sasac-public',[
            self.row(external_id='explicit',description='校园招聘启动。本市地方国有企业提供1250个岗位。'),
            self.row(external_id='service',description='本公司为市属国有企业提供咨询服务。'),
        ])
        rows=self.public.search({'sector':'local'})['records']
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['external_id'],'explicit')
        self.assertIn('本市地方国有企业',rows[0]['sector_evidence'])
