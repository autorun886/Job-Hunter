"""Company taxonomy is independent of recruitment source adapters."""

GROUPS = [
    ("人工智能", "DeepSeek|月之暗面|智谱AI|MiniMax|百川智能|阶跃星辰|零一万物|科大讯飞|商汤科技|旷视科技|第四范式|面壁智能|昆仑万维|出门问问|生数科技|可灵AI|阿里通义实验室|腾讯混元|百度文心|字节Seed"),
    ("综合互联网", "字节跳动|腾讯|阿里巴巴|百度|美团|京东|网易|新浪|搜狐|快手|拼多多|携程|滴滴|小米|360"),
    ("电商与本地生活", "淘天集团|阿里国际数字商业|拼多多|京东|得物|唯品会|叮咚买菜|盒马|美团|饿了么|小红书|快手电商|抖音电商|途虎养车|转转"),
    ("游戏", "腾讯游戏|网易游戏|米哈游|莉莉丝游戏|鹰角网络|完美世界|三七互娱|叠纸游戏|库洛游戏|诗悦网络|巨人网络|西山居|散爆网络|灵犀互娱|游族网络|恺英网络"),
    ("内容社区与媒体", "字节跳动|快手|小红书|哔哩哔哩|微博|知乎|虎牙|斗鱼|爱奇艺|优酷|芒果超媒|腾讯音乐|喜马拉雅|荔枝"),
    ("金融科技", "蚂蚁集团|京东科技|腾讯金融科技|度小满|陆金所|东方财富|同花顺|富途|老虎证券|随行付|连连数字|拉卡拉"),
    ("云计算与企业软件", "阿里云|腾讯云|百度智能云|华为云|火山引擎|金山云|天翼云|移动云|UCloud|金蝶|用友网络|明源云|泛微网络|北森|奇安信|安恒信息|深信服|启明星辰|绿盟科技|亚信科技"),
    ("手机与智能硬件", "华为|荣耀|小米|OPPO|vivo|联想|苹果|惠普|中兴通讯|传音控股|大疆创新|安克创新|绿联科技|韶音|科大讯飞|海康威视|大华股份|立讯精密|歌尔股份|京东方"),
    ("汽车与机器人", "华为智能汽车解决方案|比亚迪|理想汽车|蔚来汽车|小鹏汽车|小米汽车|零跑汽车|极氪|吉利汽车|长城汽车|上汽集团|宁德时代|地平线机器人|Momenta|文远知行|小马智行|速腾聚创|优必选|宇树科技|智元机器人|云深处科技|傅利叶智能"),
    ("教育招聘与生活服务", "猿辅导|作业帮|好未来|网易有道|掌门教育|BOSS直聘|猎聘|58同城|贝壳找房|链家|安居客|货拉拉|满帮集团|哈啰|曹操出行|同程旅行|去哪儿|途家"),
    ("国际公司（中国区）", "联想|谷歌|英伟达|苹果|惠普|迈威尔"),
]
COMPANIES = sorted({c for _, names in GROUPS for c in names.split("|")})
SOURCES = [
    {"id": "deepseek", "name": "DeepSeek 官网", "url": "https://talent.deepseek.com/", "companies": ["DeepSeek"], "adapter": "deepseek", "login": False},
    {"id": "bytedance", "name": "字节跳动官网", "url": "https://jobs.bytedance.com/experienced/position", "companies": ["字节跳动", "字节Seed", "抖音电商", "火山引擎"], "adapter": "bytedance", "login": False},
    {"id": "minimax", "name": "MiniMax 官网", "url": "https://vrfi1sk8a0.jobs.feishu.cn/index/", "companies": ["MiniMax"], "company": "MiniMax", "adapter": "feishu", "login": False},
    {"id": "baichuan", "name": "百川智能官网", "url": "https://cq6qe6bvfr6.jobs.feishu.cn/baichuanzhaopin", "companies": ["百川智能"], "company": "百川智能", "adapter": "feishu", "login": False},
    {"id": "modelbest", "name": "面壁智能官网", "url": "https://modelbest.jobs.feishu.cn/career/position/list", "companies": ["面壁智能"], "company": "面壁智能", "adapter": "feishu", "login": False},
    {"id": "01ai", "name": "零一万物官网", "url": "https://01ai.jobs.feishu.cn/index/position/list", "companies": ["零一万物"], "company": "零一万物", "adapter": "feishu", "login": False},
    {"id": "shengshu", "name": "生数科技官网", "url": "https://shengshu.jobs.feishu.cn/index/position/list", "companies": ["生数科技"], "company": "生数科技", "adapter": "feishu", "login": False},
    {"id": "li", "name": "理想汽车官网", "url": "https://li.jobs.feishu.cn/index", "companies": ["理想汽车"], "company": "理想汽车", "adapter": "feishu", "login": False},
    {"id": "lilith", "name": "莉莉丝游戏官网", "url": "https://lilithgames.jobs.feishu.cn/career", "companies": ["莉莉丝游戏"], "company": "莉莉丝游戏", "adapter": "feishu", "login": False},
    {"id": "moonshot", "name": "月之暗面官网", "url": "https://app.mokahr.com/apply/moonshot/148506#/jobs", "companies": ["月之暗面"], "company": "月之暗面", "adapter": "moka", "login": False},
    {"id": "zhipu", "name": "智谱AI官网", "url": "https://app.mokahr.com/social-recruitment/zphz/148983?locale=zh-CN#/jobs", "companies": ["智谱AI"], "company": "智谱AI", "adapter": "moka", "login": False},
    {"id": "stepfun", "name": "阶跃星辰官网", "url": "https://app.mokahr.com/apply/step/94904#/jobs", "companies": ["阶跃星辰"], "company": "阶跃星辰", "adapter": "moka", "login": False},
    {"id": "tencent", "name": "腾讯官网", "url": "https://careers.tencent.com/search.html", "companies": ["腾讯", "腾讯游戏", "腾讯云", "腾讯混元", "腾讯金融科技"], "company": "腾讯", "adapter": "tencent", "login": False},
    {"id": "sina", "name": "新浪集团官网", "url": "https://app.mokahr.com/social-recruitment/sina/43535#/jobs", "companies": ["新浪", "微博"], "company": "新浪", "adapter": "moka", "login": False},
    {"id": "kuro", "name": "库洛游戏官网", "url": "https://kurogame.jobs.feishu.cn/index/position/list", "companies": ["库洛游戏"], "company": "库洛游戏", "adapter": "feishu", "login": False},
    {"id": "anker", "name": "安克创新官网", "url": "https://anker-in.jobs.feishu.cn/index", "companies": ["安克创新"], "company": "安克创新", "adapter": "feishu", "login": False},
    {"id": "ponyai", "name": "小马智行官网", "url": "https://ponyai.jobs.feishu.cn/ponyai", "companies": ["小马智行"], "company": "小马智行", "adapter": "feishu", "login": False},
    {"id": "agibot", "name": "智元机器人校招官网", "url": "https://agirobot.jobs.feishu.cn/campusrecruitment", "companies": ["智元机器人"], "company": "智元机器人", "adapter": "feishu", "login": False},
    {"id": "hypergryph", "name": "鹰角网络官网", "url": "https://jobs.hypergryph.com/apply/hypergryph/26325/#/jobs", "companies": ["鹰角网络"], "company": "鹰角网络", "adapter": "moka", "login": False},
    {"id": "didi", "name": "滴滴官网", "url": "https://talent.didiglobal.com/social/", "companies": ["滴滴"], "company": "滴滴", "adapter": "didi", "login": False},
    {"id": "alibaba", "name": "阿里控股集团官网", "url": "https://talent-holding.alibaba.com/off-campus/position-list", "companies": ["阿里巴巴"], "company": "阿里巴巴", "adapter": "alibaba", "login": False},
    {"id": "meituan", "name": "美团官网", "url": "https://zhaopin.meituan.com/web/social", "companies": ["美团"], "company": "美团", "adapter": "meituan", "login": False},
    {"id": "netease", "name": "网易官网", "url": "https://hr.163.com/job-list.html", "companies": ["网易", "网易游戏", "网易有道"], "company": "网易", "adapter": "netease", "login": False},
    {"id": "kuaishou", "name": "快手官网", "url": "https://zhaopin.kuaishou.cn/recruit/e/#/official/social/?workLocationCode=domestic", "companies": ["快手", "可灵AI", "快手电商"], "company": "快手", "adapter": "kuaishou", "login": False},
    {"id": "jd", "name": "京东官网", "url": "https://zhaopin.jd.com/web/job/job_info_list/3", "companies": ["京东", "京东科技"], "company": "京东", "adapter": "jd", "login": False},
    {"id": "aliyun", "name": "阿里云官网", "url": "https://careers.aliyun.com/off-campus/position-list", "companies": ["阿里巴巴", "阿里云"], "company": "阿里云", "adapter": "alibaba", "login": False},
    {"id": "taotian", "name": "淘天集团官网", "url": "https://talent.taotian.com/off-campus/position-list", "companies": ["阿里巴巴", "淘天集团"], "company": "淘天集团", "adapter": "alibaba", "login": False},
    {"id": "tongyi", "name": "阿里通义官网", "url": "https://careers-tongyi.alibaba.com/off-campus/position-list", "companies": ["阿里巴巴", "阿里通义实验室"], "company": "阿里通义实验室", "adapter": "alibaba", "login": False},
    {"id": "aidc", "name": "阿里国际官网", "url": "https://aidc-jobs.alibaba.com/zh/off-campus/position-list", "companies": ["阿里巴巴", "阿里国际数字商业"], "company": "阿里国际数字商业", "adapter": "alibaba", "login": False},
    {"id": "baidu", "name": "百度官网（入口待确认）", "url": "https://talent.baidu.com/jobs/social", "companies": ["百度", "百度智能云", "百度文心"], "company": "百度", "adapter": None, "login": False},
    {"id": "boss", "name": "BOSS直聘", "url": "https://www.zhipin.com/", "companies": [], "adapter": "boss", "login": True, "transport":"boss-cli"},
    {"id": "liepin", "name": "猎聘", "url": "https://www.liepin.com/", "companies": [], "adapter": None, "login": True},
]

DEFAULTS = {"companies": ["DeepSeek", "字节跳动"], "sources": ["deepseek", "bytedance"], "query": "", "city": "", "rules": [], "mode": "all", "interval_minutes": 360, "auto_refresh": True, "collection_keywords": [],'preset':'','match_categories':[],'exclude_ignored':True,'only_new':False,'since':'','workflow_status':'','query_mode':'smart','sort':'relevance'}
SOURCES.extend([
    {'id':'apple','name':'苹果 Apple 中国内地官网','url':'https://jobs.apple.com/zh-cn/search?location=china-CHNC','companies':['苹果'],'company':'苹果','adapter':'apple','login':False,'region':'China'},
    {'id':'hp','name':'惠普 HP 中国区官网','url':'https://hp.wd5.myworkdayjobs.com/ExternalCareerSite','api_root':'https://hp.wd5.myworkdayjobs.com/wday/cxs/hp/ExternalCareerSite','companies':['惠普'],'company':'惠普','adapter':'workday','login':False,'region':'China'},
    {'id':'marvell','name':'迈威尔 Marvell 中国区官网','url':'https://marvell.wd1.myworkdayjobs.com/MarvellCareers','api_root':'https://marvell.wd1.myworkdayjobs.com/wday/cxs/marvell/MarvellCareers','companies':['迈威尔'],'company':'迈威尔','adapter':'workday','login':False,'region':'China'},
    {'id':'huawei','name':'华为中国区社招官网','url':'https://career.huawei.com/cn/social-recruitment-job-list','companies':['华为','华为云','华为智能汽车解决方案'],'company':'华为','adapter':'huawei','login':False,'region':'China','recruitment_type':'social','huawei_job_type':'SR'},
    {'id':'huawei-campus','name':'华为中国区应届生官网','url':'https://career.huawei.com/cn/campus-recruitment-job-list?recruitmentType=FRESH_GRADUATE','companies':['华为','华为云','华为智能汽车解决方案'],'company':'华为','adapter':'huawei','login':False,'region':'China','recruitment_type':'campus','huawei_job_type':'CR','huawei_recruitment_type':'FRESH_GRADUATE'},
    {'id':'huawei-intern','name':'华为中国区实习官网','url':'https://career.huawei.com/cn/campus-recruitment-job-list?recruitmentType=INTERN','companies':['华为','华为云','华为智能汽车解决方案'],'company':'华为','adapter':'huawei','login':False,'region':'China','recruitment_type':'intern','huawei_job_type':'CR','huawei_recruitment_type':'INTERN'},
    {'id':'lenovo','name':'联想 Lenovo 中国区官网','url':'https://jobs.lenovo.com/en_US/careers/SearchJobs/China','companies':['联想'],'company':'联想','adapter':'lenovo','login':False,'region':'China'},
    {'id':'google','name':'谷歌 Google 中国区官网','url':'https://www.google.com/about/careers/applications/jobs/results/?location=China','companies':['谷歌'],'company':'谷歌','adapter':'google','login':False,'region':'China'},
    {'id':'nvidia','name':'英伟达 NVIDIA 中国区官网','url':'https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite','api_root':'https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite','companies':['英伟达'],'company':'英伟达','adapter':'workday','login':False,'region':'China'},
    {'id':'sunborn','name':'散爆网络社招官网','url':'https://jobs.sunborngame.com/social-recruitment/micateam/142158/#/jobs','companies':['散爆网络'],'company':'散爆网络','adapter':'moka','login':False,'recruitment_type':'social'},
    {'id':'sunborn-campus','name':'散爆网络校招与实习官网','url':'https://jobs.sunborngame.com/campus-recruitment/micateam/146166#/jobs','companies':['散爆网络'],'company':'散爆网络','adapter':'moka','login':False,'recruitment_type':'campus'},
    {'id':'shiyue','name':'诗悦网络社招官网','url':'https://app.mokahr.com/social-recruitment/shiyuehr/72054#/jobs','companies':['诗悦网络'],'company':'诗悦网络','adapter':'moka','login':False,'recruitment_type':'social'},
    {'id':'shiyue-campus','name':'诗悦网络校招官网','url':'https://campus.shiyue.com/campus-recruitment/shiyuehr/72055#/jobs','companies':['诗悦网络'],'company':'诗悦网络','adapter':'moka','login':False,'recruitment_type':'campus'},
    {'id':'mobvoi','name':'出门问问招聘官网','url':'https://mobvoi.jobs.feishu.cn/index/','companies':['出门问问'],'company':'出门问问','adapter':'feishu','login':False},
    {'id':'momenta','name':'Momenta社招官网','url':'https://momenta.jobs.feishu.cn/talent','companies':['Momenta'],'company':'Momenta','adapter':'feishu','login':False,'recruitment_type':'social'},
    {'id':'momenta-campus','name':'Momenta校招与实习官网','url':'https://momenta.jobs.feishu.cn/campus','companies':['Momenta'],'company':'Momenta','adapter':'feishu','login':False,'recruitment_type':'campus'},
    {'id':'papergames','name':'叠纸游戏社招官网','url':'https://career.papegames.com/social/position/list','companies':['叠纸游戏'],'company':'叠纸游戏','adapter':'feishu','login':False,'recruitment_type':'social'},
    {'id':'papergames-campus','name':'叠纸游戏校招官网','url':'https://career.papegames.com/campus/position/list','companies':['叠纸游戏'],'company':'叠纸游戏','adapter':'feishu','login':False,'recruitment_type':'campus'},
    {'id':'mihoyo','name':'米哈游社招官网','url':'https://jobs.mihoyo.com/#/position','companies':['米哈游'],'company':'米哈游','adapter':'mihoyo','login':False,'recruitment_type':'social'},
    {'id':'ctrip','name':'携程社招官网','url':'https://job.ctrip.com/#/experienced/jobList','companies':['携程'],'company':'携程','adapter':'ctrip','login':False,'recruitment_type':'social','recruitment_category':1},
    {'id':'ctrip-campus','name':'携程校招官网','url':'https://job.ctrip.com/#/campus/jobList?kind=1','companies':['携程'],'company':'携程','adapter':'ctrip','login':False,'recruitment_type':'campus','recruitment_category':2},
    {'id':'sensetime','name':'商汤社招官网','url':'https://hr-jobs.sensetime.com/exp/','companies':['商汤科技'],'company':'商汤科技','adapter':'feishu','login':False,'recruitment_type':'social'},
    {'id':'xiaomi','name':'小米社招官网','url':'https://hr.xiaomi.com/website/opportunities.html','companies':['小米','小米汽车'],'company':'小米','adapter':'xiaomi','login':False,'recruitment_code':1,'recruitment_type':'social'},
    {'id':'xiaomi-campus','name':'小米校招官网','url':'https://hr.xiaomi.com/website/opportunities.html','companies':['小米','小米汽车'],'company':'小米','adapter':'xiaomi','login':False,'recruitment_code':2,'recruitment_type':'campus'},
    {'id':'xiaomi-intern','name':'小米实习官网','url':'https://hr.xiaomi.com/website/opportunities.html','companies':['小米','小米汽车'],'company':'小米','adapter':'xiaomi','login':False,'recruitment_code':3,'recruitment_type':'intern'},
    {'id':'xiaohongshu','name':'小红书社招官网','url':'https://job.xiaohongshu.com/social/position','companies':['小红书'],'company':'小红书','adapter':'xiaohongshu','login':False,'recruitment_type':'social'},
    {'id':'xiaohongshu-campus-2027','name':'小红书2027秋招官网','url':'https://job.xiaohongshu.com/campus/position','companies':['小红书'],'company':'小红书','adapter':'xiaohongshu','login':False,'recruitment_type':'campus','recruitment_label':'2027秋季校园招聘','job_projects':['campus_autumn_27']},
])
DEFAULTS['active_plan_id']=0
DEFAULTS.update(source_mode='manual',disabled_sources=[],platform_sources=[],source_ui_version=0,education='',experience='',include_unspecified=False)
DEFAULTS.update(recruitment_type='',recruitment_season='')
for source in SOURCES:
    from .source_capabilities import native_search_supported
    source['native_search']=native_search_supported(source)
    if source['id']=='agibot':source['recruitment_type']='campus'
    elif source['id']=='bytedance':source['recruitment_type']='social'

REVERSE_RULES = [
    {"field": "all", "kind": "include", "pattern": r"逆向|反汇编|二进制|Frida|Xposed|Ghidra|\bIDA\b|\bJEB\b|脱壳|客户端安全|移动安全|端安全|反作弊|reverse\s+engineer", "ignore_case": True},
    {"field": "title", "kind": "exclude", "pattern": "物流|供应链|履约|售后|退货|仓储", "ignore_case": True},
]
