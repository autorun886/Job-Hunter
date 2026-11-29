"""Shared city choices and province expansion for web and API location filters."""
import json
import re
from pathlib import Path

LOCATION_GROUPS=json.loads((Path(__file__).parent/'data'/'locations.json').read_text(encoding='utf-8'))
AUTONOMOUS={'内蒙古':'内蒙古自治区','广西':'广西壮族自治区','西藏':'西藏自治区','宁夏':'宁夏回族自治区','新疆':'新疆维吾尔自治区'}
DIRECT={'北京','天津','上海','重庆','香港','澳门'}
PROVINCE_VALUES={name:AUTONOMOUS.get(name,name if name in DIRECT else name+'省') for name in LOCATION_GROUPS if name!='海外与远程'}
PROVINCE_ENGLISH={'河北':'Hebei','山西':'Shanxi','内蒙古':'Inner Mongolia','辽宁':'Liaoning','吉林':'Jilin','黑龙江':'Heilongjiang','江苏':'Jiangsu','浙江':'Zhejiang','安徽':'Anhui','福建':'Fujian','江西':'Jiangxi','山东':'Shandong','河南':'Henan','湖北':'Hubei','湖南':'Hunan','广东':'Guangdong','广西':'Guangxi','海南':'Hainan','四川':'Sichuan','贵州':'Guizhou','云南':'Yunnan','西藏':'Tibet|Xizang','陕西':'Shaanxi','甘肃':'Gansu','青海':'Qinghai','宁夏':'Ningxia','新疆':'Xinjiang'}
CITY_NAMES={
    'Beijing':'北京','Shanghai':'上海','Shenzhen':'深圳','Guangzhou':'广州','Hangzhou':'杭州','Chengdu':'成都',
    'Wuhan':'武汉','Nanjing':'南京','Suzhou':'苏州','Xian':'西安',"Xi’an":'西安',"Xi'an":'西安',
    'Tianjin':'天津','Chongqing':'重庆','Hefei':'合肥','Changsha':'长沙','Dalian':'大连','Dongguan':'东莞',
    'Xiamen':'厦门','Shenyang':'沈阳','Taiyuan':'太原','Shijiazhuang':'石家庄','Zhengzhou':'郑州',
    'Jinan':'济南','Qingdao':'青岛','Ningbo':'宁波','Wuxi':'无锡','Fuzhou':'福州','Nanchang':'南昌',
    'Kunming':'昆明','Guiyang':'贵阳','Nanning':'南宁','Haikou':'海口','Lanzhou':'兰州','Xining':'西宁',
    'Yinchuan':'银川','Urumqi':'乌鲁木齐','Lhasa':'拉萨','Hohhot':'呼和浩特','Changchun':'长春','Harbin':'哈尔滨',
}
ALIASES={alias.casefold():name for name,value in PROVINCE_VALUES.items() for alias in [name,value,name+'市' if name in DIRECT else value]}
ALIASES.update({alias.casefold():name for name,words in PROVINCE_ENGLISH.items() for alias in words.split('|')})


def matches(location,query):
    text=location.casefold()
    for english,chinese in CITY_NAMES.items():
        text=re.sub(r'(?<![a-z])'+re.escape(english.casefold())+r'(?![a-z])',chinese,text)
    terms=[term.strip() for term in re.split(r'[,，、;；\s]+',query) if term.strip()]
    if not terms:return True
    for term in terms:
        term=next((chinese for english,chinese in CITY_NAMES.items() if english.casefold()==term.casefold()),term)
        region=ALIASES.get(term.casefold())
        if region:
            if text.strip() in {region,PROVINCE_VALUES[region]} or PROVINCE_VALUES[region].casefold() in text:return True
            if any(city.casefold() in text for city in LOCATION_GROUPS[region]):return True
            if region in PROVINCE_ENGLISH and re.search(r'(?<![a-z])(?:'+PROVINCE_ENGLISH[region].casefold()+r')(?![a-z])',text):return True
        else:
            aliases={'remote':'远程','线上':'远程'}
            value=aliases.get(term.casefold(),term.casefold())
            value=re.sub(r'(特别行政区|自治州|地区|市)$','',value)
            if value and value in text:return True
    return False
