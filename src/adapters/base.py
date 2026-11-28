"""Visible-page extraction; selectors live here, not in search or storage."""
import os


class AuthRequired(Exception):
    pass


class CollectionStopped(Exception):
    pass


class RateLimited(RuntimeError):
    pass


def browser_context_options(storage_state=None):
    """One stable desktop configuration for login and subsequent collection."""
    return {
        'storage_state': storage_state,
        'locale': 'zh-CN',
        'timezone_id': os.environ.get('JOB_HUNTER_BROWSER_TIMEZONE', 'Asia/Shanghai'),
        'viewport': {'width': 1440, 'height': 900},
        'screen': {'width': 1920, 'height': 1080},
        'device_scale_factor': 1,
        'is_mobile': False,
        'has_touch': False,
    }


def browser_launch(playwright, headless):
    failures = []
    for options in [{"channel": "msedge"}, {"channel": "chrome"}, {}]:
        try:
            return playwright.chromium.launch(headless=headless, args=['--disable-blink-features=AutomationControlled'], **options)
        except Exception:
            failures.append(options)
    raise RuntimeError("浏览器启动失败，请执行 python -m playwright install chromium")


def is_authenticated(page, source):
    if source["id"] == "boss":
        # A positive account indicator is required; cookies alone do not establish login.
        return page.locator(".nav-figure img, .user-nav .user-name, .nav-figure .label-text").count() > 0 and not page.locator(".login-register:visible").count()
    return False


def check_auth(page, source, require_account=True):
    # Only visible, specific challenge elements count; hidden widgets are common.
    challenge = page.locator('#challenge-form:visible, .cf-challenge:visible, iframe[src*="captcha"]:visible, iframe[src*="challenge-platform"]:visible')
    heading = page.get_by_role('heading', name='安全验证', exact=True).or_(page.get_by_role('heading', name='人机验证', exact=True))
    if challenge.count() or (heading.count() and heading.first.is_visible()):
        raise AuthRequired('页面出现人工验证，已暂停该来源；请在浏览器中完成验证后重试')
    if require_account and source["login"] and not is_authenticated(page, source):
        raise AuthRequired("需要重新登录，已暂停该来源任务")
    if any(word in page.url.lower() for word in ["/verify", "/captcha", "/security-check", "/login"]):
        raise AuthRequired("页面要求认证或验证，请在浏览器中处理后重试")


def navigate(page, url, source, timeout=45000):
    response = page.goto(url, wait_until='domcontentloaded', timeout=timeout)
    if response and response.status == 429:
        raise RateLimited('来源返回 HTTP 429，已停止本轮访问；请降低频率并稍后重试')
    # Account widgets may appear only after the SPA list has finished loading.
    check_auth(page, source, require_account=False)


