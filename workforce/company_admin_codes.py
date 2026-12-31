from base64 import b64decode
from binascii import Error
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


_CODE_LENGTH = 86
_PUBLIC_KEY = Path(__file__).with_name('company_admin_public_key.hex')


def company_admin_message(company):
    return f'WorkForce company admin access v1: {company}'.encode('ascii')


def verify_company_code(company, code):
    if len(code) != _CODE_LENGTH or not code.isascii():
        return False
    try:
        signature = b64decode(code + '==', altchars=b'-_', validate=True)
        public_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(_PUBLIC_KEY.read_text(encoding='ascii')))
        public_key.verify(signature, company_admin_message(company))
    except (Error, InvalidSignature, ValueError):
        return False
    return True
