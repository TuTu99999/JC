from secrets import token_bytes

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_BYTES = 12


def encrypt(key: bytes, plaintext: bytes, context: bytes) -> bytes:
    nonce = token_bytes(NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, context)


def decrypt(key: bytes, ciphertext: bytes, context: bytes) -> bytes:
    nonce = ciphertext[:NONCE_BYTES]
    return AESGCM(key).decrypt(nonce, ciphertext[NONCE_BYTES:], context)
