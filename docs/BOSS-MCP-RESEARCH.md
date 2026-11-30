# BOSS 浏览器会话方案调查

调查日期：2026-11-30。审查源码版本：`Snseam/boss-zhipin-mcp@08d18cc2c40675f08dc3fa47d30a09ca8b28179b`（通过 `git ls-remote` 获取 HEAD，按提交下载源码；未运行第三方程序或导入其账号数据）。

## 结论

该项目的主要可借鉴点是：登录与搜索始终在浏览器上下文中完成。优先通过 Playwright CDP 连接系统 Chrome/Edge，复用浏览器页面；备用方式为可见的持久化浏览器。它主要操作招聘者端候选人页面，不是求职者职位搜索组件，不能直接替换我们的采集器。

来源：[browser.py](https://github.com/Snseam/boss-zhipin-mcp/blob/08d18cc2c40675f08dc3fa47d30a09ca8b28179b/browser.py)、[scraper.py](https://github.com/Snseam/boss-zhipin-mcp/blob/08d18cc2c40675f08dc3fa47d30a09ca8b28179b/scraper.py)。

## 源码中的实际流程

1. `BossBrowser.launch`：优先配置的 CDP 地址及常见端口；连接失败则启动系统浏览器，使用独立 `chrome-profile`；最后回退到 `launch_persistent_context(headless=False)`。为 localhost 设置代理旁路。CDP 不是对任意普通浏览器窗口的自动接管，浏览器须开放调试端口。
2. `login`：让用户在浏览器扫码或验证，轮询已打开的 BOSS 标签页。连续出现 `about:blank` 时返回 `blocked_about_blank`，建议使用系统浏览器 CDP。代码中的“通常由自动化检测引起”是作者判断，不是已经证实的服务端原因。
3. `is_logged_in`：根据页面 URL、可见登录/验证阻挡元素及招聘后台标识判断。不是对职位搜索 API 的实际可用性验证；招聘后台 URL 且无阻挡即可视为登录，判断较宽松。
4. `search_candidates/_search_candidates`：进入招聘端 SPA 的搜索 iframe，填写关键词并 Enter。监听页面 `response` 中的候选人搜索响应，结合 DOM 卡片提取，以 expectId 合并字段。没有把 Cookie 导出后交给独立 HTTP 客户端搜索。
5. 搜索节流：配置最小间隔默认 15 秒、随机抖动上限 3 秒、每日上限及本地节流状态。风控或登录异常不进行普通自动重试，批处理返回已完成的部分结果。
6. Cookie 写入 JSON，另有持久化浏览器配置目录；CDP 模式关闭的是 Playwright 连接，保留用户系统浏览器。我们的加密会话策略不能直接用这份 JSON 保存方式替换。

来源：[browser.py](https://github.com/Snseam/boss-zhipin-mcp/blob/08d18cc2c40675f08dc3fa47d30a09ca8b28179b/browser.py)、[scraper.py](https://github.com/Snseam/boss-zhipin-mcp/blob/08d18cc2c40675f08dc3fa47d30a09ca8b28179b/scraper.py)、[config.py](https://github.com/Snseam/boss-zhipin-mcp/blob/08d18cc2c40675f08dc3fa47d30a09ca8b28179b/config.py)。

## 不能从该项目推出的结论

- 审查的浏览器、搜索源码没有显式实现 `__zp_stoken__` 算法或对错误码 37 的专门修复。它依赖网站在浏览器内维护会话，并处理页面上的验证提示。
- 搜索函数虽然接受 city、experience、salary，但审查的函数体实际操作关键词，没有发现对应筛选控件或城市参数的应用。不能按接口签名认定这些原生筛选已实现。
- 系统浏览器/CDP 不能保证网站放行。验证码仍交给用户手工完成；仓库代码不能证明我们的账号会成功。

来源：[browser.py](https://github.com/Snseam/boss-zhipin-mcp/blob/08d18cc2c40675f08dc3fa47d30a09ca8b28179b/browser.py)、[scraper.py](https://github.com/Snseam/boss-zhipin-mcp/blob/08d18cc2c40675f08dc3fa47d30a09ca8b28179b/scraper.py)。

## 与当前问题的对照

本地脱敏日志已经证实：手机确认成功，dispatcher 返回 wt2、zp_at、wbg 等 Cookie；浏览器经过 security.html 后得到 __zp_stoken__；浏览器随即关闭；boss-cli 搜索返回 SessionExpiredError，api_code=37。日志不包含凭证值。

因此，“完全没有拿到 stoken”已经不是当前失败点。“浏览器环境与 HTTP 客户端不一致”及“安全验证尚未完成便关闭页面”是待验证假设，不能把它们写成确定根因。该项目提供的是可对照的另一种会话路径。

本地证据：`data/logs/boss-login-debug.log`，18:37:42 至 18:38:06；实现位置：`src/boss.py` 的 `dispatch_login`、`complete_web_session`、`verify`。

## 建议下一步

先做同一账号的一次低频对照：保持系统浏览器打开，在同一个上下文完成登录，并由求职端页面发起一次关键词搜索，监听实际职位列表响应；确认搜索成功后才标记已连接。若网页本身也失败，停留在验证页面供用户处理；若网页成功而 HTTP 仍失败，再确认跨客户端会话迁移问题。

实现时需要新的求职端页面适配、来源串行队列和常驻浏览器生命周期。可保留 boss-cli 参数映射与结果标准化，但搜索传输需可切换；登录、搜索及健康检查应复用同一路径。沿用现有缓存和冷却，不因页面内部请求而额外轮询或全量扫描。

本次仅调查和记录方案，未替换生产搜索实现。
