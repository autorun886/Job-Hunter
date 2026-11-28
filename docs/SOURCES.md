# 来源接入与扩展指南

当前有 20 个官方职位来源，另有 BOSS 采集适配器和待接入的猎聘入口。公司目录与来源独立：目录中的其他公司仍需增加适配器。原计划的后续重点包括阿里、百度、美团、京东、网易、快手、拼多多等独立招聘系统。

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
| `boss` | [BOSS直聘](https://www.zhipin.com/) | boss | 所选公司 |
| `liepin` | [猎聘](https://www.liepin.com/) | 待接入 | 所选公司 |

## 采集能力与限制

| 适配器 | 原站关键词 | 列表预算 | 描述与详情 |
| --- | --- | --- | --- |
| deepseek | 读取公开列表，再在本地筛选 | 当前观察到的单页列表 | 尝试补充全部已观察职位的详情 |
| bytedance / feishu | URL keywords 搜索 | 每个词最多 10 页，一般每页 10 条 | 列表摘要先入库；显式指定采集词时最多补 100 条详情 |
| moka | 读取公开列表；采集词仅选择需要补详情的职位 | 最多 10 页，常见每页 30 条 | 列表可能提供描述；指定词时从已观察列表选出候选，最多补 100 条详情 |
| tencent | 公开职位接口按关键词搜索 | 每个词最多 10 页，每页 20 条 | 列表含职责；指定词时最多补 100 条职责及要求 |
| didi | 公开列表，本地筛选 | 最多 10 页，每页 20 条 | 列表同时提供职责和要求，字段齐全时标为完整描述 |
| boss | 所选公司及关键词搜索 | 每家公司每个词最多 10 页 | 当前以可见列表为主，登录与验证由账号持有人完成 |

页数上限意味着结果可能只是部分覆盖，尤其是大型公司。Moka、滴滴的采集词不会减少原站列表范围；筛选应在本地搜索中表达。原站页大小、结构和字段可能变化。标题、描述及公司业务归属都是规则匹配，投递前请核对原始职位。

新浪当前列表主要提供标题和元信息，描述需进入详情补充；缺少描述的职位会明确计入 `missing_description`。智元机器人当前接入的是校招入口，不能据此推断其社招覆盖。

默认最多同时运行两个采集浏览器，其他任务显示排队；取消会在等待队列或后续检查点停止任务。各来源保持独立会话、任务、断点和存储标识；职位标识使用来源与原站 ID，跨来源同名职位分别保留。

明确返回的空列表可作为成功的零结果记录，历史职位保留；页面未识别、网络异常、人工验证和 HTTP 429 分别报告错误或暂停状态，均不会据此确认职位下架。

## 使用示例

在网页“发现职位”中选择公司和对应渠道，点击刷新。新增来源默认未启用，保留个人原有选择。外部程序也可以直接指定范围：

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
