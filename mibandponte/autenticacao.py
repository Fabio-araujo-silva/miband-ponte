"""Autenticação Zepp OS (endpoint ``0x0082``), sem nada de Bluetooth.

Porte da lógica de ``InitOperation2021.java`` do Gadgetbridge (AGPL-3.0).
Esta classe só calcula bytes: quem conecta e escreve é outra camada.

Conversa (tudo sem criptografia, no endpoint 0x0082)::

    PC  -> 04 02 00 02 + pública_PC(48)
    MB  -> 10 04 01 + aleatório(16) + pública_MB(48)
    PC  -> 05 + AES(aleatório, auth_key) + AES(aleatório, chave_sessão)
    MB  -> 10 05 01   (sucesso)   |   10 05 25   (auth key errada)

Depois do sucesso, ``seq_inicial`` e ``chave_sessao`` alimentam o
``chunks.Encoder``/``Decoder`` para os endpoints criptografados.
"""

from __future__ import annotations

import os
import struct

from . import ecdh_b163
from .cripto import aes_ecb_encrypt

ENDPOINT_AUTH = 0x0082

RESPOSTA = 0x10
SUCESSO = 0x01
FALHA_CHAVE = 0x25

CMD_ENVIAR_PUBLICA = bytes([0x04, 0x02, 0x00, 0x02])
CMD_ALEATORIO_DUPLO = 0x05


class ErroAutenticacao(Exception):
    """A pulseira recusou a auth key (ou respondeu algo inesperado)."""


def ler_auth_key(texto: str) -> bytes:
    """Converte a auth key em 16 bytes.

    Aceita hex com ou sem ``0x`` (32 dígitos), que é como o huami-token e o
    Gadgetbridge mostram a chave.
    """
    limpo = texto.strip().lower()
    if limpo.startswith("0x"):
        limpo = limpo[2:]
    if len(limpo) != 32:
        raise ValueError("a auth key precisa ter 32 dígitos hexadecimais (16 bytes)")
    return bytes.fromhex(limpo)


class Autenticacao:
    """Máquina de estados da autenticação. Uma instância por conexão."""

    def __init__(self, auth_key: bytes, privada: bytes | None = None):
        if len(auth_key) != 16:
            raise ValueError("a auth key precisa ter 16 bytes")
        self.auth_key = bytes(auth_key)
        self.privada, self.publica = self._par_de_chaves(privada)
        self.seq_inicial: int | None = None
        self.chave_sessao: bytes | None = None
        self.autenticado = False

    @staticmethod
    def _par_de_chaves(privada: bytes | None) -> tuple[bytes, bytes]:
        if privada is not None:
            publica = ecdh_b163.generate_public(privada)
            if publica is None:
                raise ValueError("chave privada fraca demais para a curva B-163")
            return privada, publica
        while True:  # o original simplesmente sorteia; aqui sorteamos de novo se vier fraca
            privada = os.urandom(ecdh_b163.PRIVATE_KEY_SIZE)
            publica = ecdh_b163.generate_public(privada)
            if publica is not None:
                return privada, publica

    def mensagem_inicial(self) -> bytes:
        """Primeira mensagem, com a nossa chave pública."""
        return CMD_ENVIAR_PUBLICA + self.publica

    def processar(self, resposta: bytes) -> bytes | None:
        """Trata uma resposta da pulseira no endpoint 0x0082.

        Devolve a próxima mensagem a enviar, ou ``None`` quando não há mais nada
        (sucesso). Levanta ``ErroAutenticacao`` se a pulseira recusar.
        """
        if len(resposta) >= 3 and resposta[0] == RESPOSTA and resposta[1] == 0x04 and resposta[2] == SUCESSO:
            return self._responder_desafio(resposta)
        if len(resposta) >= 3 and resposta[0] == RESPOSTA and resposta[1] == 0x05:
            if resposta[2] == SUCESSO:
                self.autenticado = True
                return None
            if resposta[2] == FALHA_CHAVE:
                raise ErroAutenticacao("a pulseira recusou a auth key (10 05 25)")
        raise ErroAutenticacao(f"resposta inesperada na autenticação: {resposta.hex()}")

    def _responder_desafio(self, resposta: bytes) -> bytes:
        if len(resposta) < 3 + 16 + 48:
            raise ErroAutenticacao(f"desafio curto demais: {resposta.hex()}")
        aleatorio = resposta[3:19]
        publica_remota = resposta[19:67]

        compartilhado = ecdh_b163.generate_shared(self.privada, publica_remota)
        if compartilhado is None:
            raise ErroAutenticacao("a chave pública da pulseira não está na curva")

        self.seq_inicial = struct.unpack_from("<I", compartilhado, 0)[0]
        self.chave_sessao = bytes(compartilhado[8 + i] ^ self.auth_key[i] for i in range(16))

        return (
            bytes([CMD_ALEATORIO_DUPLO])
            + aes_ecb_encrypt(aleatorio, self.auth_key)
            + aes_ecb_encrypt(aleatorio, self.chave_sessao)
        )
