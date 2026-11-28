import tempfile
import unittest
from src.recruitment import classify
from src.storage import Store
from src.search_config import normalize_filters


class RecruitmentTests(unittest.TestCase):
    def test_project_metadata_distinguishes_internships_and_returning_autumn(self):
        row=classify({'source':'momenta-campus','title':'2027届算法工程师','recruitment_label':'北京 日常实习生'})
        self.assertEqual(row['type'],'intern')
        self.assertEqual(row['type_origin'],'field')
        self.assertEqual(row['season'],'unspecified')
        row=classify({'source':'papergames-campus','title':'技术美术','recruitment_label':'上海 校招 正式 2027校园招聘（秋季返场）'})
        self.assertEqual(row['type'],'campus');self.assertEqual(row['season'],'autumn')
        self.assertEqual(row['season_origin'],'field')
        self.assertEqual(classify({'title':'秋季场景美术师'})['season'],'unspecified')
        row=classify({'source':'shiyue-campus','title':'开发实习生-2027届','recruitment_label':'全职'})
        self.assertEqual(row['type'],'intern');self.assertEqual(row['evidence'],'开发实习生-2027届')
        row=classify({'source':'shiyue-campus','title':'2027届工程师','recruitment_label':'全职'})
        self.assertEqual(row['type'],'campus');self.assertEqual(row['evidence'],'2027届工程师')

    def test_type_and_season_have_separate_evidence(self):
        job=classify({'title':'2027届算法工程师'})
        self.assertEqual(job['type'],'campus');self.assertEqual(job['season'],'unspecified')
        job=classify({'title':'秋季校园招聘-研发工程师'})
        self.assertEqual(job['type'],'campus');self.assertEqual(job['season'],'autumn')
        job=classify({'title':'日常实习-算法','source':'agibot'})
        self.assertEqual(job['type'],'intern');self.assertEqual(job['season'],'unspecified')
        job=classify({'title':'开发工程师','description':'带教实习生，参与秋招面试','first_seen':'2026-09-01'})
        self.assertEqual(job['type'],'unspecified');self.assertEqual(job['season'],'unspecified')

    def test_field_source_and_unknown_codes(self):
        self.assertEqual(classify({'title':'研发','source':'agibot'})['type'],'campus')
        self.assertEqual(classify({'title':'研发','recruitment_type':'campus','recruitment_label':'2027秋季校园招聘'})['season'],'autumn')
        self.assertEqual(classify({'title':'研发','recruitment_type':'42'})['type'],'unspecified')

    def test_storage_filters_and_listing_updates_preserve_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            store=Store(directory)
            base={'company':'DeepSeek','title':'工程师','url':'https://example.test/1','external_id':'1','recruitment_type':'campus','recruitment_label':'2027秋季校园招聘'}
            store.ingest('deepseek',[base])
            store.ingest('deepseek',[{k:v for k,v in base.items() if not k.startswith('recruitment_')}])
            filters=normalize_filters({'companies':['DeepSeek'],'sources':['deepseek'],'recruitment_type':'campus','recruitment_season':'autumn'})
            rows=store.jobs(filters);self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['recruitment']['season_origin'],'field')
            self.assertEqual(store.jobs({**filters,'recruitment_type':'intern'}),[])
            self.assertEqual(store.coverage({**filters,'recruitment_type':'intern'})['scope_count'],1)
            for value in [[],42,'summer']:
                with self.assertRaises(ValueError):normalize_filters({'recruitment_season':value})
