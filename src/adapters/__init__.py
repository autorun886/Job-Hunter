"""Registry-backed collectors with one interface for tasks and callers."""
from .base import (AuthRequired, CollectionStopped, RateLimited, browser_context_options,
                   browser_launch, check_auth, is_authenticated, navigate)
from .deepseek import collect as collect_deepseek
from .paged import collect as collect_paged
from .moka import collect as collect_moka
from .tencent import collect as collect_tencent
from .didi import collect as collect_didi
from .enterprise import collect as collect_enterprise
from .kuaishou import collect as collect_kuaishou
from .mihoyo import collect as collect_mihoyo
from .international import collect as collect_international, collect_workday
from .apple import collect as collect_apple
from .huawei import collect as collect_huawei

REGISTRY = {
    'apple': collect_apple,
    'huawei': collect_huawei,
    'lenovo': collect_international,
    'google': collect_international,
    'workday': collect_workday,
    'deepseek': collect_deepseek,
    'bytedance': collect_paged,
    'boss': collect_paged,
    'feishu': collect_paged,
    'moka': collect_moka,
    'tencent': collect_tencent,
    'didi': collect_didi,
    'alibaba': collect_enterprise,
    'meituan': collect_enterprise,
    'netease': collect_enterprise,
    'kuaishou': collect_kuaishou,
    'jd': collect_enterprise,
    'ctrip': collect_enterprise,
    'mihoyo': collect_mihoyo,
    'xiaomi': collect_enterprise,
    'xiaohongshu': collect_enterprise,
}


def collect(page, source, companies, check_enabled, **options):
    adapter = source.get('adapter') or source['id']
    collector = REGISTRY.get(adapter)
    if collector is None:
        raise ValueError(f'来源适配器未注册：{adapter}')
    return collector(page, source, companies, check_enabled, **options)
