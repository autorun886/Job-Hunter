"""Canonical geography and evidence-based organization membership."""
import re

from .catalog import COMPANIES, SOURCES

COMPANY_ALIASES = {'bytedance':'字节跳动','深度求索':'DeepSeek','moonshot ai':'月之暗面','moonshot':'月之暗面','zhipu ai':'智谱AI'}
COMPANY_ALIASES.update({name.casefold():name for name in COMPANIES})
COMPANY_ALIASES.update({'tencent':'腾讯','stepfun':'阶跃星辰','modelbest':'面壁智能','baichuan':'百川智能','kimi':'月之暗面','01ai':'零一万物'})
SOURCE_ALIASES = {name.casefold():s['id'] for s in SOURCES for name in [s['id'],s['name'],s['name'].replace(' ','')]}
SOURCE_ALIASES['字节官网']='bytedance'
BUSINESS_UNITS = {
    '字节Seed':('字节跳动',r'\bSeed\b|字节\s*Seed|豆包大模型团队'),
    '抖音电商':('字节跳动',r'抖音电商'),
    '火山引擎':('字节跳动',r'火山引擎|火山方舟'),
    '腾讯混元':('腾讯',r'混元|Hunyuan'),
    '腾讯云':('腾讯',r'腾讯云|Tencent\s*Cloud'),
    '腾讯游戏':('腾讯',r'\bIEG\b|腾讯游戏|游戏研发|游戏运营'),
    '腾讯金融科技':('腾讯',r'微信支付|理财通|腾讯金融科技|金融科技'),
    '微博':('新浪',r'微博|Weibo'),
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
    names.update(BUSINESS_UNITS[n][0] for n in selected if n in BUSINESS_UNITS)
    return sorted(names & set(source['companies'])) if source['companies'] else sorted(names)


def normalize_city(value):
    value=value.strip().casefold()
    aliases={'beijing':'北京','shanghai':'上海','shenzhen':'深圳','guangzhou':'广州','hangzhou':'杭州','chengdu':'成都','remote':'远程','线上':'远程'}
    value=aliases.get(value,value)
    return re.sub(r'(特别行政区|自治州|地区|市)$','',value)


def city_matches(location, query):
    cities=[normalize_city(c) for c in re.split(r'[,，、;；\s]+',query) if c.strip()]
    location=location.casefold()
    return not cities or any(city in location for city in cities)
