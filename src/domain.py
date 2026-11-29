"""Canonical geography and evidence-based organization membership."""
import re

from .catalog import COMPANIES, SOURCES

COMPANY_ALIASES = {'bytedance':'字节跳动','深度求索':'DeepSeek','moonshot ai':'月之暗面','moonshot':'月之暗面','zhipu ai':'智谱AI'}
COMPANY_ALIASES.update({name.casefold():name for name in COMPANIES})
COMPANY_ALIASES.update({'tencent':'腾讯','stepfun':'阶跃星辰','modelbest':'面壁智能','baichuan':'百川智能','kimi':'月之暗面','01ai':'零一万物'})
COMPANY_ALIASES.update({'alibaba':'阿里巴巴','aliyun':'阿里云','taotian':'淘天集团','qwen':'阿里通义实验室','meituan':'美团','jd':'京东','netease':'网易','kuaishou':'快手','baidu':'百度'})
COMPANY_ALIASES.update({'xiaomi':'小米','xiaohongshu':'小红书','rednote':'小红书'})
COMPANY_ALIASES.update({'mihoyo':'米哈游','ctrip':'携程','trip.com':'携程','sensetime':'商汤科技'})
COMPANY_ALIASES['papergames']='叠纸游戏'
COMPANY_ALIASES.update({'sunborn':'散爆网络','shiyue':'诗悦网络','mobvoi':'出门问问'})
COMPANY_ALIASES.update({'lenovo':'联想','google':'谷歌','nvidia':'英伟达'})
COMPANY_ALIASES.update({'apple':'苹果','huawei':'华为','hp':'惠普','marvell':'迈威尔'})
SOURCE_ALIASES = {name.casefold():s['id'] for s in SOURCES for name in [s['id'],s['name'],s['name'].replace(' ','')]}
SOURCE_ALIASES['字节官网']='bytedance'
BUSINESS_UNITS = {
    '华为云':('华为',r'华为云|云计算BU|Huawei\s*Cloud'),
    '华为智能汽车解决方案':('华为',r'智能汽车解决方案|智能驾驶解决方案|智能座舱|Huawei\s*Automotive'),
    '小米汽车':('小米',r'小米汽车|汽车部|整车|智能驾驶|自动驾驶|智能座舱'),
    '字节Seed':('字节跳动',r'\bSeed\b|字节\s*Seed|豆包大模型团队'),
    '抖音电商':('字节跳动',r'抖音电商'),
    '火山引擎':('字节跳动',r'火山引擎|火山方舟'),
    '腾讯混元':('腾讯',r'混元|Hunyuan'),
    '腾讯云':('腾讯',r'腾讯云|Tencent\s*Cloud'),
    '腾讯游戏':('腾讯',r'\bIEG\b|腾讯游戏|游戏研发|游戏运营'),
    '腾讯金融科技':('腾讯',r'微信支付|理财通|腾讯金融科技|金融科技'),
    '微博':('新浪',r'微博|Weibo'),
    '网易游戏':('网易',r'网易游戏|雷火|互娱|游戏研发|游戏运营|游戏测试'),
    '网易有道':('网易',r'有道|Youdao'),
    '可灵AI':('快手',r'可灵|\bKling\b'),
    '快手电商':('快手',r'快手电商|电商业务|电商平台'),
    '京东科技':('京东',r'京东科技|京东云'),
    '阿里云':('阿里巴巴',r'阿里云|Aliyun'),
    '淘天集团':('阿里巴巴',r'淘天|淘宝|天猫'),
    '阿里国际数字商业':('阿里巴巴',r'阿里国际|速卖通|Lazada|AliExpress|\bAIDC\b'),
    '阿里通义实验室':('阿里巴巴',r'通义|\bQwen\b'),
}


def company_memberships(job):
    company=COMPANY_ALIASES.get(str(job.get('company','')).strip().casefold(),job.get('company',''))
    result={company}
    text='\n'.join(str(job.get(k,'')) for k in ['title','department','description'])
    for unit,(parent,pattern) in BUSINESS_UNITS.items():
        if company==unit:
            result.add(parent)
        elif company==parent and re.search(pattern,text,re.I):
            result.add(unit)
    return result


def company_matches(job, selected):
    return bool(company_memberships(job)&set(selected))


def source_company_scope(source, selected):
    """Source indexing uses parent companies; business filters need textual evidence."""
    names=set(selected)
    if source.get('company') not in BUSINESS_UNITS:
        names.update(BUSINESS_UNITS[n][0] for n in selected if n in BUSINESS_UNITS)
    names.update(unit for unit,(parent,_) in BUSINESS_UNITS.items() if parent in selected)
    return sorted(names & set(source['companies'])) if source['companies'] else sorted(names)


def automatic_sources(companies,disabled=(),platforms=()):
    return [s['id'] for s in SOURCES if s['adapter'] and s['id'] not in disabled and source_company_scope(s,companies)
            and (bool(s['companies']) or s['id'] in platforms)]


def normalize_city(value):
    value=value.strip().casefold()
    aliases={'beijing':'北京','shanghai':'上海','shenzhen':'深圳','guangzhou':'广州','hangzhou':'杭州','chengdu':'成都','remote':'远程','线上':'远程'}
    value=aliases.get(value,value)
    return re.sub(r'(特别行政区|自治州|地区|市)$','',value)


def city_matches(location, query):
    cities=[normalize_city(c) for c in re.split(r'[,，、;；\s]+',query) if c.strip()]
    location=location.casefold()
    return not cities or any(city in location for city in cities)
