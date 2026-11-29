# Job Hunter 运行与 API 参考

浏览器基础参数、验证页暂停和 `RATE_LIMITED` 限流处理见[浏览器运行说明](BROWSER_RUNTIME.md)。

首次安装与网页操作请先阅读[项目首页](../README.md)。本文保留较详细的运行、缓存和接口说明。命令默认在仓库根目录、已安装依赖的 Python 环境中执行。

本机运行的个人职位聚合工作台。公司与数据渠道分别选择，按来源保存职位，使用正则规则统一搜索、收藏和管理职位。

## 启动

需要 Python 3.11+。网页与数据库仅依赖 Python 标准库；采集和登录使用 Playwright。

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
python server.py
```

打开 http://127.0.0.1:8765 。程序优先使用本机 Edge，其次 Chrome，最后 Playwright Chromium。仅绑定本机回环地址，退出终端后定时采集停止。

如果切换了 Windows 账户或执行安全上下文，旧 DPAPI 凭证可能解密失败。可显式运行 `python server.py --reset-api-token`，先备份旧加密凭证再生成当前账户的新API令牌；职位数据库和筛选配置不受影响。原令牌会失效，外部调用方需更新凭证。浏览器登录会话也绑定其创建账户，必要时由账号持有人重新登录。

可指定端口和独立数据目录：

```powershell
python server.py --port 8766 --data data-personal
```

## 使用

1. 在“发现职位”选择公司和数据渠道。十个分类均可展开；同名公司跨分组同步选中状态。
2. 公开官网可直接刷新；BOSS 在“数据来源”点击“连接账号”，在独立浏览器中正常登录，回到页面点击“完成登录”。程序检测账号标识后保存会话。
3. 网页添加包含或排除关键词，逗号分隔多个词，选择匹配字段。包含规则可选 AND/OR，任一排除规则命中即排除。自定义正则通过 API 的 `rules` 字段提交。
4. 点击“搜索职位”应用关键词和筛选条件，查看命中与被排除职位。详情显示匹配片段。需要下次复用时，在“保存的搜索”中保存为新方案。API 规则语法是 Python `re`，最大20条、每条500字符，整轮执行最多3秒。
5. 在“保存的搜索”中保存整组条件，下次一键恢复。
6. “数据来源”可设置更新间隔（默认6小时），支持定时、搜索过期刷新及手动刷新。来源任务互斥，不会并发使用同一会话。

取消来源或公司会停止相关后续采集；历史记录保留。重新选中后可继续查询。收藏同样遵循当前选择与规则。

## 接入范围（详见来源清单）

最新入口与能力以[来源接入清单](SOURCES.md)为准；以下保留最初几个来源的细节。

| 来源 | 实现范围 |
| --- | --- |
| DeepSeek 官网 | 提取官方公开职位列表、投递链接；逐条尝试补充职位描述 |
| 字节跳动官网 | 提取公开列表、标题、地点、类别和列表中职位描述；每轮最多10页 |
| BOSS直聘 | 人工登录、会话核验与复用、按所选公司关键词查询可见列表，每家公司最多10页；公司名称需与目录精确匹配 |
| 猎聘 | 可选目录入口，适配器待接入，不启动采集 |
| 其余公司官网 | 公司目录已收录，需逐个增加来源适配器 |

公开页面结构可能变化。BOSS 的实际扫码与会话复用需要账号持有人完成端到端验证；账号标识选择器集中在 `src/adapters/`。部分来源仅有列表字段，描述缺失会明确显示，描述包含规则对此不会命中。

曾出现由受限执行器启动的产品采集服务返回 `ERR_NETWORK_ACCESS_DENIED`。这不代表整台电脑没有网络：独立诊断进程的 HTTPS、Edge 和 Chrome 访问都成功，旧产品服务仍失败。2026-11-28 切换到允许外网的执行上下文、重建当前账户可解密的API凭证并重启后，服务限制SID数量为0，DeepSeek官网已通过产品API成功采集32条真实职位。BOSS 登录仍由账号持有人完成。

排查此错误时使用已认证的 `GET /api/v1/runtime`，检查**产品服务进程**的 PID 和 `restricted_sid_count`，不要只测试另一个终端进程。故障对比中，旧产品服务进程有5个限制SID，而独立诊断进程为0；同一台电脑上的独立 Edge、Chrome 和 HTTPS 请求均能访问两个官网，旧产品任务仍在建立连接时失败。判断指向服务的启动安全上下文，而非网站拒绝或解析器错误。环境中的 `CODEX_SANDBOX_NETWORK_DISABLED` 只作为诊断提示，单独清除该变量不会更改 Windows 进程令牌。应在正常用户终端关闭旧实例、重新启动服务，再调用原采集API验证。

目前采集是有限页面观察，不保证全量覆盖；一次缺失或采集异常不会标记职位下架。跨来源记录分别展示，自动相似分组、完整下架确认、薪资结构化与更多官网适配器属于后续扩展。

## 数据与会话

- `data/jobs.sqlite3`：职位、选择配置、收藏、任务记录。
- `data/snapshots/<source>/`：本轮解析得到的来源职位快照（并非原始完整网页）。
- `data/sessions/<source>.bin`：Windows DPAPI 加密的 Playwright storage state，包含 Cookie、localStorage、IndexedDB；仅同一 Windows 账号可解密。
- 会话不包含 sessionStorage；如具体网站依赖它，需要单独扩展适配器。
- 点击断开连接会停止任务并删除该来源会话。退出程序时浏览器进程随任务终止。
- 本地数据目录已加入 `.gitignore`；原始页面、认证 Cookie 和凭证不写入运行日志。

本地写入接口需要每次启动生成的令牌，并校验 Host 和 Origin；网页从 `/api/state` 获得令牌。工具不提供远程访问与多人账户。

## 加载与缓存策略

- 静态文件使用内容 ETag 和条件请求，文件变化后重新下载；较大 JSON 与静态资源使用 gzip 压缩。
- 工作区状态只在页面内存中缓存 ETag 和响应；未变化时返回304，避免重复传输与重绘。带令牌的响应仍设置 `no-store`，不持久化到浏览器缓存或 localStorage。
- 搜索结果使用进程内 LRU 缓存：最多32组、序列化预算32MB、有效期5分钟；同一查询的并发请求共享一次计算，失败不缓存。每次启动清空缓存。
- 缓存键包括公司、来源、关键词、城市、正则、组合方式、收藏过滤和数据库职位版本。职位新增、更新、删除或收藏变化，通过数据库触发器递增版本，后续查询立即使用新版本。
- 正则校验缓存最多128组，有效期10分钟；未启用规则时直接返回结果，省去子进程启动。
- 闲置页面每30秒检查状态，有采集或登录任务时每2秒检查；切到后台暂停轮询，恢复前台立即核验。无变化时保留原 DOM；后台职位更新也不会自动应用尚未提交的规则草稿。
- 重复配置不再提交保存；新搜索取消旧的前端请求，保留上一批结果直到新结果返回。列表首批渲染50条，再按需加载，每次增加50条。目前搜索响应仍包含完整结果，分批的是页面渲染。
- 采集新鲜度同时考虑来源和公司范围。新增选中公司后，即使来源刚更新也会重新检查；采集失败保留历史数据，并按更新周期退避，避免连续搜索反复请求异常来源。手动刷新可立即重试。

可重复运行合成数据基准：`python tests/benchmark_cache.py`。该测试与浏览器测试使用临时数据库，不修改个人职位库。

## 外部程序 API

来源健康归并在“网站与账号”，检查结果独立于采集状态。`GET /api/v1/health` 只表示本地服务存活；招聘网站的适配器检查使用以下接口，均需要 Bearer Token：

| 请求 | 作用 |
| --- | --- |
| `GET /api/v1/sources/health` | 读取全部来源的缓存结果，不访问外网 |
| `POST /api/v1/sources/health` | 以 `{"sources":["apple","huawei"]}` 异步提交批量检查 |
| `GET /api/v1/sources/{source_id}/health` | 读取单来源结果与最近 10 次记录 |
| `POST /api/v1/sources/{source_id}/health` | 以 `{}` 提交单来源检查，返回 202 |

Python 客户端使用 `client.check_sources(['apple','huawei'])` 提交，再调用 `client.source_health('apple')` 查询。提交返回 `queued / reused / busy`；进行中的相同检查不会重复排队，采集中的来源跳过。后台检查串行执行并共用采集的浏览器并发限制。

结果包含 `status / code / message / checked_at / duration_ms / sample_size / stale / probe_scope`。`healthy` 仅表示适配器首个非空批次的关键字段可解析；`empty` 单独表示空结果，不宣称网站整体正常；此前曾有样本、现在为空时标记 `degraded / EMPTY_REGRESSION`。另外区分 `changed / network_error / login_required / rate_limited / unsupported / interrupted / error`。结果超过 24 小时标记过期，不自动停用来源或删除职位。

检查不保存探测职位、账号状态或原始响应，不更新采集任务与搜索配置。持久化信息保存在本地数据库的 `source_health` 和 `source_health_runs`，每来源保留最近 10 次记录。当前检查覆盖列表样本，不覆盖全量分页及独立详情解析。

网页是产品的一个调用端。外部程序与AI工具使用版本化的 `/api/v1`，无需操作网页，也无需读取职位数据库。

- 文档：http://127.0.0.1:8765/api-docs
- OpenAPI：http://127.0.0.1:8765/api/v1/openapi.json
- 认证：`Authorization: Bearer TOKEN`。外部令牌与网页会话令牌独立，保存在 `data/secrets/external_api.bin` 中，通过 Windows DPAPI 加密，重启后保持有效。
- 首次启动服务后，使用 `python server.py --print-api-token` 查看本机凭证；也可通过至少24字符的 `JOB_HUNTER_API_TOKEN` 环境变量设置。
- 默认只监听 `127.0.0.1`，供本机外部程序调用；未开启公网访问。

```powershell
# 独立客户端：触发产品采集 → 查询任务 → 调用产品搜索
python client.py search --preset reverse --companies 字节跳动 --sources bytedance --collect --keywords 逆向 --wait 30 --output artifacts/reverse-search.json
```

客户端除读取本机API凭证外，仅通过HTTP调用产品。根目录 `client.py` 是入口，依赖 `src/client.py`；外部调用方也可按 OpenAPI 使用任意 HTTP 客户端，并设置自己的 Bearer Token。

先检查计划、再采集或恢复查询：

```powershell
python client.py plan --preset reverse --companies ByteDance --sources 字节跳动官网 BOSS直聘 猎聘
python client.py search --preset reverse --companies ByteDance --sources 字节跳动官网 --collect --retry-failed --keywords 逆向 --wait 30
python client.py task 6 --wait 0
```

`POST /api/v1/search/plan` 不启动任务，返回渠道 `readiness`、可直接提交的 `collection_request`、阻塞原因和下一步操作。逆向方案默认建议“逆向、二进制、客户端安全”三个采集词，也可通过 `--keywords` 覆盖。

支持常用名称别名，例如 `ByteDance` → `字节跳动`、`字节跳动官网` → `bytedance`；响应的 `applied_filters` 返回实际使用的名称。CLI 默认跳过需要登录、尚未实现和此前失败的来源，保留跳过原因；显式 `--retry-failed` 才重试失败来源，避免循环重复同一失败采集。

搜索返回 `search_status`（`matches`、`no_match`、`no_data`）和 `data_status`（`available`、`partial`、`pending`、`unavailable`、`not_collected`），并提供 `warnings`、`next_actions`。零条数据不再只能解释为“没有匹配岗位”。账号未连接时，即使底层来源仍是 `idle`，对外也会显示 `readiness: login_required`。

客户端退出码：0 表示调用完成；2 表示采集失败或数据源不可用；3 表示客户端连接或配置错误；4 表示任务仍在运行或来源忙碌。`--wait` 到期时保留任务ID，供后续 `task` 命令查询。需要持续集成时，可直接导入 `JobHunterClient`，调用 `plan()`、`collect()`、`wait()` 和 `search()`。

| 方法与路径 | 行为 |
| --- | --- |
| `GET /api/v1/catalog` | 公司目录与预设规则 |
| `GET /api/v1/sources` | 来源、接入与认证状态 |
| `GET /api/v1/runtime` | 服务进程PID、限制SID数量等只读诊断信息 |
| `POST /api/v1/search` | 正则筛选、分页、来源覆盖、命中依据 |
| `POST /api/v1/search/plan` | 来源可用性、阻塞原因、采集建议，不启动任务 |
| `GET /api/v1/jobs/{job_id}` | 完整职位描述 |
| `POST /api/v1/collections` | 按请求范围异步采集，返回任务ID |
| `GET /api/v1/collections/{task_id}` | 持久化任务状态与错误码 |
| `POST /api/v1/sources/boss/login` | 请求账号持有人在浏览器登录 |
| `POST /api/v1/sources/boss/login/complete` | 提交登录完成核验 |

搜索与采集分离，均不修改网页保存的筛选条件。未指定公司与来源时使用工作区选择，关键词和规则则默认为空；`preset: "reverse"` 启用标题及描述匹配，并排除逆向物流等同名岗位。`preset` 与 `rules` 二选一；显式 `query` 会与规则取交集。

搜索默认每页50条，最多200条，默认不返回完整描述。支持 `offset`、`include_description`、`include_rejected`。翻页时检查 `revision`，变化后应从第一页重查。

逆向方案返回 `match_category`、`match_score`、`match_reason` 和 `match_snippet`，匹配强度作为关键词同级的次级排序依据。类别分别为标题直接命中 `direct_title`、职责或要求提及技术上下文 `technical_description`、仅列为加分项或行内“优先”条件 `bonus_skill`、相关安全方向 `related_security`、只有泛化逆向表述 `contextual_mention`。例如“逆向优秀Agent产品”附近没有二进制或客户端技术证据时归为泛化提及。可传 `match_categories: ["direct_title", "technical_description"]` 排除仅加分或弱相关岗位。`category_counts` 返回各类数量，`category_excluded_count` 与正则排除数量分别统计；这是一组可解释规则，并非岗位真实性或适配度保证。

### 关键词优先的相关度排序

`sort: relevance` 在筛选完成后、分页之前，对全部匹配结果按以下优先级逐项比较：

1. 搜索框文字：标题完整一致、标题完整关键词、标题片段、正文、公司或部门。英文词边界区分 Java 与 JavaScript；筛选仍采用现有查询方式。
2. 包含条件：标题优先于正文，同级比较标题及全文中的不同命中词覆盖，最多计 8 个。重复堆词不增加覆盖数量；排除条件不加分，公司、部门和地点规则仅用于约束范围。
3. 逆向方案匹配类别、完整详情、近期观察状态、首次发现时间，最后用公司、标题和记录 ID 稳定排序。

没有搜索框文字时，标题 / 正文的包含条件成为首要依据；智能“逆向岗”转换为方案后，使用方案实际命中的关键词。用户正则仍在最多运行 3 秒的独立进程中执行，排序进程只消费有界命中证据。`sort: recent/company` 继续分别按发现时间、公司排序。

相关度结果中的 `relevance` 提供关键词层级、原因、命中词、覆盖数量及次级依据，层级是优先顺序而非适配百分比。最终顺序以 `jobs` 数组为准，`match_score` 仅代表逆向类别强度。网页结果摘要标注关键词优先，详情的“筛选依据”可查看当前排序说明。排序在缓存计算阶段完成，翻页共享同一顺序。

本地产品 API 对比使用同一数据版本：搜索“安全”共 840 条，前 20 条标题命中从 4 条提高到 20 条；Python 共 918 条、智能“逆向岗”共 159 条，三组命中总数均保持一致。69 项单元测试及浏览器回归通过。

```powershell
python client.py search --preset reverse --companies 字节跳动 --sources bytedance --match-categories direct_title technical_description
```

采集返回HTTP 202；相同来源与范围的进行中任务复用。不同范围冲突时返回409，批量请求可能部分接受，未接受的来源在 `busy` 中列明。客户端通过 `terminal` 判断任务是否结束，通过 `error_code` 区分 `AUTH_REQUIRED`、`NETWORK_ACCESS_DENIED`、`COLLECTION_FAILED` 和 `CANCELLED`。来源失败与本地搜索零结果分别表达。

### 旧版匹配导出

预留 `POST /api/matching/jobs`，接收与搜索相同的配置并返回 `{schema_version: 1, jobs: [...]}`。职位包含稳定ID、来源、公司、标题、描述、地点、原始链接和采集时间。外部程序先读取 `/api/state` 中的 `token`，在 POST 请求头设置 `X-Job-Hunter-Token`。此接口只导出规则筛选结果，不上传简历、不调用模型。

## 文件结构

```text
src/                  Python 应用源码
  server.py           本地 HTTP 服务与静态页面
  api_v1.py           外部 API 与 OpenAPI 定义
  client.py           外部 API 客户端与 CLI
  catalog.py          公司分类、来源配置
  domain.py           公司归属、城市名称匹配
  search_config.py    网页、API、保存搜索的公共筛选配置
  rules.py            具有进程超时的正则执行
  matching.py         职位相关性与匹配依据
  discovery.py        来源可用性与采集建议
  storage.py          SQLite 存储、方案、职位状态
  cache.py            搜索结果缓存
  adapters.py         招聘页面适配与账号核验
  tasks.py            调度、增量采集、取消与续跑
  sessions.py         DPAPI 会话加解密
  credentials.py      API 凭证管理
  runtime_info.py     服务进程诊断
web/                  无构建依赖的前端与 API 文档
tests/                单元测试、浏览器验证与缓存基准
docs/                 产品说明与架构设计
server.py             服务启动入口
client.py             客户端入口，兼容外部导入
start.cmd             Windows 双击启动
requirements.txt      Python 依赖
data/                 本机数据、登录状态与凭证（Git 忽略）
artifacts/            测试截图和运行结果（Git 忽略）
```

新增来源只需在 `src/adapters/` 实现适配器并在 `src/catalog.py` 注册。公司目录与来源接入状态独立，目录收录不代表已接入。设计文档见 [架构设计](DESIGN.md) 与 [产品说明](PRODUCT.md)。

在仓库根目录运行 `python server.py` 或 `python -m src` 启动服务；客户端使用 `python client.py` 或 `python -m src.client`。源码内部使用相对导入，数据和前端路径以仓库根目录定位。

## 日常搜索工作流

网页可保存、更新和恢复搜索条件，网页与外部 API 使用同一套筛选逻辑。订阅提醒已移除，旧提醒接口返回 HTTP 410；历史表保留但不再读取或生成提醒。

地点 `北京` 和 `北京市` 等常见写法统一匹配。默认智能关键词把“逆向岗”识别为逆向规则方案，`query_mode: "literal"` 保留逐字搜索。字节 Seed、火山引擎等业务选择根据职位中的团队证据归属到母公司来源，覆盖范围仍取决于原始职位信息。

“仅看未读新增”表示尚未打开的职位；打开详情会标记已读。支持忽略、恢复、收藏、备注，以及 `new / researching / applied / interviewing / closed` 投递状态。`since` 可按首次发现时间筛选。来源的最近观察时间与详情完整度单独展示，长期未观察不直接推断职位已下架。

采集按列表页和详情逐批落库，搜索可立即读取已到达的数据。取消保留已采集职位、断点和登录会话；续跑跳过完成的详情。列表尚未完成时会重新读取列表，取消在当前页面操作结束后的检查点生效。新鲜完整详情按刷新间隔复用；列表摘要不会覆盖已保存的完整描述。

```powershell
python client.py search --plan-id 1 --city 北京市 --only-new
python client.py task 18 --cancel
python client.py task 18 --resume
python client.py search-plans
python client.py notifications
```

新增接口：`GET/POST /api/v1/search-plans`、`POST /search-plans/{id}/update`、`POST /search-plans/{id}/delete`、`POST /jobs/{id}/state`、`GET/POST /subscriptions`、`GET /notifications`、`POST /notifications/read`、`GET /collections`、`POST /collections/{id}/cancel`、`POST /collections/{id}/resume`（均带 `/api/v1` 前缀）。搜索接受 `plan_id` 并允许请求字段覆盖方案。Python 客户端提供 `save_plan()`、`subscribe()`、`job_state()`、`cancel()`、`resume()`。

## 验证命令

```powershell
python -m unittest discover -s tests -v
python tests/browser_smoke.py
node --check web/app.js
python -m compileall -q src server.py client.py
```

接入参考：[DeepSeek 招聘](https://talent.deepseek.com/)、[字节招聘](https://jobs.bytedance.com/experienced/position)、[Playwright 认证状态文档](https://playwright.dev/python/docs/auth)。
