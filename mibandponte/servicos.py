"""Lista de serviços (endpoints) que a pulseira oferece, no endpoint ``0x0000``.

Porte de ``ZeppOsServicesService.java`` do Gadgetbridge (AGPL-3.0).

Depois da autenticação, o PC manda ``03`` e a pulseira responde::

    04 + quantidade(u16 LE) + quantidade × [endpoint(u16 LE) + criptografado(u8)]

O byte "criptografado" diz se as mensagens daquele endpoint vão com AES.
"""

from __future__ import annotations

import struct

ENDPOINT_SERVICOS = 0x0000
CMD_PEDIR_LISTA = 0x03
CMD_LISTA = 0x04

# Nomes conhecidos (do Gadgetbridge), só para deixar a saída legível.
NOMES = {
    0x0000: "servicos",
    0x0082: "autenticacao",
    0x00A0: "apps",
}


def pedir_lista() -> bytes:
    return bytes([CMD_PEDIR_LISTA])


def ler_lista(payload: bytes) -> dict[int, bool | None]:
    """``{endpoint: criptografado}``; ``None`` quando o byte não é 0 nem 1 (o original ignora)."""
    if not payload or payload[0] != CMD_LISTA:
        raise ValueError(f"não é uma lista de serviços: {payload[:8].hex()}")
    (quantidade,) = struct.unpack_from("<H", payload, 1)
    servicos: dict[int, bool | None] = {}
    pos = 3
    for _ in range(quantidade):
        endpoint, cripto = struct.unpack_from("<HB", payload, pos)
        pos += 3
        servicos[endpoint] = {0: False, 1: True}.get(cripto)
    return servicos
