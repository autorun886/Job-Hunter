"""Read-only process metadata; environment hints are not network capability tests."""
import ctypes
import os
from ctypes import wintypes
from datetime import datetime, timezone


def process_runtime():
    result = {'pid':os.getpid(),'observed_at':datetime.now(timezone.utc).isoformat(timespec='seconds'),'network_disabled_hint':os.environ.get('CODEX_SANDBOX_NETWORK_DISABLED')=='1','restricted_sid_count':None,'token_has_restrictions':None,'token_is_appcontainer':None,'note':'环境变量仅为提示；实际网络能力取决于当前进程令牌、系统策略和连通性测试。运行上下文变更后，应重新启动长期运行的采集进程。'}
    if os.name != 'nt':
        return result
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    advapi=ctypes.WinDLL('advapi32',use_last_error=True)
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    advapi.OpenProcessToken.argtypes=[wintypes.HANDLE,wintypes.DWORD,ctypes.POINTER(wintypes.HANDLE)]
    advapi.GetTokenInformation.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
    token=wintypes.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(),8,ctypes.byref(token)):
        result['inspection_error']=ctypes.get_last_error()
        return result
    try:
        for kind,name in [(21,'token_has_restrictions'),(29,'token_is_appcontainer'),(11,'restricted_sid_count')]:
            size=wintypes.DWORD()
            advapi.GetTokenInformation(token,kind,None,0,ctypes.byref(size))
            if size.value:
                buffer=ctypes.create_string_buffer(size.value)
                if advapi.GetTokenInformation(token,kind,buffer,size,ctypes.byref(size)):
                    value=ctypes.cast(buffer,ctypes.POINTER(wintypes.DWORD))[0]
                    result[name]=int(value) if kind==11 else bool(value)
    finally:
        kernel.CloseHandle(token)
    return result
