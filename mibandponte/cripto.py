"""Primitivas de criptografia usadas pelo protocolo, iguais às do ``CryptoUtils.java``.

A Mi Band usa AES-128 em modo ECB **sem padding** (os dados já chegam com
tamanho múltiplo de 16) e CRC32 padrão (o mesmo do ``zlib``/``java.util.zip``).
"""

from __future__ import annotations

import zlib

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def _cifra(chave: bytes) -> Cipher:
    if len(chave) != 16:
        raise ValueError("a chave AES precisa ter 16 bytes")
    return Cipher(algorithms.AES(chave), modes.ECB())


def aes_ecb_encrypt(dados: bytes, chave: bytes) -> bytes:
    if len(dados) % 16:
        raise ValueError("AES-ECB sem padding: o tamanho precisa ser múltiplo de 16")
    enc = _cifra(chave).encryptor()
    return enc.update(dados) + enc.finalize()


def aes_ecb_decrypt(dados: bytes, chave: bytes) -> bytes:
    if len(dados) % 16:
        raise ValueError("AES-ECB sem padding: o tamanho precisa ser múltiplo de 16")
    dec = _cifra(chave).decryptor()
    return dec.update(dados) + dec.finalize()


def crc32(dados: bytes) -> int:
    """CRC32 como inteiro sem sinal (o Java guarda com sinal, mas os bytes são os mesmos)."""
    return zlib.crc32(dados) & 0xFFFFFFFF
