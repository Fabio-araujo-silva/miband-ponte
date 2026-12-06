"""ECDH na curva NIST B-163, do jeito que a Mi Band espera.

Porte de ``util/ECDH_B163.java`` do Gadgetbridge (AGPL-3.0), que por sua vez é
porte do tiny-ECDH-c (https://github.com/kokke/tiny-ECDH-c).

Formato das chaves (igual ao Java/C original):

- chave privada: 24 bytes aleatórios (inteiro little-endian)
- chave pública: 48 bytes = x (24 bytes LE) + y (24 bytes LE)
- segredo compartilhado: 48 bytes, mesmo formato de um ponto

Os elementos do corpo GF(2^163) são inteiros Python, em que o bit i é o
coeficiente de z^i. Somar é XOR; multiplicar é "shift + XOR" com redução
pelo polinômio da curva.
"""

from __future__ import annotations

CURVE_DEGREE = 163
PRIVATE_KEY_SIZE = 24
PUBLIC_KEY_SIZE = 2 * PRIVATE_KEY_SIZE

# Parâmetros da NIST B-163, montados a partir das palavras de 32 bits do Java
# (palavra 0 = menos significativa).


def _from_words(words: list[int]) -> int:
    value = 0
    for i, word in enumerate(words):
        value |= (word & 0xFFFFFFFF) << (32 * i)
    return value


POLYNOMIAL = _from_words([0x000000C9, 0, 0, 0, 0, 0x00000008])
COEFF_B = _from_words([0x4A3205FD, 0x512F7874, 0x1481EB10, 0xB8C953CA, 0x0A601907, 0x00000002])
BASE_X = _from_words([0xE8343E36, 0xD4994637, 0xA0991168, 0x86A2D57E, 0xF0EBA162, 0x00000003])
BASE_Y = _from_words([0x797324F1, 0xB11C5C0C, 0xA2CDD545, 0x71A0094F, 0xD51FBC6C, 0x00000000])
BASE_ORDER = _from_words([0xA4234C33, 0x77E70C12, 0x000292FE, 0, 0, 0x00000004])

# Ponto no infinito: o original representa como (0, 0).
_ZERO = (0, 0)


# ---------------------------------------------------------------------------
# Corpo GF(2^163)
# ---------------------------------------------------------------------------

def _degree(x: int) -> int:
    """Índice do bit mais alto + 1 (0 para zero), como ``bitvec_degree``."""
    return x.bit_length()


def _field_mul(x: int, y: int) -> int:
    """``z := x * y`` em GF(2^163), espelhando ``gf2field_mul``."""
    z = x if y & 1 else 0
    tmp = x
    for i in range(1, CURVE_DEGREE):
        tmp <<= 1
        if (tmp >> CURVE_DEGREE) & 1:
            tmp ^= POLYNOMIAL
        if (y >> i) & 1:
            z ^= tmp
    return z


def _field_inv(x: int) -> int:
    """``z := 1/x`` em GF(2^163) (Euclides estendido), como ``gf2field_inv``."""
    u, v = x, POLYNOMIAL
    g, z = 0, 1
    while u != 1:
        i = _degree(u) - _degree(v)
        if i < 0:
            u, v = v, u
            g, z = z, g
            i = -i
        u ^= v << i
        z ^= g << i
    return z


# ---------------------------------------------------------------------------
# Pontos da curva  y^2 + xy = x^3 + x^2 + b
# ---------------------------------------------------------------------------

def _point_double(p: tuple[int, int]) -> tuple[int, int]:
    x, y = p
    if x == 0:
        return _ZERO
    lam = _field_inv(x)
    lam = _field_mul(lam, y)
    lam ^= x
    y = _field_mul(x, x)
    x = _field_mul(lam, lam)
    lam ^= 1
    x ^= lam
    lam = _field_mul(lam, x)
    y ^= lam
    return (x, y)


def _point_add(p1: tuple[int, int], p2: tuple[int, int]) -> tuple[int, int]:
    if p2 == _ZERO:
        return p1
    if p1 == _ZERO:
        return p2
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2:
        return _point_double(p1) if y1 == y2 else _ZERO
    a = y1 ^ y2
    b = x1 ^ x2
    c = _field_mul(_field_inv(b), a)
    d = _field_mul(c, c) ^ c ^ b ^ 1
    x1 ^= d
    a = _field_mul(x1, c) ^ d
    y1 ^= a
    return (d, y1)


def _point_mul(p: tuple[int, int], exp: int) -> tuple[int, int]:
    """Double-and-add do bit mais alto para o mais baixo, como ``gf2point_mul``."""
    acc = _ZERO
    for i in range(_degree(exp) - 1, -1, -1):
        acc = _point_double(acc)
        if (exp >> i) & 1:
            acc = _point_add(acc, p)
    return acc


def _on_curve(p: tuple[int, int]) -> bool:
    x, y = p
    if p == _ZERO:
        return False
    a = _field_mul(x, x)
    b = _field_mul(a, x)
    a ^= b ^ COEFF_B
    b = _field_mul(y, y)
    a ^= b
    b = _field_mul(x, y)
    return a == b


# ---------------------------------------------------------------------------
# Conversão de bytes (24 bytes little-endian por coordenada)
# ---------------------------------------------------------------------------

def _int_from_bytes(data: bytes) -> int:
    return int.from_bytes(data, "little")


def _int_to_bytes(value: int) -> bytes:
    return value.to_bytes(PRIVATE_KEY_SIZE, "little")


def _point_from_bytes(data: bytes) -> tuple[int, int]:
    return (_int_from_bytes(data[:PRIVATE_KEY_SIZE]), _int_from_bytes(data[PRIVATE_KEY_SIZE:PUBLIC_KEY_SIZE]))


def _point_to_bytes(p: tuple[int, int]) -> bytes:
    return _int_to_bytes(p[0]) + _int_to_bytes(p[1])


def _clamp(private: int) -> int:
    """Zera os bits >= grau(ordem) - 1, para garantir 1 <= exp < n (igual ao original)."""
    nbits = _degree(BASE_ORDER)
    return private & ((1 << (nbits - 1)) - 1)


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def generate_public(private_key: bytes) -> bytes | None:
    """Chave pública (48 bytes) a partir de 24 bytes aleatórios.

    Devolve ``None`` se o número aleatório for pequeno demais (grau < 81),
    exatamente como ``ECDH_B163.ecdh_generate_public``.
    """
    if len(private_key) != PRIVATE_KEY_SIZE:
        raise ValueError(f"chave privada precisa ter {PRIVATE_KEY_SIZE} bytes")
    private = _int_from_bytes(private_key)
    if _degree(private) < CURVE_DEGREE // 2:
        return None
    return _point_to_bytes(_point_mul((BASE_X, BASE_Y), _clamp(private)))


def generate_shared(private_key: bytes, remote_public: bytes) -> bytes | None:
    """Segredo compartilhado (48 bytes); ``None`` se a pública remota for inválida."""
    if len(private_key) != PRIVATE_KEY_SIZE:
        raise ValueError(f"chave privada precisa ter {PRIVATE_KEY_SIZE} bytes")
    if len(remote_public) != PUBLIC_KEY_SIZE:
        raise ValueError(f"chave pública precisa ter {PUBLIC_KEY_SIZE} bytes")
    point = _point_from_bytes(remote_public)
    if point == _ZERO or not _on_curve(point):
        return None
    return _point_to_bytes(_point_mul(point, _clamp(_int_from_bytes(private_key))))
