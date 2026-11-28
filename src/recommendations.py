"""Explainable local keyword recommendations, independent of discovery filters."""
import math
import hashlib
import re
from collections import Counter

from .cache import ResultCache
from .requirements import enrich

TERMS=set('逆向 二进制 漏洞 安全 风控 反作弊 反爬 协议 加密 安卓 客户端 服务端 后端 前端 全栈 软件 测试 自动化 运维 云原生 分布式 数据库 大数据 数据分析 数据工程 数据挖掘 数据科学 算法 机器学习 深度学习 大模型 多模态 强化学习 推荐系统 搜索引擎 计算机视觉 自然语言处理 语音 视频 图像 产品经理 产品设计 交互设计 用户研究 用户体验 商业分析 运营 增长 广告 电商 游戏 引擎 图形 渲染 嵌入式 驱动 芯片 硬件 机器人 自动驾驶 控制 感知 规划 定位 财务 审计 法务 招聘 人力资源 销售 市场 品牌 供应链 物流 采购'.split())
STOP=set('我们 你将 负责 参与 相关 工作 岗位 职位 要求 任职 职责 具有 具备 熟悉 掌握 能力 经验 优先 以上 以及 进行 负责 团队 公司 业务 技术 系统 开发 研发 工程 程师 工程师 招聘 设计 建设 良好 方面 使用 提供 完成 支持 协作 合作 了解 精通 熟练 专业 学历 本科 硕士 博士 年以 年及 及以 的工 的经 经验 经验者 有良 好的 the and for with you your our are will have from that this work team years experience skills responsibilities requirements qualifications test fixture 测试数据'.split())
ALIASES={'c++':'cpp','c#':'csharp','golang':'go','js':'javascript','py':'python','k8s':'kubernetes','安卓':'android'}
STOP.update('a an as at by to of in on is it or be we us has can not all good strong excellent communication interpersonal ability knowledge degree job position engineer engineering development develop required preferred including such using across about more than bachelor master phd company business responsible technical related'.split())


def tokens(text,*,bigrams=True):
    text=str(text or '').casefold()
    for phrase in ['测试数据','不是真实招聘','职位描述','岗位职责','工作职责','任职要求','任职资格']:
        text=text.replace(phrase,' ')
    found=set(re.findall(r'(?<![a-z0-9])[a-z][a-z0-9]*(?:\+\+|#)?(?:\.[a-z][a-z0-9]*)?',text))
    for phrase in TERMS:
        if phrase in text:found.add(phrase)
    # Bigrams provide coverage for industry terms outside the compact vocabulary.
    if bigrams:
        for run in re.findall(r'[\u4e00-\u9fff]{2,}',text):
            found.update(run[i:i+2] for i in range(len(run)-1))
    return {ALIASES.get(t,t) for t in found if t not in STOP and (len(t)>1 or t in {'c','r'})}


def features(job):
    title=tokens(job['title'])
    description=tokens(job.get('description','')[:6000],bigrams=False)
    return {t:3.0 if t in title else 1.0 for t in title|description}


class Recommendations:
    def __init__(self,store):
        self.store=store
        self.index_cache=ResultCache(max_entries=1,max_bytes=24*1024*1024)
        self.result_cache=ResultCache(max_entries=128,max_bytes=4*1024*1024)

    def index(self):
        with self.store.connect() as db:
            rows=[dict(r) for r in db.execute('SELECT id,source,company,title,location,salary,education,experience,url,description,ignored,recruitment_type,recruitment_season,recruitment_label FROM jobs')]
        documents=[];frequency=Counter()
        for row in rows:
            vector=features(row);frequency.update(vector)
            description=re.sub(r'\s+','',row.get('description','')).casefold()
            fingerprint=hashlib.sha256(description.encode()).hexdigest() if len(description)>80 else ''
            row=enrich(row);row.pop('description');documents.append({'job':row,'vector':vector,'fingerprint':fingerprint})
        return {'documents':documents,'frequency':dict(frequency)}

    def for_job(self,identity):
        revision=self.store.recommendation_revision()
        value,_=self.result_cache.get((revision,identity),lambda:self.rank(identity,revision))
        return value

    def rank(self,identity,revision):
        index,_=self.index_cache.get(revision,self.index)
        documents=index['documents'];frequency=index['frequency'];n=len(documents)
        target=next((d for d in documents if d['job']['id']==identity),None)
        if not target:return []
        idf={t:math.log(1+(n+1)/(count+1)) for t,count in frequency.items()}
        vector={t:w*idf[t] for t,w in target['vector'].items()}
        norm=math.sqrt(sum(w*w for w in vector.values()))
        if not norm:return []
        scored=[]
        for document in documents:
            job=document['job']
            if job['id']==identity or job['ignored']:continue
            shared=vector.keys()&document['vector'].keys()
            meaningful=[t for t in shared if t in TERMS or re.fullmatch(r'[a-z][a-z0-9+#.]*',t)]
            if not meaningful or len(shared)<2:continue
            title_shared=tokens(target['job']['title'])&tokens(job['title'])&set(meaningful)
            if not title_shared and len(meaningful)<2:continue
            other={t:w*idf[t] for t,w in document['vector'].items()}
            denominator=norm*math.sqrt(sum(w*w for w in other.values()))
            score=sum(vector[t]*other[t] for t in shared)/denominator if denominator else 0
            if score<.16:continue
            words=sorted(meaningful,key=lambda t:(-(vector[t]*other[t]),-len(t),t))
            words=[t for t in words if not any(t!=longer and t in longer for longer in words)]
            scored.append((score,job,{**job,'shared_keywords':words[:5]},document['fingerprint']))
        scored.sort(key=lambda item:(-item[0],item[1]['id']))
        results=[];seen=set();seen_content=set()
        original=(target['job']['company'],target['job']['title'].casefold().strip())
        for _,job,result,fingerprint in scored:
            key=(job['company'],job['title'].casefold().strip())
            if key in seen or key==original:continue
            content_key=(job['company'],fingerprint)
            if fingerprint and (content_key in seen_content or content_key==(target['job']['company'],target['fingerprint'])):continue
            if fingerprint:seen_content.add(content_key)
            seen.add(key);result.pop('ignored',None);results.append(result)
            if len(results)==6:break
        return results
