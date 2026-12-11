"""Android stub. The tablet app always uses your passphrase, never Windows DPAPI."""


def protect(data: bytes) -> bytes:
    raise OSError("Windows login locking is not available on Android")


def unprotect(data: bytes) -> bytes:
    raise OSError("Windows login locking is not available on Android")
