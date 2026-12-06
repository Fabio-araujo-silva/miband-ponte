"""Divisão em pedaços ("chunked 2021") do protocolo Zepp OS.

Porte de ``Huami2021ChunkedEncoder.java`` e ``Huami2021ChunkedDecoder.java``
do Gadgetbridge (AGPL-3.0).

Toda mensagem para um endpoint vira um ou mais pedaços escritos na
característica ``0x0016``. Na Mi Band 7 (Zepp OS) o cabeçalho é sempre o
"estendido"::

    [0x03][flags][0x00][handle][count] + (só no 1º: [tamanho u32 LE][endpoint u16 LE]) + dados

flags: 0x01 primeiro · 0x02 último · 0x04 pede ack · 0x08 criptografado.

Quando criptografado, os dados viram::

    AES-ECB(chave_sessao XOR handle,
            dados + seq(u32 LE) + CRC32(dados + seq)(u32 LE) + zeros até múltiplo de 16)

e o campo "tamanho" do 1º pedaço continua sendo o tamanho **original**.
"""

from __future__ import annotations

import struct

from .cripto import aes_ecb_decrypt, aes_ecb_encrypt, crc32

FLAG_PRIMEIRO = 0x01
FLAG_ULTIMO = 0x02
FLAG_PEDE_ACK = 0x04
FLAG_CRIPTOGRAFADO = 0x08

MARCA_PEDACO = 0x03


def max_escrita(mtu: int) -> int:
    """Bytes úteis por escrita BLE, igual ao ``calcMaxWriteChunk`` do Gadgetbridge."""
    return min(512, max(23, mtu) - 3)


def _tamanho_criptografado(tamanho: int) -> int:
    total = tamanho + 8  # + seq (4) + crc (4)
    resto = total % 16
    return total + (16 - resto) if resto else total


class Encoder:
    """Monta os pedaços de saída. Guarda o estado (handle, sequência) entre envios."""

    def __init__(self, mtu: int = 23):
        self.mtu = mtu
        self.handle = 0
        self.seq_criptografia = 0
        self.chave_sessao: bytes | None = None

    def definir_criptografia(self, seq_inicial: int, chave_sessao: bytes) -> None:
        self.seq_criptografia = seq_inicial & 0xFFFFFFFF
        self.chave_sessao = bytes(chave_sessao)

    def reiniciar(self) -> None:
        self.handle = 0
        self.seq_criptografia = 0

    def _criptografar(self, dados: bytes) -> bytes:
        chave_msg = bytes(k ^ self.handle for k in self.chave_sessao)
        texto = dados + struct.pack("<I", self.seq_criptografia)
        self.seq_criptografia = (self.seq_criptografia + 1) & 0xFFFFFFFF
        texto += struct.pack("<I", crc32(texto))
        texto += b"\x00" * (_tamanho_criptografado(len(dados)) - len(texto))
        return aes_ecb_encrypt(texto, chave_msg)

    def codificar(self, endpoint: int, dados: bytes, criptografar: bool = False) -> list[bytes]:
        """Devolve a lista de pedaços (cada um é uma escrita BLE) para ``dados`` no ``endpoint``."""
        if criptografar and self.chave_sessao is None:
            raise RuntimeError("não dá para criptografar sem a chave de sessão (autentique antes)")

        self.handle = (self.handle + 1) & 0xFF
        envio = self._criptografar(dados) if criptografar else bytes(dados)

        pedacos = []
        restante = len(envio)
        cabecalho = 11  # estendido: 5 + tamanho(4) + endpoint(2)
        contador = 0
        while restante > 0:
            maximo = max_escrita(self.mtu) - cabecalho
            copiar = min(restante, maximo)

            flags = FLAG_CRIPTOGRAFADO if criptografar else 0
            if contador == 0:
                flags |= FLAG_PRIMEIRO
            if restante <= maximo:
                flags |= FLAG_ULTIMO | FLAG_PEDE_ACK

            pedaco = bytes([MARCA_PEDACO, flags, 0x00, self.handle, contador & 0xFF])
            if contador == 0:
                pedaco += struct.pack("<IH", len(dados), endpoint & 0xFFFF)
            inicio = len(envio) - restante
            pedaco += envio[inicio:inicio + copiar]
            pedacos.append(pedaco)

            restante -= copiar
            cabecalho = 5
            contador += 1
        return pedacos


def ack(handle: int, contador: int) -> bytes:
    """Confirmação de recebimento, escrita na característica ``0x0017``."""
    return bytes([0x04, 0x00, handle & 0xFF, 0x01, contador & 0xFF])


class Decoder:
    """Remonta os pedaços que chegam por notificação na característica ``0x0017``.

    ``decodificar`` devolve ``(pede_ack, mensagem)``, em que ``mensagem`` é
    ``(endpoint, dados)`` quando o último pedaço chega, ou ``None``.
    Depois de cada pedaço, ``ultimo_handle``/``ultimo_contador`` dizem o que confirmar.
    """

    def __init__(self, cabecalho_estendido: bool = True):
        self.cabecalho_estendido = cabecalho_estendido
        self.chave_sessao: bytes | None = None
        self.ultimo_handle = 0
        self.ultimo_contador = 0
        self.reiniciar()

    def definir_criptografia(self, chave_sessao: bytes) -> None:
        self.chave_sessao = bytes(chave_sessao)

    def reiniciar(self) -> None:
        self._handle_atual: int | None = None
        self._endpoint = 0
        self._tamanho = 0
        self._buffer = bytearray()

    def decodificar(self, dados: bytes) -> tuple[bool, tuple[int, bytes] | None]:
        if not dados or dados[0] != MARCA_PEDACO:
            return False, None
        i = 1
        flags = dados[i]
        i += 1
        criptografado = bool(flags & FLAG_CRIPTOGRAFADO)
        primeiro = bool(flags & FLAG_PRIMEIRO)
        ultimo = bool(flags & FLAG_ULTIMO)
        pede_ack = bool(flags & FLAG_PEDE_ACK)
        if self.cabecalho_estendido:
            i += 1
        handle = dados[i]
        i += 1
        if self._handle_atual is not None and self._handle_atual != handle:
            return False, None  # pedaço de outra mensagem: o original ignora
        self.ultimo_handle = handle
        self.ultimo_contador = dados[i]
        i += 1

        if primeiro:
            self._tamanho, self._endpoint = struct.unpack_from("<IH", dados, i)
            i += 6
            self._buffer = bytearray()
            self._handle_atual = handle
        self._buffer += dados[i:]

        if not ultimo:
            return pede_ack, None

        mensagem = bytes(self._buffer)
        if criptografado:
            if self.chave_sessao is None:
                self.reiniciar()
                return False, None
            chave_msg = bytes(k ^ handle for k in self.chave_sessao)
            mensagem = aes_ecb_decrypt(mensagem, chave_msg)[:self._tamanho]
        endpoint = self._endpoint
        self.reiniciar()
        return pede_ack, (endpoint, mensagem)
