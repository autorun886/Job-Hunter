import unittest

from src.matching import classify_reverse


class ReverseMatchTests(unittest.TestCase):
    def test_distinguishes_role_requirement_bonus_and_related(self):
        cases=[
            ({'title':'业务安全蓝军-逆向工程','description':'Android协议分析'},'direct_title'),
            ({'title':'安全工程师','description':'职位要求\n熟悉Frida与IDA。\n加分项\n开源贡献。'},'technical_description'),
            ({'title':'数据分析师','description':'任职要求\n有风控经验。\n【加分项】\n有客户端逆向经验。'},'bonus_skill'),
            ({'title':'Agent数据策略工程师','description':'具备移动安全或系统安全经验。'},'related_security'),
            ({'title':'AI Agent效果优化工程师','description':'善于逆向工程优秀Agent产品的效果实现机制。'},'contextual_mention'),
            ({'title':'Android研发工程师','description':'职位要求\n精通客户端性能优化、逆向技术者优先。'},'bonus_skill'),
        ]
        for job,expected in cases:
            with self.subTest(category=expected):
                result=classify_reverse(job)
                self.assertEqual(result['match_category'],expected)
                self.assertTrue(result['match_reason'])

