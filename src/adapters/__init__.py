"""Registry-backed collectors with one interface for tasks and callers."""
from .base import (AuthRequired, CollectionStopped, RateLimited, browser_context_options,
                   browser_launch, check_auth, is_authenticated, navigate)
from .deepseek import collect as collect_deepseek
from .paged import collect as collect_paged
from .moka import collect as collect_moka
from .tencent import collect as collect_tencent
from .didi import collect as collect_didi

REGISTRY = {
    'deepseek': collect_deepseek,
    'bytedance': collect_paged,
    'boss': collect_paged,
    'feishu': collect_paged,
    'moka': collect_moka,
    'tencent': collect_tencent,
    'didi': collect_didi,
}


def collect(page, source, companies, check_enabled, **options):
    adapter = source.get('adapter') or source['id']
    collector = REGISTRY.get(adapter)
    if collector is None:
        raise ValueError(f'来源适配器未注册：{adapter}')
    return collector(page, source, companies, check_enabled, **options)
