"""Generate credentials locally. Only the public verifier is printed by default."""
import hashlib
import os
from pathlib import Path
import secrets

HOME = Path.home() / '.config' / 'shopsight'
DEVICE = HOME / 'device.key'


def credentials(create=False):
    if create:
        HOME.mkdir(exist_ok=True, parents=True, mode=0o700)
        try:
            fd = os.open(DEVICE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, 'w') as f:
                f.write(secrets.token_hex(32))
    seed = DEVICE.read_text().strip()
    if len(seed) != 64 or len(bytes.fromhex(seed)) != 32:
        raise ValueError('Invalid device file')
    return tuple(hashlib.sha256((role+seed).encode()).hexdigest()[:40]
                 for role in ('publish', 'view'))


def fingerprint(keys):
    return ''.join(hashlib.sha256(k.encode()).hexdigest()[:32] for k in keys)


if __name__ == '__main__':
    print('Public ShopSight pairing ID')
    print(fingerprint(credentials(create=True)))
