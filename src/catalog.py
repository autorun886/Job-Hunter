"""Company taxonomy is independent of recruitment source adapters."""

GROUPS = [
    ("人工智能", "DeepSeek|月之暗面|智谱AI|MiniMax|百川智能|阶跃星辰|零一万物|科大讯飞|商汤科技|旷视科技|第四范式|面壁智能|昆仑万维|出门问问|生数科技|可灵AI|阿里通义实验室|腾讯混元|百度文心|字节Seed"),
    ("综合互联网", "字节跳动|腾讯|阿里巴巴|百度|美团|京东|网易|新浪|搜狐|快手|拼多多|携程|滴滴|小米|360"),
    ("电商与本地生活", "淘天集团|阿里国际数字商业|拼多多|京东|得物|唯品会|叮咚买菜|盒马|美团|饿了么|小红书|快手电商|抖音电商|途虎养车|转转"),
    ("游戏", "腾讯游戏|网易游戏|米哈游|莉莉丝游戏|鹰角网络|完美世界|三七互娱|叠纸游戏|库洛游戏|诗悦网络|巨人网络|西山居|散爆网络|灵犀互娱|游族网络|恺英网络"),
    ("内容社区与媒体", "字节跳动|快手|小红书|哔哩哔哩|微博|知乎|虎牙|斗鱼|爱奇艺|优酷|芒果超媒|腾讯音乐|喜马拉雅|荔枝"),
    ("金融科技", "蚂蚁集团|京东科技|腾讯金融科技|度小满|陆金所|东方财富|同花顺|富途|老虎证券|随行付|连连数字|拉卡拉"),
    ("云计算与企业软件", "阿里云|腾讯云|百度智能云|华为云|火山引擎|金山云|天翼云|移动云|UCloud|金蝶|用友网络|明源云|泛微网络|北森|奇安信|安恒信息|深信服|启明星辰|绿盟科技|亚信科技"),
    ("手机与智能硬件", "华为|荣耀|小米|OPPO|vivo|联想|中兴通讯|传音控股|大疆创新|安克创新|绿联科技|韶音|科大讯飞|海康威视|大华股份|立讯精密|歌尔股份|京东方"),
    ("汽车与机器人", "华为智能汽车解决方案|比亚迪|理想汽车|蔚来汽车|小鹏汽车|小米汽车|零跑汽车|极氪|吉利汽车|长城汽车|上汽集团|宁德时代|地平线机器人|Momenta|文远知行|小马智行|速腾聚创|优必选|宇树科技|智元机器人|云深处科技|傅利叶智能"),
    ("教育招聘与生活服务", "猿辅导|作业帮|好未来|网易有道|掌门教育|BOSS直聘|猎聘|58同城|贝壳找房|链家|安居客|货拉拉|满帮集团|哈啰|曹操出行|同程旅行|去哪儿|途家"),
]
COMPANIES = sorted({c for _, names in GROUPS for c in names.split("|")})
SOURCES = [
    {"id": "deepseek", "name": "DeepSeek 官网", "url": "https://talent.deepseek.com/", "companies": ["DeepSeek"], "adapter": "deepseek", "login": False},
    {"id": "bytedance", "name": "字节跳动官网", "url": "https://jobs.bytedance.com/experienced/position", "companies": ["字节跳动", "字节Seed", "抖音电商", "火山引擎"], "adapter": "bytedance", "login": False},
    {"id": "boss", "name": "BOSS直聘", "url": "https://www.zhipin.com/", "companies": [], "adapter": "boss", "login": True},
    {"id": "liepin", "name": "猎聘", "url": "https://www.liepin.com/", "companies": [], "adapter": None, "login": True},
]

DEFAULTS = {"companies": ["DeepSeek", "字节跳动"], "sources": ["deepseek", "bytedance"], "query": "", "city": "", "rules": [], "mode": "all", "interval_minutes": 360, "auto_refresh": True, "collection_keywords": [],'preset':'','match_categories':[],'exclude_ignored':True,'only_new':False,'since':'','workflow_status':'','query_mode':'smart','sort':'relevance'}
DEFAULTS['active_plan_id']=0

REVERSE_RULES = [
    {"field": "all", "kind": "include", "pattern": r"逆向|反汇编|二进制|Frida|Xposed|Ghidra|\bIDA\b|\bJEB\b|脱壳|客户端安全|移动安全|端安全|反作弊|reverse\s+engineer", "ignore_case": True},
    {"field": "title", "kind": "exclude", "pattern": "物流|供应链|履约|售后|退货|仓储", "ignore_case": True},
]
