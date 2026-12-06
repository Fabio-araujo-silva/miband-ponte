"""Mensagens entre o PC e um app da pulseira (endpoint ``0x00a0``).

Porte de ``ZeppOsJsMessage.java`` do PR #7290 do Gadgetbridge (AGPL-3.0),
conferido com ``shared/message.js`` do ha-zepp (o lado da pulseira).

Cabeçalho de 16 bytes, little-endian, seguido do corpo livre do app::

    flag(1)=0x01  version(1)  type(2)  port1(2)  port2(2)  appId(4)  extra(4)  + corpo

O app na pulseira abre o canal com ``hmBle.createConnect`` e manda um SHAKE
(type 1). O lado "celular" (nós) responde um SHAKE com ``port2 = 1004``; daí
em diante os dois trocam DATA (type 4).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

ENDPOINT_APPS = 0x00A0

FLAG_APP = 0x01  # o Gadgetbridge chama este mesmo byte de CMD_JS
TAMANHO_CABECALHO = 16
PORTA_CELULAR = 1004

TIPO_SHAKE = 1
TIPO_CLOSE = 2
TIPO_HEART = 3
TIPO_DATA = 4
TIPO_DATA_COM_FERRAMENTA = 5
TIPO_LOG = 6

_FORMATO = "<BBHHHII"


@dataclass(frozen=True)
class Quadro:
    version: int
    tipo: int
    port1: int  # porta do app na pulseira
    port2: int  # porta do lado "celular"
    app_id: int
    extra: int
    corpo: bytes


def ler(payload: bytes) -> Quadro | None:
    """Lê um payload do endpoint 0x00a0; ``None`` se não for mensagem de app."""
    if len(payload) < TAMANHO_CABECALHO or payload[0] != FLAG_APP:
        return None
    _, version, tipo, port1, port2, app_id, extra = struct.unpack_from(_FORMATO, payload, 0)
    return Quadro(version, tipo, port1, port2, app_id, extra, bytes(payload[TAMANHO_CABECALHO:]))


def montar(version: int, tipo: int, port1: int, port2: int, app_id: int, extra: int, corpo: bytes = b"") -> bytes:
    return struct.pack(_FORMATO, FLAG_APP, version, tipo, port1, port2, app_id & 0xFFFFFFFF, extra) + bytes(corpo)


def responder_shake(shake: Quadro) -> bytes:
    """Resposta ao SHAKE do app: mesma versão, porta e appId, com a nossa porta 1004."""
    if shake.tipo != TIPO_SHAKE:
        raise ValueError("só dá para responder um SHAKE")
    return montar(shake.version, TIPO_SHAKE, shake.port1, PORTA_CELULAR, shake.app_id, shake.extra)


def mensagem(app_id: int, porta_app: int, corpo: bytes) -> bytes:
    """DATA do PC para o app da pulseira."""
    return montar(1, TIPO_DATA, porta_app, PORTA_CELULAR, app_id, 0, corpo)
