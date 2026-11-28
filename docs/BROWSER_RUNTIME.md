# 浏览器基础配置与访问保护

本轮采用 `artifacts/fingerprint-switching-options.md` 的 S1 和现有会话复用，以及 `artifacts/playwright-anti-detection.md` 中的上下文、启动与验证页处理建议。调研文件保留在本地，以下是实际实现范围。

## 已实现

| 项目 | 行为 |
| --- | --- |
| 统一上下文 | 登录和采集使用同一函数生成参数：zh-CN、Asia/Shanghai、1440×900 视口、1920×1080 屏幕、DPR 1、桌面无触摸 |
| 启动参数 | Edge、Chrome、Chromium 三条启动路径统一加入 `--disable-blink-features=AutomationControlled` |
| 会话 | 复用既有按来源隔离、DPAPI 加密的 storage state；继续由账号持有人登录 |
| 请求节奏 | 需要登录的来源在每次搜索导航和翻页前等待 1 秒，并再次检查取消状态 |
| 验证页 | 检查已知验证 URL、可见挑战表单／iframe、准确匹配的验证标题；暂停来源并返回 `AUTH_REQUIRED` |
| 限流 | 页面导航返回 HTTP 429 时立即结束本轮，返回 `RATE_LIMITED`，保留先前逐批保存的结果和断点 |
| 详情异常 | 详情页遇到验证或限流时向上报告，避免当成普通描述缺失吞掉 |

来源处于需要认证状态时，定时刷新暂停；普通错误和限流沿用更新间隔退避，默认 6 小时。手动刷新和显式 API 采集仍允许用户主动重试。429 检测当前覆盖页面主导航响应，页面内部异步接口响应尚未统一监测。

## 配置与边界

默认参数适用于中文桌面使用环境。其他时区可在启动服务前设置 IANA 时区，例如：

```powershell
$env:JOB_HUNTER_BROWSER_TIMEZONE = 'Asia/Shanghai'
python server.py
```

参数在服务启动环境中保持固定。程序不会自动探测出口 IP 或选择代理，时区需由使用者按实际环境设置。保持浏览器自身 UA、Client Hints 和渲染能力，保留原有自动化框架；本轮新增依赖为零。

仍使用加密 storage state，未引入持久化浏览器 profile、指纹轮换、Canvas／WebGL 注入或商业浏览器。参数固定与会话保存有助于降低配置漂移；网站检测方式、浏览器版本和登录状态仍会影响实际结果，启动参数也不代表完整隐藏自动化。

调研中关于各站检测能力的判断属于待实测假设；历史网络权限错误和弹层遮挡也应与网站验证分别诊断。这里的改动不意味着已证明被拦原因或通过了真实 BOSS 账号验证。

## 验证

```powershell
python -m unittest discover -s tests -v
python tests/browser_smoke.py
```

浏览器验证记录实际语言、时区、屏幕、视口、DPR 和原生 UA 到被 Git 忽略的 `artifacts/browser-environment.json`，并验证可见挑战暂停、隐藏组件和普通职位文本不误判、HTTP 429 停止，以及原有列表、翻页、详情与续跑流程。

浏览器公共配置位于 `src/adapters/base.py`，调度位于 `src/tasks.py`，各来源采集器位于 `src/adapters/`。原生上下文参数说明：[Playwright Browser.new_context](https://playwright.dev/python/docs/api/class-browser#browser-new-context)。
