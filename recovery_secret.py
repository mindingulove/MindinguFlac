"""Generated recovery secret stored in the operating system credential store."""
from __future__ import annotations

import base64
import os
import secrets
import sys


def _new() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")


def _mac() -> tuple[str, bool]:
    import Security
    base = {Security.kSecClass: Security.kSecClassGenericPassword,
            Security.kSecAttrService: "Mindinguflac Friends", Security.kSecAttrAccount: "Recovery secret"}
    # Sandboxed or unsigned builds may lack the entitlement for iCloud Keychain.
    # Check both stores before creating anything so a local identity never
    # silently changes if iCloud availability changes later.
    for sync in (False, True):
        query = {**base, Security.kSecAttrSynchronizable: sync}
        code, data = Security.SecItemCopyMatching({**query, Security.kSecReturnData: True,
                                                   Security.kSecMatchLimit: Security.kSecMatchLimitOne}, None)
        if code == 0:
            return bytes(data).decode(), sync
    secret = _new()
    for sync in (True, False):
        query = {**base, Security.kSecAttrSynchronizable: sync}
        code, _ = Security.SecItemAdd({**query, Security.kSecValueData: secret.encode(),
                                      Security.kSecAttrAccessible: Security.kSecAttrAccessibleAfterFirstUnlock}, None)
        if code == 0:
            return secret, sync
        if code == Security.errSecDuplicateItem:
            code, data = Security.SecItemCopyMatching({**query, Security.kSecReturnData: True,
                                                       Security.kSecMatchLimit: Security.kSecMatchLimitOne}, None)
            if code == 0:
                return bytes(data).decode(), sync
    raise RuntimeError(f"Keychain could not save recovery secret ({code})")


def _windows() -> str:
    import ctypes
    from ctypes import wintypes
    class Credential(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                    ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
                    ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    api.CredReadW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(Credential)))
    api.CredReadW.restype = wintypes.BOOL
    api.CredWriteW.argtypes = (ctypes.POINTER(Credential), wintypes.DWORD)
    api.CredWriteW.restype = wintypes.BOOL
    api.CredFree.argtypes = (ctypes.c_void_p,)
    api.CredFree.restype = None
    result = ctypes.POINTER(Credential)()
    target = "Mindinguflac Friends Recovery"
    if api.CredReadW(target, 1, 0, ctypes.byref(result)):
        try:
            return ctypes.string_at(result.contents.CredentialBlob, result.contents.CredentialBlobSize).decode("utf-8")
        finally:
            api.CredFree(result)
    if ctypes.get_last_error() != 1168:
        raise OSError(ctypes.get_last_error(), "Could not read Windows Credential Manager")
    secret = _new()
    blob = (ctypes.c_ubyte * len(secret))(*secret.encode())
    credential = Credential(Type=1, TargetName=target, CredentialBlobSize=len(blob), CredentialBlob=blob,
                            Persist=2, UserName="Mindinguflac")
    if not api.CredWriteW(ctypes.byref(credential), 0):
        raise OSError(ctypes.get_last_error(), "Could not save to Windows Credential Manager")
    return secret


def get_or_create() -> dict:
    if os.environ.get("MINDINGUFLAC_ANDROID") == "1":
        from java import jclass
        context = jclass("com.chaquo.python.Python").getPlatform().getApplication()
        secret = str(jclass("com.mindinguflac.android.FriendsSecret").getOrCreate(context))
        return {"secret": secret, "store": "Android Keystore", "cloud_sync": False}
    if sys.platform == "darwin":
        secret, synchronizable = _mac()
        return {"secret": secret, "store": "Keychain", "cloud_sync_requested": synchronizable}
    if sys.platform == "win32":
        return {"secret": _windows(), "store": "Windows Credential Manager", "cloud_sync": False}
    raise RuntimeError("No supported system credential store is available")
