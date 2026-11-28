"""External API credentials are independent from the web UI session token."""
import os
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .sessions import SessionStore


def get_api_token(directory, create=False, reset=False):
    configured = os.environ.get('JOB_HUNTER_API_TOKEN')
    if configured:
        if len(configured) < 24:
            raise ValueError('JOB_HUNTER_API_TOKEN 至少需要24字符')
        return configured
    vault = SessionStore(Path(directory) / 'secrets')
    if reset:
        target=vault.path('external_api')
        if target.exists():
            stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            shutil.copy2(target,target.with_name(f'external_api.{stamp}.bin.bak'))
        token=secrets.token_urlsafe(32)
        vault.save('external_api',{'token':token})
        return token
    try:
        saved = vault.load('external_api')
    except OSError as exc:
        raise RuntimeError('当前Windows安全上下文无法解密旧API凭证。可用 python server.py --reset-api-token 备份旧凭证并生成新令牌；外部客户端需使用新令牌。') from exc
    if saved:
        return saved['token']
    if not create:
        raise FileNotFoundError('尚未创建外部API凭证，请先启动服务')
    token = secrets.token_urlsafe(32)
    vault.save('external_api', {'token': token})
    return token
