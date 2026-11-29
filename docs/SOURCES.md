# 来源接入与扩展指南

当前有 47 个官方职位来源，另有 BOSS 采集适配器、待接入的猎聘和百度入口。公司目录与来源独立：目录中的其他公司仍需增加适配器。原计划的后续重点包括拼多多、宇树等独立招聘系统，以及百度入口问题的确认。

## 已注册来源

| ID | 来源 | 适配器 | 公司范围 |
| --- | --- | --- | --- |
| `deepseek` | [DeepSeek 官网](https://talent.deepseek.com/) | deepseek | DeepSeek |
| `bytedance` | [字节跳动官网](https://jobs.bytedance.com/experienced/position) | bytedance | 字节跳动 / 字节Seed / 抖音电商 / 火山引擎 |
| `minimax` | [MiniMax 官网](https://vrfi1sk8a0.jobs.feishu.cn/index/) | feishu | MiniMax |
| `baichuan` | [百川智能官网](https://cq6qe6bvfr6.jobs.feishu.cn/baichuanzhaopin) | feishu | 百川智能 |
| `modelbest` | [面壁智能官网](https://modelbest.jobs.feishu.cn/career/position/list) | feishu | 面壁智能 |
| `01ai` | [零一万物官网](https://01ai.jobs.feishu.cn/index/position/list) | feishu | 零一万物 |
| `shengshu` | [生数科技官网](https://shengshu.jobs.feishu.cn/index/position/list) | feishu | 生数科技 |
| `li` | [理想汽车官网](https://li.jobs.feishu.cn/index) | feishu | 理想汽车 |
| `lilith` | [莉莉丝游戏官网](https://lilithgames.jobs.feishu.cn/career) | feishu | 莉莉丝游戏 |
| `moonshot` | [月之暗面官网](https://app.mokahr.com/apply/moonshot/148506#/jobs) | moka | 月之暗面 |
| `zhipu` | [智谱AI官网](https://app.mokahr.com/social-recruitment/zphz/148983?locale=zh-CN#/jobs) | moka | 智谱AI |
| `stepfun` | [阶跃星辰官网](https://app.mokahr.com/apply/step/94904#/jobs) | moka | 阶跃星辰 |
| `tencent` | [腾讯官网](https://careers.tencent.com/search.html) | tencent | 腾讯 / 腾讯游戏 / 腾讯云 / 腾讯混元 / 腾讯金融科技 |
| `sina` | [新浪集团官网](https://app.mokahr.com/social-recruitment/sina/43535#/jobs) | moka | 新浪 / 微博 |
| `kuro` | [库洛游戏官网](https://kurogame.jobs.feishu.cn/index/position/list) | feishu | 库洛游戏 |
| `anker` | [安克创新官网](https://anker-in.jobs.feishu.cn/index) | feishu | 安克创新 |
| `ponyai` | [小马智行官网](https://ponyai.jobs.feishu.cn/ponyai) | feishu | 小马智行 |
| `agibot` | [智元机器人校招官网](https://agirobot.jobs.feishu.cn/campusrecruitment) | feishu | 智元机器人 |
| `hypergryph` | [鹰角网络官网](https://jobs.hypergryph.com/apply/hypergryph/26325/#/jobs) | moka | 鹰角网络 |
| `didi` | [滴滴官网](https://talent.didiglobal.com/social/) | didi | 滴滴 |
| `alibaba` | [阿里控股集团官网](https://talent-holding.alibaba.com/off-campus/position-list) | alibaba | 阿里巴巴 |
| `meituan` | [美团官网](https://zhaopin.meituan.com/web/social) | meituan | 美团 |
| `netease` | [网易官网](https://hr.163.com/job-list.html) | netease | 网易 / 网易游戏 / 网易有道 |
| `kuaishou` | [快手官网](https://zhaopin.kuaishou.cn/recruit/e/#/official/social/?workLocationCode=domestic) | kuaishou | 快手 / 可灵AI / 快手电商 |
| `jd` | [京东官网](https://zhaopin.jd.com/web/job/job_info_list/3) | jd | 京东 / 京东科技 |
| `aliyun` | [阿里云官网](https://careers.aliyun.com/off-campus/position-list) | alibaba | 阿里巴巴 / 阿里云 |
| `taotian` | [淘天集团官网](https://talent.taotian.com/off-campus/position-list) | alibaba | 阿里巴巴 / 淘天集团 |
| `tongyi` | [阿里通义官网](https://careers-tongyi.alibaba.com/off-campus/position-list) | alibaba | 阿里巴巴 / 阿里通义实验室 |
| `aidc` | [阿里国际官网](https://aidc-jobs.alibaba.com/zh/off-campus/position-list) | alibaba | 阿里巴巴 / 阿里国际数字商业 |
| `mihoyo` | [米哈游社招](https://jobs.mihoyo.com/#/position) | mihoyo | 米哈游，仅当前社招入口 |
| `ctrip` | [携程社招](https://job.ctrip.com/#/experienced/jobList) | ctrip | 携程，含标题明确的实习职位 |
| `ctrip-campus` | [携程校招](https://job.ctrip.com/#/campus/jobList?kind=1) | ctrip | 携程，应届校招生 |
| `sensetime` | [商汤社招](https://hr-jobs.sensetime.com/exp/) | feishu | 商汤科技 |
| `papergames` | [叠纸社招](https://career.papegames.com/social/position/list) | feishu | 叠纸游戏，含明确标注的实习岗位 |
| `papergames-campus` | [叠纸校招](https://career.papegames.com/campus/position/list) | feishu | 叠纸游戏，校招正式与实习按职位标签区分 |
| `momenta` | [Momenta社招](https://momenta.jobs.feishu.cn/talent) | feishu | Momenta |
| `momenta-campus` | [Momenta校招与实习](https://momenta.jobs.feishu.cn/campus) | feishu | Momenta，Mstar、校招、日常实习等项目 |
| `sunborn` | [散爆网络社招](https://jobs.sunborngame.com/social-recruitment/micateam/142158/#/jobs) | moka | 散爆网络 |
| `sunborn-campus` | [散爆网络校招与实习](https://jobs.sunborngame.com/campus-recruitment/micateam/146166#/jobs) | moka | 散爆网络，当前观察到实习岗位 |
| `shiyue` | [诗悦网络社招](https://app.mokahr.com/social-recruitment/shiyuehr/72054#/jobs) | moka | 诗悦网络 |
| `shiyue-campus` | [诗悦网络校招](https://campus.shiyue.com/campus-recruitment/shiyuehr/72055#/jobs) | moka | 诗悦网络，按具体标题区分校招与实习 |
| `mobvoi` | [出门问问招聘](https://mobvoi.jobs.feishu.cn/index/) | feishu | 出门问问，通用招聘入口，不预设招聘类型 |
| `xiaomi` | [小米社招](https://hr.xiaomi.com/website/opportunities.html) | xiaomi | 小米 / 按职位证据筛选小米汽车 |
| `xiaomi-campus` | [小米校招](https://hr.xiaomi.com/website/opportunities.html) | xiaomi | 小米 / 小米汽车 |
| `xiaomi-intern` | [小米实习](https://hr.xiaomi.com/website/opportunities.html) | xiaomi | 小米 / 小米汽车 |
| `xiaohongshu` | [小红书社招](https://job.xiaohongshu.com/social/position) | xiaohongshu | 小红书 |
| `xiaohongshu-campus-2027` | [小红书 2027 秋招](https://job.xiaohongshu.com/campus/position) | xiaohongshu | 小红书，2027 秋招项目 |
| `baidu` | [百度官网（入口待确认）](https://talent.baidu.com/jobs/social) | 待接入 | 百度 / 百度智能云 / 百度文心 |
| `boss` | [BOSS直聘](https://www.zhipin.com/) | boss | 所选公司 |
| `liepin` | [猎聘](https://www.liepin.com/) | 待接入 | 所选公司 |

## 公共部门独立来源

公共部门在 `/public-sector` 单独使用，独立存储于 `data/public-sector.sqlite3`，不计入上方 47 个企业官网来源，也不写入企业职位、收藏、搜索方案或订阅。来源复选框的启停单独保存；取消正在采集的来源，会在下一个检查点停止并保留已到达记录。

| ID | 官方入口 | 本轮采集范围 |
| --- | --- | --- |
| `guopin-public` | [国资央企招聘平台](https://cujiuye.iguopin.com/job) | 官网正常加载的公开岗位响应；最多 5 页，每页 20 条，只保留单位性质明确为国企、央企、地方国企或事业单位的记录 |
| `mohrss-public` | [中央和国家机关所属事业单位公开招聘平台](https://search.mohrss.gov.cn/was5/web/search?channelid=202079&orderby=-docreltime) | 最新 2 页公告，每页约 10 篇；每轮最多补 10 篇正文，招聘公告优先 |
| `shanghai-public` | [上海人社事业单位招聘公告](https://rsj.sh.gov.cn/tzpgg_17408/index.html) | 最新列表最多 20 篇，每轮最多补 15 篇正文 |
| `beijing-public` | [北京市事业单位招聘](https://www.beijing.gov.cn/fwcj/quickQuery/page/zhaopin/index.html) | 官网正常请求返回的最新 40 篇公开公告；保留正文、报名日期、原公告和岗位表链接 |
| `tianjin-public` | [天津人社事业单位公开招聘](https://hrss.tj.gov.cn/ztzl/ztzl1/sydwgkzp/) | 最新列表最多 20 篇，每轮最多补 15 篇正文；支持原站相对链接 |
| `shanghai-sasac-public` | [上海国资委国企招聘](https://www.gzw.sh.gov.cn/shgzw_xxgk_cqzp/index.html) | 最新列表最多 20 篇，每轮最多补 15 篇正文；图片公告保留海报链接 |

国聘翻页保留原站公开的站点上下文参数，核验响应页码，不复制账号或联系人字段。单位性质只采纳原站明确标签；“国企”保持央地未细分。公开列表中其他性质的企业不纳入此工作区。事业单位公告属于信息发布记录，不把一篇公告冒充一个具体岗位；附件保持原站链接，尚未自动解析 PDF、Word 或表格中的岗位。

日期优先使用原站报名起止字段。公告正文只提取短报名语句中紧随“截止 / 截至 / 至”的完整年月日；缺少年份、存在多组不同截止日期或只出现笔试日期时，保留时间待核对。日期没有时分时按当日结束用于筛选，界面保留原句。已知截止前、7 天内截止、尚未开始、已截止和时间待核对分别筛选，不把时间未知当作正在报名；不根据公告性质推断事业编制。

公开招聘与后续通知分别记录。拟聘公示、成绩、面试、取消、延期和补充公告默认隐藏，勾选“含公示与后续通知”后可查，报名资格与变更以原公告及报名系统为准。地区和学历使用已明确取得的元信息，不把单位办公地址或多个岗位中的某一项条件当成统一要求。

列表逐批入库；已取得的完整正文不会被列表刷新降级覆盖，公告正文 24 小时内复用，缓存命中不占本轮新正文额度，再次更新可继续补未取得的正文，失败不丢弃历史内容。两个工作区共用浏览器并发额度，搜索只读本地数据。来源失败或限流会显示在独立更新记录中；程序中断后保留结果，可再次发起更新，不宣称公告任务支持企业采集器的逐详情断点续跑或定时订阅。

2026-11-29 第一批实测通过产品 API 发起采集，三个来源任务均成功；国聘同一轮最多保存预算内记录，历史多轮累计可能超过单轮数量。

| 来源 | 累计记录 | 完整正文 | 明确截止时间 |
| --- | ---: | ---: | ---: |
| 国资央企招聘平台 | 107 | 107 | 107 |
| 中央和国家机关事业单位 | 20 | 20 | 4 |
| 上海人社事业单位 | 16 | 16 | 11 |

累计 143 条，全部已取得正文，122 条有明确截止时间；默认排除 9 条公示及后续通知，显示 134 条岗位与招聘公告。三个来源的原始详情链接均已抽样打开，核对标题一致。70 项单元测试、新公共部门浏览器回归和原企业页面浏览器回归通过，覆盖数据隔离、启停、单位性质、报名时间、正则、关注备注、附件、原站分页上下文、缓存补全文额度及手机布局。

2026-11-29 第二批新增北京、天津及上海国资委三个来源，独立工作区共有 6 个来源。原有来源选择保持独立，新来源可逐个启用或暂停。广东省人社入口本轮空响应、广州人社入口显示拦截提示，未注册为已接入来源。

北京响应中已经包含正文及报名日期，保留最新 40 篇。官网同时面向应届毕业生和社会人员的公告返回 `recruitment.type: multiple`、`recruitment.types` 数组及原始招聘范围，按任一明确对象筛选均可命中，不硬归入单一类型。发布部门不当作招聘单位；原站仅显示日期的字段按日期保留，不把午夜零点当成明确报名截止时刻。

上海国资委来源默认采用官方“国企招聘”栏目口径 `state_owned`，不据发布网站直接推断每家单位均为地方国企。仅原文明确以“本市地方国有企业提供”等句子说明招聘主体时，细分为 `local` 并保留原句。公告记录新增 `region` 表示发布范围，区别于具体岗位的 `location`；地区筛选同时覆盖这两项，页面明确显示“发布范围”。

天津的相对链接先由浏览器解析为绝对链接再保存；标题去掉项目符号及独立日期行。图片公告的 `detail_kind` 为 `poster`，保留原站海报链接与已有文字，不计入文本正文完整数量；无须先下载完大幅图片才识别链接。不做 OCR，不推断图内资格和截止时间；原有完整文本或海报不会被无正文列表刷新覆盖。

| 第二批来源 | 新增记录 | 文本正文 | 图片海报 |
| --- | ---: | ---: | ---: |
| 北京市事业单位 | 40 | 40 | 0 |
| 天津人社事业单位 | 20 | 19 | 1 |
| 上海国资委国企招聘 | 15 | 3 | 12 |

第二批共新增 75 条；工作区累计 218 条，205 条文本正文、13 条海报，默认排除后续通知后显示 207 条。三个新增来源的原始链接均抽样核对标题一致。75 项单元测试及公共部门浏览器回归通过，覆盖混合对象、日期精度、地区语义、单位性质证据、附件、相对链接、未下载完的海报和缓存保留。

公共部门 API 与企业 API 分开，仍使用同一 Bearer Token：

```python
# c 为 JobHunterClient；这些请求不会修改企业页面设置。
c.request('/public-sector')
c.request('/public-sector/collections', {'sources': ['guopin-public', 'shanghai-public']})
c.request('/public-sector/search', {
    'query': '计算机', 'status': 'closing', 'include_notices': False,
    'regex': '软件|计算机|网络安全', 'limit': 50, 'offset': 0,
})
c.request('/public-sector/records/RECORD_ID')
c.request('/public-sector/records/RECORD_ID/state', {'favorite': True, 'note': '准备报名材料'})
```

## 采集能力与限制

| 适配器 | 原站关键词 | 列表预算 | 描述与详情 |
| --- | --- | --- | --- |
| deepseek | 读取公开列表，再在本地筛选 | 当前观察到的单页列表 | 尝试补充全部已观察职位的详情 |
| bytedance / feishu | URL keywords 搜索 | 每个词最多 10 页，一般每页 10 条 | 列表摘要先入库；显式指定采集词时最多补 100 条详情 |
| moka | 读取公开列表；采集词仅选择需要补详情的职位 | 最多 10 页，常见每页 30 条 | 列表可能提供描述；指定词时从已观察列表选出候选，最多补 100 条详情 |
| tencent | 公开职位接口按关键词搜索 | 每个词最多 10 页，每页 20 条 | 列表含职责；指定词时最多补 100 条职责及要求 |
| didi | 公开列表，本地筛选 | 最多 10 页，每页 20 条 | 列表同时提供职责和要求，字段齐全时标为完整描述 |
| alibaba | 原站关键词搜索；各业务门户独立 | 每个词最多 10 页，每页 20 条 | 通过当前门户的匿名页面取得请求参数与 CSRF 会话信息，列表含职责和要求 |
| meituan / netease / jd | 原站关键词搜索 | 每个词最多 10 页，每页 20 条 | 列表含职责和要求；京东使用原站表单参数与公开职位名称 |
| kuaishou | 官网正常输入关键词并翻页 | 每个词最多 10 页，使用原站实际页大小 | 读取页面正常产生的职位响应；签名由官网自身处理，包含职责和要求 |
| boss | 所选公司及关键词搜索 | 每家公司每个词最多 10 页 | 当前以可见列表为主，登录与验证由账号持有人完成 |

页数上限意味着结果可能只是部分覆盖，尤其是大型公司。Moka、滴滴的采集词不会减少原站列表范围；筛选应在本地搜索中表达。原站页大小、结构和字段可能变化。标题、描述及公司业务归属都是规则匹配，投递前请核对原始职位。

新浪当前列表主要提供标题和元信息，描述需进入详情补充；缺少描述的职位会明确计入 `missing_description`。智元机器人当前接入的是校招入口，不能据此推断其社招覆盖。

阿里控股、阿里云、淘天、通义与阿里国际分别注册和保存，来源不会合并。选中母公司可汇总所选业务来源；单选子业务不会调度兄弟业务站点。阿里国际保留其 `/zh/` 路径，职位链接使用原站 ID，不包含临时请求令牌。

百度社招和校园入口在当前采集环境中均观察到 HTTP 200 后跳转 `about:blank`，未获得有效列表；原因尚待确认。该入口的 `adapter` 保持空值，显示为待接入，避免把空白页面当作“没有职位”。

默认最多同时运行两个采集浏览器，其他任务显示排队；取消会在等待队列或后续检查点停止任务。各来源保持独立会话、任务、断点和存储标识；职位标识使用来源与原站 ID，跨来源同名职位分别保留。

明确返回的空列表可作为成功的零结果记录，历史职位保留；页面未识别、网络异常、人工验证和 HTTP 429 分别报告错误或暂停状态，均不会据此确认职位下架。

## 使用示例

在网页“发现职位”选择公司，官网会自动关联，点击“获取最新职位”。可在“网站与账号”单独暂停来源。外部程序也可以直接指定范围：

```powershell
python client.py search --companies Tencent --sources tencent --preset reverse --collect --keywords 逆向 --wait 30
python client.py search --companies 月之暗面 智谱AI MiniMax --sources moonshot zhipu minimax --preset reverse
```

第二条命令只搜索本地职位；首次使用需要先从网页或采集接口更新相应来源。API 提交与网页方案独立，不会修改网页已保存的选择。`GET /api/v1/sources` 返回可用性和最后任务信息。

## 适配器结构

```text
src/adapters/
  __init__.py    REGISTRY 与统一采集入口
  base.py        浏览器、上下文、验证页、限流和取消异常
  deepseek.py    DeepSeek 列表与详情
  paged.py       飞书 / 字节 ATS 与既有 BOSS 分页
  moka.py        Moka 渲染页面列表、翻页与详情
  tencent.py     腾讯公开招聘接口
  didi.py        滴滴公开招聘接口
  enterprise.py  阿里各门户、美团、网易、京东的公开接口与标准化
  kuaishou.py    快手原站正常搜索、翻页与职位响应
  mihoyo.py      米哈游公开 ATS 列表与有预算的详情补充
```

任务系统只调用统一的 `collect()`。注册名未找到时立即报错，避免误用其他网站的采集逻辑。

新增网站的步骤：

1. 从公司官网确认有效招聘入口，核对页面主体。旧域名或第三方汇总只能作为线索。
2. 在 `src/catalog.py` 添加 `id / name / url / companies / adapter / login`；单公司来源设置准确的 `company`。
3. 能复用 ATS 时选已有适配器；新系统在独立模块实现采集并加入 `REGISTRY`。
4. 返回标准职位字段 `external_id / company / title / location / description / description_kind / url`。ID 采用稳定原站标识，列表摘要用 `listing`，取得完整职责和要求后再用 `full`。
5. 列表与详情通过 `on_batch(rows, phase)` 分批保存，阶段为 `listing / listing_complete / detail`；在循环中检查 `check_enabled()`，复用 `resume` 和 `detail_cache`。
6. 对空列表与页面识别失败作明确区分；验证和限流向上报告。仅保存职位业务字段。
7. 用页面样本测试公司归属、异步翻页、重复项、详情和续跑，再通过产品 API 进行真实采集、搜索与来源核验。更新本文和 README 后发布。

相关测试在 `tests/test_adapters.py`、`tests/test_workflows.py` 和 `tests/browser_smoke.py`。

## 本轮实测

2026-11-28，通过产品 `/api/v1/collections`、`/search`、`/jobs` 和任务查询接口验证。下表为新增来源在首轮列表采集与定向详情补充后的本地累计观察数，受分页预算限制，不代表官网职位总数。

| 来源 | 已保存职位 | 缺少描述 |
| --- | ---: | ---: |
| MiniMax | 107 | 1 |
| 百川智能 | 23 | 0 |
| 面壁智能 | 94 | 0 |
| 零一万物 | 50 | 0 |
| 生数科技 | 100 | 0 |
| 理想汽车 | 100 | 0 |
| 莉莉丝游戏 | 93 | 0 |
| 月之暗面 | 110 | 0 |
| 智谱AI | 141 | 8 |
| 阶跃星辰 | 300 | 0 |
| 腾讯 | 205 | 0 |
| 新浪 | 161 | 158 |
| 库洛游戏 | 100 | 0 |
| 安克创新 | 100 | 5 |
| 小马智行 | 55 | 0 |
| 智元机器人 | 100 | 1 |
| 鹰角网络 | 300 | 0 |
| 滴滴 | 200 | 0 |

此外验证了腾讯“逆向”的 5 条详情、MiniMax“安全”的 28 条详情、月之暗面 22 条详情和新浪 3 条详情。采集结果均由产品适配器落库，调研脚本只用于识别入口与页面结构。人工 BOSS 登录仍需账号持有人另行验证。

## 第二批实测：互联网大厂与阿里各业务门户

同日继续通过产品 API 验证 9 个新增来源。先采集默认列表，再按原站“逆向”关键词补充。累计新增保存 1,567 条职位，均取得职责和要求；以下仍是受分页预算限制的本地观察数。

| 来源 | 累计保存 | 原站“逆向”查询返回 |
| --- | ---: | ---: |
| 阿里控股集团 | 200 | 0 |
| 美团 | 206 | 7 |
| 网易 | 189 | 9 |
| 快手 | 100 | 1 |
| 京东 | 198 | 0 |
| 阿里云 | 200 | 0 |
| 淘天集团 | 200 | 0 |
| 阿里通义 | 73 | 0 |
| 阿里国际 | 201 | 2 |

原站关键词返回与本地规则匹配含义不同：本地“逆向”方案同时考虑标题、描述和技术关键词，并排除物流等同名干扰。在上述已保存职位中得到 41 条相关、12 条核心匹配。原站关键词零结果也不会清除之前保存的职位。

验证包括阿里门户的匿名请求引导及国际站语言路径、京东公开职位名称与表单分页、快手原站搜索和分页、母公司汇总与子业务隔离。39 项自动化测试和浏览器验证通过。百度入口单独保留为待确认状态，未计入已接入数量。


## 第三批实测：招聘类型与批次

2026-11-28，五个新增来源经产品 API `/collections` 发起采集，`/search` 与 `/jobs` 验证。共新增保存 948 条职位，均包含职责和要求；不是官网全量。每个来源每词最多十页，每页二十条。

| 来源 | 本地累计保存 | 类型 | 批次 |
| --- | ---: | --- | --- |
| 小米社招 | 200 | 社招 | 按职位明确标注，否则未注明 |
| 小米校招 | 200 | 校招 | 按职位明确标注，否则未注明 |
| 小米实习 | 200 | 实习 | 按职位明确标注，否则未注明 |
| 小红书社招 | 200 | 社招 | 按职位明确标注，否则未注明 |
| 小红书 2027 秋招 | 148 | 校招，明确实习标题优先标实习 | 秋招 |

小米复用官网公开职位接口，官网脚本明确映射 `type=1/2/3` 为社招、校招、实习，三者分别分页、保存和暂停。原站详情链接可能指向小米飞书 ATS，保留官网给出的稳定岗位链接。

校招入口内明确带“实习”的职位标题优先归入实习。因此本轮按职位类型筛选为社招 400、校招 347、实习 201；按校招和秋招交集筛选为 148。入口数量与类型筛选数量分别表达原始来源与具体职位属性。本轮默认列表中，本地逆向方案命中 20 条。

小红书按 `recruitType` 分页，2027 秋招入口使用官网当前项目 `campus_autumn_27`，项目切换时应重新核对；不据此宣称覆盖所有年份、春招或所有实习项目。列表包含职责与资格要求。校招页曾显示 149 条，实际分页观察去重保存 148 条，数量会随官网更新变化。

`recruitment_type` 可选 `social/campus/intern/unspecified`，`recruitment_season` 可选 `autumn/spring/unspecified`，留空表示不限。API、保存条件和订阅共用分类。响应的 `recruitment` 给出类型、批次及证据来源。优先官网明确字段，其次具体职位标题或专用入口；不因九月抓取就标秋招，不因描述提及带教实习生就把正式岗位标成实习。

```powershell
python client.py search --companies 小米 小红书 --source-mode auto --recruitment-type intern
python client.py search --companies 小红书 --source-mode auto --recruitment-type campus --recruitment-season autumn
```

第三批时，拼多多社招入口可打开，但正常页面的职位列表请求返回 `400023`，未计入已接入数量；携程仅找到国际招聘首页。两者当时均未用空列表冒充采集成功。携程国内入口的后续接入见第四批。


## 第四批实测：米哈游、携程、商汤

2026-11-29，新增四个入口，通过产品 API 发起默认列表采集，并定向更新米哈游、携程的“逆向”和商汤的“安全”。招聘类型来自专用入口和明确标题；携程校招中的秋招标记依据具体职位标题，不把所有校招统一推断成秋招。未宣称覆盖米哈游、商汤的校招或实习专门项目。

米哈游使用官网公开 ATS，每词最多十页、每页二十条。`jobName` 的原站搜索会匹配描述；“逆向”查询返回五条安全相关岗位，均取得完整职责及要求。默认更新最多补四十条详情，显式关键词更新最多补一百条，复用近期完整详情及续跑检查点。未补充的职位保留列表摘要或缺失描述状态，建议按目标关键词再更新。

携程社招与校招独立存储，原站 `category=1/2`，应届校招另带 `kind=1`。每词最多十页、每页二十条。普通 HTTP 请求会跳转验证页，适配器先打开官网，再使用页面内正常请求，保留原站浏览器会话。验证跳转、非 JSON、HTTP 429 与有效空结果分别处理，保留历史数据。列表通常包含职责与资格说明，只有明确识别两部分时才标记为完整详情；不保存招聘联系人等非职位字段。

商汤的页面结构复用飞书适配器：每词最多十页，通常每页十条；默认保存列表职责摘要，定向关键词更新再补资格要求与详情。首次页面加载存在短暂的零计数，适配器等待实际职位卡片，不把该状态当成有效空列表。

宇树官网能观察到二十六条服务器渲染列表，但本轮详情页未取得有效岗位正文，未注册为已接入来源。拼多多此前的列表校验问题仍保留待查。

本轮四个来源累计新增保存 549 条职位，其中 286 条标记为完整职责与要求，其余为列表摘要或描述缺失；数据受分页和详情预算限制。所有原站详情链接分别抽样打开核对。

| 来源 | 本地累计观察 | 完整职责与要求 | 缺少描述 |
| --- | ---: | ---: | ---: |
| 米哈游社招 | 202 | 45 | 147 |
| 携程社招 | 203 | 184 | 0 |
| 携程校招 | 43 | 41 | 0 |
| 商汤社招 | 101 | 16 | 1 |

本地逆向方案命中 12 条，携程校招和秋招交集为 41 条。商汤“安全”查询的 16 条岗位已补充完整详情。59 项自动化测试与浏览器回归通过，覆盖携程页面内请求、分页、类型参数、人工验证与限流，以及米哈游的描述命中、去重、详情、有效空结果与续跑。

## 第五批实测：叠纸游戏、Momenta

2026-11-29，分别接入两家公司的社招及校招入口，复用飞书适配器。选择意向公司即可自动关联这四个来源，也能逐个暂停。支持 API 公司别名 `papergames`、`momenta`。

职位卡片的招聘项目元信息现在保存为 `recruitment_label`，不从职责正文推断招聘类型。实习标签优先于宽泛的应届标题或校招入口；叠纸的“2027校园招聘（秋季返场）”属于明确秋招证据。Momenta 的 Mstar、2027届校园招聘、日常实习等项目分别保留，未明确标注春秋批次的职位保持“批次未注明”。

通过产品 API 分别发起默认列表采集，并定向更新叠纸、Momenta 社招的“安全”和校招入口的“实习”。原站关键词也可能匹配描述，搜索“实习”返回的岗位仍按每个职位自己的标题、项目标签分类。默认列表每词最多十页，当前社招入口各有超过一百个岗位，本轮采集仅代表预算内已观察结果。列表职责摘要与完整详情分别标记。

第四范式候选校招入口本轮显示零结果，云深处校招页面多次超时，均未加入已接入数量。四个新增来源均抽样打开原始详情链接，标题一致且职责、任职要求区块可见。61 项单元测试及浏览器回归通过，覆盖自动关联、单独取消、招聘项目标签、实习识别和秋季返场分类。

| 来源 | 已保存记录 | 完整详情 | 缺少描述 |
| --- | ---: | ---: | ---: |
| 叠纸社招 | 102 | 6 | 0 |
| 叠纸校招 | 24 | 9 | 0 |
| Momenta社招 | 117 | 45 | 3 |
| Momenta校招与实习 | 33 | 26 | 0 |

合计 276 条来源记录，其中 86 条有完整详情，其余保留列表摘要或明确标记缺失。叠纸校招入口的 24 条记录均有明确秋招证据，含 23 条校招正式岗位和 1 条实习；Momenta 校招入口为 16 条校招、17 条实习。不同入口仍分别保存，不将此总数等同于全网去重职位数。

## 第六批实测：散爆网络、诗悦网络、出门问问

2026-11-29，新增五个入口。散爆的社招、校招独立保存；诗悦社招使用官网指向的 Moka 页面，校招使用 `campus.shiyue.com` 下的公开职位列表；出门问问使用其“加入我们”页面指向的飞书招聘站。支持公司别名 `sunborn/shiyue/mobvoi`，选择公司自动关联相应来源，各入口可分别暂停。

本轮修复 Moka 翻页判断：散爆页面的“最新职位”链接位于主列表前，并在翻页时保持不变。采集和翻页检查现在共用实际职位卡片选择器，排除没有职位标题元素的推荐链接，避免误报翻页超时。浏览器回归用固定推荐链接及异步翻页验证这一场景。

Moka 卡片的职位性质标签同时保留。分类说明按实际使用的标题、字段或入口展示证据，避免拿“全职”标签解释标题中的“校招”或“实习”。诗悦部分岗位虽标全职，标题明确写实习，仍识别为实习。未从 2027 届或采集月份推断秋招；出门问问通用入口没有明确社招、校招字段时保持类型未注明。

通过产品 API 完成五个来源的默认采集，再用“客户端”“实习”“AI”等词补详情，并补齐诗悦校招 2027 届岗位及社招开发、测试等候选。Moka 采集词只选择预算内需要补详情的候选，仍保存已观察的公开列表。诗悦默认列表以标题为主，未补详情的岗位可能缺少描述、地点和学历；不按公司办公地址填充工作地点。详情缓存继续复用，列表更新不覆盖已取得的完整描述。

五个来源均抽样打开原始详情链接，核对职位标题和详情区块。62 项单元测试与浏览器回归通过，覆盖来源自动关联、单独暂停、推荐链接干扰翻页、招聘类型及证据说明。

| 来源 | 已保存记录 | 完整详情 | 缺少描述 |
| --- | ---: | ---: | ---: |
| 散爆社招 | 101 | 18 | 3 |
| 散爆校招与实习 | 2 | 2 | 0 |
| 诗悦社招 | 106 | 16 | 90 |
| 诗悦校招 | 13 | 13 | 0 |
| 出门问问 | 9 | 9 | 0 |

合计 231 条来源记录，58 条完整详情。散爆社招包含 4 条明确实习岗位，校招入口当前两条均为实习；诗悦校招为 12 条校招、1 条实习。缺少描述的记录仍可按标题搜索，但正文技能筛选覆盖有限，应指定采集词补详情后再查询。当前没有明确春秋批次证据，均保留批次未注明。
