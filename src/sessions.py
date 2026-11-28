"""Windows DPAPI protects browser credentials for the current OS account."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_byte))]


def protect(data, decrypt=False):
    if os.name != "nt":
        raise RuntimeError("当前会话加密实现需要 Windows DPAPI")
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
    dest = Blob()
    crypt = ctypes.windll.crypt32
    if decrypt:
        ok = crypt.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(dest))
    else:
        ok = crypt.CryptProtectData(ctypes.byref(source), "JobHunter", None, None, None, 1, ctypes.byref(dest))
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(dest.data, dest.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(dest.data, ctypes.c_void_p))


class SessionStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def path(self, source):
        if not source.replace("_", "").replace("-", "").isalnum():
            raise ValueError("来源标识无效")
        return self.directory / f"{source}.bin"

    def load(self, source):
        path = self.path(source)
        return json.loads(protect(path.read_bytes(), True)) if path.exists() else None

    def save(self, source, state):
        target = self.path(source)
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(protect(json.dumps(state).encode()))
        temporary.replace(target)

    def delete(self, source):
        self.path(source).unlink(missing_ok=True)
