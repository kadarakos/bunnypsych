"""Encrypted vault primitives: scrypt derivation + AES-256-GCM."""

from __future__ import annotations

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"BPV1"
SALT_LEN = 16
NONCE_LEN = 12
KEY_LEN = 32
TAG_LEN = 16
SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 1
MIN_PASSPHRASE_LENGTH = 8


class VaultCryptoError(Exception):
    """Base error for vault cryptography failures."""


class WrongPassphrase(VaultCryptoError):
    """The supplied passphrase could not decrypt the vault."""


class CorruptVault(VaultCryptoError):
    """The vault file is not a valid BunnyPsych vault."""


def validate_new_passphrase(passphrase: str) -> None:
    if len(passphrase) < MIN_PASSPHRASE_LENGTH:
        raise ValueError(f"Passphrase must be at least {MIN_PASSPHRASE_LENGTH} characters long.")


def derive_key(passphrase: str, salt: bytes) -> bytes:
    if not passphrase:
        raise ValueError("Passphrase must not be empty.")
    if len(salt) != SALT_LEN:
        raise ValueError("Invalid salt length.")
    kdf = Scrypt(salt=salt, length=KEY_LEN, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P)
    return kdf.derive(passphrase.encode("utf-8"))


def new_key(passphrase: str) -> tuple[bytes, bytes]:
    """Return a fresh key and salt for a new passphrase."""
    validate_new_passphrase(passphrase)
    salt = os.urandom(SALT_LEN)
    return derive_key(passphrase, salt), salt


def seal(plaintext: bytes, key: bytes, salt: bytes) -> bytes:
    if len(key) != KEY_LEN:
        raise ValueError("Invalid key length.")
    if len(salt) != SALT_LEN:
        raise ValueError("Invalid salt length.")
    nonce = os.urandom(NONCE_LEN)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, MAGIC)
    return MAGIC + salt + nonce + ciphertext


def _split(blob: bytes) -> tuple[bytes, bytes, bytes]:
    minimum = len(MAGIC) + SALT_LEN + NONCE_LEN + TAG_LEN
    if len(blob) < minimum or not blob.startswith(MAGIC):
        raise CorruptVault("This file is not a BunnyPsych vault.")
    salt = blob[len(MAGIC) : len(MAGIC) + SALT_LEN]
    nonce = blob[len(MAGIC) + SALT_LEN : len(MAGIC) + SALT_LEN + NONCE_LEN]
    ciphertext = blob[len(MAGIC) + SALT_LEN + NONCE_LEN :]
    return salt, nonce, ciphertext


def open_blob(blob: bytes, passphrase: str) -> tuple[bytes, bytes, bytes]:
    """Decrypt a vault, returning plaintext, key, and salt."""
    salt, nonce, ciphertext = _split(blob)
    key = derive_key(passphrase, salt)
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, MAGIC)
    except InvalidTag as exc:
        raise WrongPassphrase("Wrong passphrase, or the vault has been tampered with.") from exc
    return plaintext, key, salt


def open_with_key(blob: bytes, key: bytes) -> bytes:
    """Decrypt with an already-derived key (used for verification and tests)."""
    salt, nonce, ciphertext = _split(blob)
    if len(key) != KEY_LEN:
        raise ValueError("Invalid key length.")
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, MAGIC)
    except InvalidTag as exc:
        raise WrongPassphrase("Vault authentication failed.") from exc
