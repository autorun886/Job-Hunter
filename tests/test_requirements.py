import unittest

from src.requirements import enrich, matches
from src.search_config import normalize_filters


class RequirementTests(unittest.TestCase):
    def test_fields_and_unknown(self):
        job=enrich({'education':'本科及以上','experience':'3-5年'})
        self.assertTrue(matches(job,{'education':'bachelor','experience':'mid'}))
        self.assertFalse(matches(job,{'education':'master'}))
        unknown=enrich({'description':'我们的团队有多位博士，成立十年','experience':'5'})
        self.assertFalse(matches(unknown,{'education':'doctor'}))
        self.assertEqual(unknown['experience_requirement']['key'],'unspecified')
        self.assertTrue(matches(unknown,{'education':'doctor','include_unspecified':True}))

    def test_requirements_section(self):
        job=enrich({'description':'团队拥有博士。任职要求：本科以上，3年以上开发经验。'})
        self.assertTrue(matches(job,{'education':'bachelor','experience':'mid'}))
        job=enrich({'education':'Bachelor degree','experience':'5+ years'})
        self.assertTrue(matches(job,{'education':'bachelor','experience':'senior'}))

    def test_automatic_websites_and_platform_opt_in(self):
        config=normalize_filters({'companies':['腾讯'],'source_mode':'auto','sources':['deepseek']})
        self.assertIn('tencent',config['sources'])
        self.assertNotIn('deepseek',config['sources'])
        self.assertNotIn('boss',config['sources'])
        paused=normalize_filters({'companies':['腾讯'],'source_mode':'auto','disabled_sources':['tencent'],'platform_sources':['boss']})
        self.assertNotIn('tencent',paused['sources'])
        self.assertIn('boss',paused['sources'])
        self.assertEqual(normalize_filters({'companies':[],'source_mode':'auto'})['sources'],[])
        manual=normalize_filters({'companies':['腾讯'],'sources':['deepseek']})
        self.assertEqual(manual['sources'],['deepseek'])


if __name__=='__main__':
    unittest.main()
