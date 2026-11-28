"""Conservative, explainable education and experience requirements."""
import re
from .recruitment import classify, matches as matches_recruitment

EDUCATIONS={'','any','associate_or_below','bachelor','master','doctor','unspecified'}
EXPERIENCES={'','any','entry','junior','mid','senior','expert','unspecified'}
DEGREES=[('below_associate','高中 / 中专',r'高中|中专|中技|初中'),('associate','大专',r'大专|专科|associate'),
         ('bachelor','本科',r'本科|学士|bachelor'),('master','硕士',r'硕士|研究生|master'),('doctor','博士',r'博士|doctor|ph\.?d\.?')]


def qualification_text(job):
    description=str(job.get('description') or '')
    heading=re.search(r'任职要求|职位要求|岗位要求|任职资格|岗位资格|Qualifications|Requirements',description,re.I)
    return description[heading.end():heading.end()+5000] if heading else ''


def education(job,section):
    raw=str(job.get('education') or '').strip()
    text=raw or section;origin='field' if raw else 'description' if section else 'missing'
    if raw and re.search(r'不限|不限制|无要求|any|no.?limit',raw,re.I):return {'key':'any','label':'不限学历','origin':origin}
    found=[(key,label) for key,label,pattern in DEGREES if re.search(pattern,text,re.I)]
    if found:
        key,label=found[0]
        return {'key':key,'label':label,'origin':origin}
    return {'key':'unspecified','label':'学历未注明','origin':'missing'}


def experience(job,section):
    raw=str(job.get('experience') or '').strip();text=raw or section
    origin='field' if raw else 'description' if section else 'missing'
    if (raw and re.search(r'不限|无要求|any|no.?limit',raw,re.I)) or re.search(r'经验不限|不限经验|无需.*经验',text):
        return {'key':'any','label':'经验不限','origin':origin}
    if (raw and re.search(r'应届|实习|在校|graduate|intern',raw,re.I)) or re.search(r'欢迎应届|应届生亦可|应届毕业生',text):
        return {'key':'entry','label':'应届 / 实习','origin':origin}
    pattern=r'(?<!\d)(\d{1,2})(?:\s*[-~—–至到]\s*(\d{1,2}))?\s*年(?:以上|及以上)?'
    matches=list(re.finditer(pattern,text))
    if not raw:matches=[m for m in matches if re.search(r'经验',text[m.end():m.end()+24])]
    if not matches:
        matches=list(re.finditer(r'(?<!\d)(\d{1,2})(?:\s*[-~–]\s*(\d{1,2}))?\s*\+?\s*(?:years?|yrs?)',text,re.I)) if raw else []
    if matches:
        years=int(matches[0].group(1))
        key,label=('entry','应届 / 实习') if years==0 else ('junior','1–3年') if years<3 else ('mid','3–5年') if years<5 else ('senior','5–10年') if years<10 else ('expert','10年以上')
        return {'key':key,'label':label,'minimum_years':years,'origin':origin}
    return {'key':'unspecified','label':'经验未注明','origin':'missing'}


def enrich(job):
    section=qualification_text(job)
    return {**job,'education_requirement':education(job,section),'experience_requirement':experience(job,section),'recruitment':classify(job)}


def matches(job,filters):
    if not matches_recruitment(job,filters):return False
    for field in ['education','experience']:
        selected=filters.get(field,'')
        if not selected:continue
        actual=job[field+'_requirement']['key']
        if actual=='unspecified' and filters.get('include_unspecified'):continue
        if selected=='associate_or_below' and actual in {'associate','below_associate'}:continue
        if actual!=selected:return False
    return True
