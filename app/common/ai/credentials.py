"""Per-service credentials in the current Windows user's local vault."""
import hashlib

try:
    import win32cred
    import pywintypes
except ImportError:
    win32cred = None


class VaultError(Exception):
    pass


def target(url):
    address = url.strip().rstrip('/')
    return 'Groove/AIPlaylist/' + hashlib.sha256(address.encode()).hexdigest()


def read_key(url):
    if not win32cred or not url:
        return ''
    try:
        entry = win32cred.CredRead(target(url), win32cred.CRED_TYPE_GENERIC, 0)
        return entry['CredentialBlob'].decode('utf-16-le')
    except pywintypes.error as exc:
        if exc.winerror == 1168:  # ERROR_NOT_FOUND
            return ''
    except (ValueError, KeyError, AttributeError):
        pass
    raise VaultError() from None


def update_key(url, key):
    if not win32cred or not url:
        raise VaultError()
    try:
        if key:
            win32cred.CredWrite(dict(Type=win32cred.CRED_TYPE_GENERIC,
                                    TargetName=target(url), UserName='Groove',
                                    CredentialBlob=key,
                                    Persist=win32cred.CRED_PERSIST_LOCAL_MACHINE), 0)
        else:
            win32cred.CredDelete(target(url), win32cred.CRED_TYPE_GENERIC, 0)
    except pywintypes.error as exc:
        if key or exc.winerror != 1168:
            raise VaultError() from None
    except (ValueError, TypeError, OverflowError):
        raise VaultError() from None
