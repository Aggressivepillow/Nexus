"""Encrypted storage for the Star Citizen telemetry passphrase using Windows DPAPI.

The passphrase is never stored in plain text. On Windows it is protected with CryptProtectData
so only the same user on the same machine can decrypt it. On other platforms the functions
raise OSError so tests can mock them.
"""
import os
from pathlib import Path

def _dpapi_available():
    return os.name == 'nt'

def protect(data: bytes) -> bytes:
    """Encrypt data for the current Windows user. Raises OSError on failure or non-Windows."""
    if not _dpapi_available():
        raise OSError('DPAPI is only available on Windows')
    import ctypes
    from ctypes import wintypes
    class DATA_BLOB(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_byte))]
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in = DATA_BLOB(len(data), ctypes.cast(ctypes.create_string_buffer(data), ctypes.POINTER(ctypes.c_byte)))
    blob_out = DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError('CryptProtectData failed')
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)

def unprotect(data: bytes) -> bytes:
    """Decrypt data protected for the current Windows user. Raises OSError on failure or non-Windows."""
    if not _dpapi_available():
        raise OSError('DPAPI is only available on Windows')
    import ctypes
    from ctypes import wintypes
    class DATA_BLOB(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_byte))]
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in = DATA_BLOB(len(data), ctypes.cast(ctypes.create_string_buffer(data), ctypes.POINTER(ctypes.c_byte)))
    blob_out = DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError('CryptUnprotectData failed')
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)

def store_path(data_dir: Path) -> Path:
    return data_dir / 'telemetry_passphrase.dpapi'

def save(data_dir: Path, passphrase: str) -> None:
    """Encrypt and write the passphrase. Never logs or returns the plaintext."""
    if not isinstance(passphrase, str) or not passphrase:
        raise ValueError('Passphrase must be a non-empty string')
    protected = protect(passphrase.encode('utf-8'))
    path = store_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + '.partial')
    try:
        part.write_bytes(protected)
        os.replace(part, path)   # a crash leaves the old passphrase or the new one, never half of it
    finally:
        part.unlink(missing_ok=True)

def load(data_dir: Path) -> str | None:
    """Load and decrypt the passphrase, or None if absent or undecryptable."""
    path = store_path(data_dir)
    if not path.is_file():
        return None
    try:
        if path.stat().st_size > 4096:
            return None   # bounded read: a DPAPI blob for a 128-character passphrase is far smaller
        protected = path.read_bytes()
        return unprotect(protected).decode('utf-8')
    except (OSError, UnicodeDecodeError):
        return None

def forget(data_dir: Path) -> None:
    """Delete the stored passphrase file if it exists."""
    path = store_path(data_dir)
    if path.is_file():
        path.unlink()
