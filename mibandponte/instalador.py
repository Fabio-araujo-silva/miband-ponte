"""Instala um app na pulseira direto do PC, sem celular.

Porte do ``ZeppOsFirmwareUpdateOperation.java`` do Gadgetbridge (AGPL-3.0), que usa
o mesmo caminho de atualização de firmware, só que com tipo "app" (8).

Conversa nas características ``0x1531`` (controle, com notificação) e ``0x1532`` (dados)::

    PC -> d0                         MB -> 10 d0 01 ?? tamanho_pedaço(u16 LE)
    PC -> d2 08 tamanho crc32 tamanho_pedaço 00 ff
                                     MB -> 10 d2 01
    PC -> d3 01                      MB -> 10 d3 01
    PC -> (um pedaço de dados em escritas de até MTU-3 bytes na 0x1532)
                                     MB -> 10 d4 offset(u32 LE)   (pede o próximo pedaço)
    ... até o offset chegar no tamanho ...
    PC -> d5                         MB -> 10 d5 01
    PC -> d6                         MB -> 10 d6 01   (instalado)

Erros conhecidos: ``10 d2 22`` bateria baixa, ``10 d3 47`` sem espaço.
"""

from __future__ import annotations

import asyncio
import logging
import struct

from .chunks import max_escrita
from .pacote_app import PacoteApp

log = logging.getLogger("mibandponte")

UUID_CONTROLE = "00001531-0000-3512-2118-0009af100700"
UUID_DADOS = "00001532-0000-3512-2118-0009af100700"

RESPOSTA = 0x10
SUCESSO = 0x01

CMD_PEDIR_PARAMETROS = 0xD0
CMD_INFO = 0xD2
CMD_INICIAR = 0xD3
RESP_PROGRESSO = 0xD4
CMD_COMPLETAR = 0xD5
CMD_FINALIZAR = 0xD6

TIPO_APP = 0x08

ERROS = {
    (CMD_INFO, 0x22): "bateria baixa demais para instalar",
    (CMD_INICIAR, 0x47): "sem espaço livre na pulseira",
}


class ErroInstalacao(Exception):
    pass


# ---------------------------------------------------------------------------- bytes (sem Bluetooth)

def comando_info(tamanho: int, crc: int, tamanho_pedaco: int, tipo: int = TIPO_APP) -> bytes:
    """Igual ao ``buildFirmwareInfoCommand``: 0 = instalar em primeiro plano, 0xff = desconhecido."""
    return struct.pack("<BBIIHBB", CMD_INFO, tipo, tamanho, crc & 0xFFFFFFFF, tamanho_pedaco, 0x00, 0xFF)


def ler_tamanho_pedaco(resposta: bytes) -> int:
    _verificar(resposta, CMD_PEDIR_PARAMETROS)
    return resposta[4] | (resposta[5] << 8)


def ler_progresso(resposta: bytes) -> int | None:
    """Offset pedido pela pulseira, ou ``None`` se não for uma resposta de progresso."""
    if len(resposta) >= 6 and resposta[0] == RESPOSTA and resposta[1] == RESP_PROGRESSO:
        return struct.unpack_from("<I", resposta, 2)[0]
    return None


def _verificar(resposta: bytes, comando: int) -> None:
    if len(resposta) >= 3 and resposta[0] == RESPOSTA and resposta[1] == comando and resposta[2] == SUCESSO:
        return
    if len(resposta) >= 3 and resposta[0] == RESPOSTA and (resposta[1], resposta[2]) in ERROS:
        raise ErroInstalacao(ERROS[(resposta[1], resposta[2])])
    raise ErroInstalacao(f"resposta inesperada para 0x{comando:02x}: {resposta.hex()}")


def fatiar(dados: bytes, offset: int, tamanho_pedaco: int, mtu: int) -> list[bytes]:
    """Escritas BLE de um pedaço, como o ``sendFirmwareDataChunk``."""
    pedaco = dados[offset:offset + tamanho_pedaco]
    passo = max_escrita(mtu)
    return [pedaco[i:i + passo] for i in range(0, len(pedaco), passo)]


# ---------------------------------------------------------------------------- Bluetooth

async def instalar(sessao, pacote: PacoteApp, progresso=None, timeout: float = 30.0) -> None:
    """Envia ``pacote`` para a pulseira já conectada e autenticada em ``sessao``.

    ``progresso(enviados, total)`` é chamado a cada pedaço confirmado.
    """
    from .conexao import UUID_LEITURA  # evita import circular

    cliente = sessao.cliente
    dados = pacote.device_zip
    total = len(dados)
    respostas: asyncio.Queue[bytes] = asyncio.Queue()

    controle = cliente.services.get_characteristic(UUID_CONTROLE)
    dados_car = cliente.services.get_characteristic(UUID_DADOS)
    if controle is None or dados_car is None:
        raise ErroInstalacao("a pulseira não expôs as características 0x1531/0x1532")
    controle_com_resposta = "write" in controle.properties
    dados_com_resposta = "write-without-response" not in dados_car.properties

    async def escrever_controle(b: bytes) -> None:
        log.debug("-> 0x1531: %s", b.hex())
        await cliente.write_gatt_char(UUID_CONTROLE, b, response=controle_com_resposta)

    async def esperar() -> bytes:
        r = await asyncio.wait_for(respostas.get(), timeout)
        log.debug("<- 0x1531: %s", r.hex())
        return r

    # O Gadgetbridge desliga as notificações do protocolo em pedaços durante a instalação.
    await cliente.stop_notify(UUID_LEITURA)
    await cliente.start_notify(UUID_CONTROLE, lambda _c, d: respostas.put_nowait(bytes(d)))
    try:
        await escrever_controle(bytes([CMD_PEDIR_PARAMETROS]))
        tamanho_pedaco = ler_tamanho_pedaco(await esperar())
        log.info("pulseira aceita pedaços de %d bytes; enviando %s %s (%d bytes)",
                 tamanho_pedaco, pacote.nome, pacote.versao, total)

        await escrever_controle(comando_info(total, pacote.crc32, tamanho_pedaco))
        _verificar(await esperar(), CMD_INFO)

        await escrever_controle(bytes([CMD_INICIAR, 0x01]))
        _verificar(await esperar(), CMD_INICIAR)

        offset = 0
        while True:
            if offset >= total:
                await escrever_controle(bytes([CMD_COMPLETAR]))
                _verificar(await esperar(), CMD_COMPLETAR)
                await escrever_controle(bytes([CMD_FINALIZAR]))
                _verificar(await esperar(), CMD_FINALIZAR)
                break
            for escrita in fatiar(dados, offset, tamanho_pedaco, sessao.encoder.mtu):
                await cliente.write_gatt_char(UUID_DADOS, escrita, response=dados_com_resposta)
            resposta = await esperar()
            novo_offset = ler_progresso(resposta)
            if novo_offset is None:
                _verificar(resposta, RESP_PROGRESSO)  # levanta com a resposta inesperada
            offset = novo_offset
            if progresso:
                progresso(min(offset, total), total)
    finally:
        try:
            await cliente.stop_notify(UUID_CONTROLE)
        finally:
            await cliente.start_notify(UUID_LEITURA, sessao._ao_notificar_leitura)
