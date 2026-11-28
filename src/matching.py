"""Explain the strength of a reverse-engineering job match, without a model."""
import re

TECHNICAL = re.compile(r'逆向|反汇编|二进制|Frida|Xposed|Ghidra|\bIDA\b|\bJEB\b|脱壳|reverse\s+engineer',re.I)
SECTION = re.compile(r'(?m)^[ \t【\[]*(加分项|优先条件|岗位职责|任职要求|职位要求|岗位要求|职位描述)[】\]:： \t]*$')
BINARY_CONTEXT = re.compile(r'Android|iOS|客户端|移动端|二进制|反汇编|汇编|Frida|Xposed|Ghidra|\bIDA\b|\bJEB\b|脱壳|加固|混淆|协议分析|漏洞|恶意软件|木马|\bELF\b|\bAPK\b|\bDEX\b|\bARM\b|\bx86\b',re.I)
CATEGORIES = {'direct_title':100,'technical_description':70,'bonus_skill':40,'related_security':20,'contextual_mention':10}


def classify_reverse(job):
    title=job.get('title','')
    description=job.get('description','')
    match=TECHNICAL.search(title)
    if match:
        category,reason,text='direct_title','职位标题直接提及逆向技术',title
    else:
        headings=list(SECTION.finditer(description))
        technical=[]
        contextual=[]
        for found in TECHNICAL.finditer(description):
            nearby=description[max(0,found.start()-120):found.end()+120]
            if not BINARY_CONTEXT.search(nearby):
                contextual.append(found)
                continue
            preceding=[h for h in headings if h.start()<found.start()]
            bonus=bool(preceding and preceding[-1].group(1) in {'加分项','优先条件'})
            start=max(description.rfind(ch,0,found.start()) for ch in ['\n','；',';','。'])+1
            endings=[pos for ch in ['\n','；',';','。'] if (pos:=description.find(ch,found.end()))!=-1]
            clause=description[start:min(endings) if endings else len(description)]
            bonus=bonus or '优先' in clause
            technical.append((found,bonus))
        core=next((item for item in technical if not item[1]),None)
        if core:
            match,category,reason=core[0],'technical_description','职责或要求中提及逆向技术'
        elif technical:
            match,category,reason=technical[0][0],'bonus_skill','逆向技术仅出现在加分或优先条件中'
        elif contextual:
            match,category,reason=contextual[0],'contextual_mention','提及逆向，但附近缺少二进制或客户端技术证据'
        else:
            match,category,reason=None,'related_security','命中客户端安全、移动安全或反作弊等相关方向'
        text=description
    snippet=text[max(0,match.start()-35):match.end()+100] if match else ''
    return {**job,'match_category':category,'match_score':CATEGORIES[category],'match_reason':reason,'match_snippet':snippet}
