"""Recruitment type and season are independent, with explicit evidence."""
import re
from .catalog import SOURCES

TYPES={'social':'社招','campus':'校招','intern':'实习','unspecified':'招聘类型未注明'}
SEASONS={'autumn':'秋招','spring':'春招','unspecified':'批次未注明'}


def classify(job):
    source=next((s for s in SOURCES if s['id']==job.get('source')), {})
    title=str(job.get('title') or '')
    label=str(job.get('recruitment_label') or '')
    kind=job.get('recruitment_type') or ''
    origin='field' if kind in TYPES and kind!='unspecified' else 'missing'
    if origin=='missing':kind='unspecified'
    # A specific internship title takes precedence over a broad campus portal.
    if re.search(r'实习|\bintern(?:ship)?\b',title,re.I):kind='intern';origin='title'
    elif kind=='unspecified' and re.search(r'实习|\bintern(?:ship)?\b',label,re.I):kind='intern';origin='field'
    elif kind=='unspecified' and re.search(r'校招|校园|应届|20\d{2}届|\bgraduate\b',title,re.I):kind='campus';origin='title'
    if kind=='unspecified':
        for key,pattern in [('intern',r'实习|intern'),('campus',r'校招|校园|应届|graduate'),('social',r'社招|社会招聘|experienced')]:
            if re.search(pattern,label,re.I):kind=key;origin='field';break
    if kind=='unspecified' and source.get('recruitment_type') in TYPES:
        kind=source['recruitment_type'];origin='source'
    season=job.get('recruitment_season') or ''
    season_origin='field' if season in SEASONS and season!='unspecified' else 'missing'
    if season_origin=='missing':
        season='unspecified'
        for text,where in [(label,'field'),(title,'title')]:
            if re.search(r'秋招|秋季(?:(?:校园)?招聘|返场|补录)|autumn\s+recruit|fall\s+recruit',text,re.I):season='autumn';season_origin=where;break
            if re.search(r'春招|春季(?:(?:校园)?招聘|返场|补录)|spring\s+recruit',text,re.I):season='spring';season_origin=where;break
    evidence_parts=[]
    if origin=='title' or season_origin=='title':evidence_parts.append(title)
    if origin=='field' or season_origin=='field':evidence_parts.append(label or '官网招聘类型字段：'+TYPES[kind])
    if origin=='source':evidence_parts.append(source.get('name',''))
    evidence='；'.join(dict.fromkeys(part for part in evidence_parts if part))
    return {'type':kind,'type_label':TYPES[kind],'type_origin':origin,'season':season,'season_label':SEASONS[season],'season_origin':season_origin,'evidence':evidence}


def matches(job,filters):
    for field,key in [('recruitment_type','type'),('recruitment_season','season')]:
        selected=filters.get(field,'')
        if selected and job['recruitment'][key]!=selected:return False
    return True
