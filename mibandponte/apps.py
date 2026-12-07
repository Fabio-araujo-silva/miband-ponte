"""Gerência de apps da pulseira (endpoint ``0x00a0``, primeiro byte ``0x02``).

Porte de ``ZeppOsAppsService.java`` do Gadgetbridge (AGPL-3.0).

O endpoint 0x00a0 é dividido pelo primeiro byte do payload:

- ``0x01``: mensagens dos apps JS (ver ``mensagens_app``)
- ``0x02``: gerência de apps (este módulo)
- ``0x03``: captura de tela
"""

from __future__ import annotations

from dataclasses import dataclass

from .mensagens_app import ENDPOINT_APPS

CMD_APPS = 0x02
SAIDA = 0x01
ENTRADA = 0x00

SUB_LISTA = 0x01
SUB_APAGAR = 0x03
SUB_NIVEL_API = 0x05

__all__ = ["ENDPOINT_APPS", "AppInstalado", "pedir_lista", "pedir_nivel_api", "ler_resposta"]


@dataclass(frozen=True)
class AppInstalado:
    app_id: int
    versao: str


def _comando(sub: int) -> bytes:
    # o original aloca 16 bytes e preenche só o começo
    return bytes([CMD_APPS, SAIDA, sub, 0x00]) + bytes(12)


def pedir_lista() -> bytes:
    return _comando(SUB_LISTA)


def pedir_nivel_api() -> bytes:
    return bytes([CMD_APPS, SAIDA, SUB_NIVEL_API]) + bytes(13)


def ler_resposta(payload: bytes):
    """Interpreta uma resposta de gerência de apps.

    Devolve ``("lista", [AppInstalado, ...])``, ``("nivel_api", int)`` (ex.: 100 = 1.0)
    ou ``("outro", sub)``. ``None`` se o payload não for de gerência de apps.
    """
    if len(payload) < 3 or payload[0] != CMD_APPS or payload[1] != ENTRADA:
        return None
    sub = payload[2]
    if sub == SUB_LISTA:
        texto = payload[16:].split(b"\x00", 1)[0].decode("utf-8", "replace")
        apps = []
        for item in texto.split(";"):
            if not item:
                continue
            app_id, _, versao = item.partition("-")
            apps.append(AppInstalado(int(app_id, 16), versao))
        return ("lista", apps)
    if sub == SUB_NIVEL_API:
        return ("nivel_api", payload[17] if len(payload) > 17 else None)
    return ("outro", sub)
