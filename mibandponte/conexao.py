"""Sessão Bluetooth LE com a pulseira (Zepp OS), usando ``bleak``.

Junta as camadas: conecta, liga as notificações, autentica com a auth key e
depois troca mensagens por endpoint, já cortadas em pedaços e criptografadas
quando a pulseira pede.

Uso::

    async with SessaoZeppOS("DA:7B:...", auth_key) as mb:
        servicos = await mb.listar_servicos()
        await mb.enviar(0x00A0, payload)
        endpoint, dados = await mb.receber(0x00A0)
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict

from bleak import BleakClient, BleakScanner

from . import servicos as srv
from .autenticacao import ENDPOINT_AUTH, Autenticacao, ErroAutenticacao
from .chunks import Decoder, Encoder, ack

log = logging.getLogger("mibandponte")

# Características do serviço FEE0 (Huami) usadas pelo protocolo "chunked 2021".
UUID_ESCRITA = "00000016-0000-3512-2118-0009af100700"
UUID_LEITURA = "00000017-0000-3512-2118-0009af100700"


class ErroConexao(Exception):
    pass


class SessaoZeppOS:
    def __init__(self, endereco: str, auth_key: bytes, timeout: float = 20.0):
        self.endereco = endereco
        self.auth_key = auth_key
        self.timeout = timeout
        self.cliente: BleakClient | None = None
        self.encoder = Encoder(mtu=23)
        self.decoder = Decoder(cabecalho_estendido=True)
        self.criptografados: dict[int, bool] = {}
        self._filas: dict[int, asyncio.Queue] = defaultdict(asyncio.Queue)
        self._ouvintes: list = []
        self._com_resposta: dict[str, bool] = {}
        self._trava_escrita = asyncio.Lock()
        self.caiu = asyncio.Event()  # marcado quando a pulseira derruba a conexão
        self._saindo = False

    # ------------------------------------------------------------------ ciclo de vida

    async def __aenter__(self) -> "SessaoZeppOS":
        await self.conectar()
        return self

    async def __aexit__(self, *exc) -> None:
        await self.desconectar()

    async def conectar(self, tentativas: int = 4) -> None:
        """Conecta com novas tentativas: depois de uma desconexão a pulseira leva alguns
        segundos para voltar a se anunciar, e o Windows às vezes cancela a descoberta de serviços."""
        ultimo_erro: Exception | None = None
        for tentativa in range(1, tentativas + 1):
            try:
                await self._conectar_uma_vez()
                return
            except ErroAutenticacao:
                await self.desconectar()
                raise
            except (ErroConexao, asyncio.CancelledError, asyncio.TimeoutError, OSError) as e:
                ultimo_erro = e
                log.warning("tentativa %d/%d falhou: %s", tentativa, tentativas, e or type(e).__name__)
                await self.desconectar()
                await asyncio.sleep(3)
            except Exception as e:  # noqa: BLE001 - erros do WinRT variam muito
                ultimo_erro = e
                log.warning("tentativa %d/%d falhou: %r", tentativa, tentativas, e)
                await self.desconectar()
                await asyncio.sleep(3)
        raise ErroConexao(str(ultimo_erro) if ultimo_erro else "não conectou")

    async def _conectar_uma_vez(self) -> None:
        log.info("procurando %s...", self.endereco)
        dispositivo = await BleakScanner.find_device_by_address(self.endereco, timeout=self.timeout)
        if dispositivo is None:
            raise ErroConexao(
                "a pulseira não apareceu. Ela some enquanto está conectada ao celular: "
                "desligue o Bluetooth do celular e tente de novo."
            )
        self.caiu.clear()
        self._saindo = False
        self.cliente = BleakClient(dispositivo, timeout=self.timeout, disconnected_callback=self._ao_cair)
        await self.cliente.connect()
        log.info("conectado (MTU %s)", self.cliente.mtu_size)

        car_escrita = self.cliente.services.get_characteristic(UUID_ESCRITA)
        car_leitura = self.cliente.services.get_characteristic(UUID_LEITURA)
        if car_escrita is None or car_leitura is None:
            raise ErroConexao("a pulseira não tem as características 0x0016/0x0017 (não é Zepp OS?)")
        # escreve "com resposta" quando a característica aceita (igual ao padrão do Android)
        for car in (car_escrita, car_leitura):
            self._com_resposta[car.uuid] = "write" in car.properties
        log.debug("0x0016 %s | 0x0017 %s", car_escrita.properties, car_leitura.properties)

        await self.cliente.start_notify(UUID_LEITURA, self._ao_notificar_leitura)
        if "notify" in car_escrita.properties:
            await self.cliente.start_notify(UUID_ESCRITA, self._ao_notificar_escrita)

        self.encoder = Encoder(mtu=23)  # o Gadgetbridge começa em 23 e só sobe depois de autenticar
        self.decoder = Decoder(cabecalho_estendido=True)
        await self._autenticar()
        self.encoder.mtu = max(23, self.cliente.mtu_size or 23)
        log.info("autenticado; usando MTU %s", self.encoder.mtu)

    async def desconectar(self) -> None:
        self._saindo = True
        if self.cliente is not None:
            try:
                if self.cliente.is_connected:
                    await self.cliente.disconnect()
            except Exception as e:  # noqa: BLE001
                log.debug("erro ao desconectar: %r", e)
        self.cliente = None

    def _ao_cair(self, _cliente) -> None:
        if not self._saindo:
            log.info("a conexão com a pulseira caiu")
        self.caiu.set()

    @property
    def conectada(self) -> bool:
        return self.cliente is not None and self.cliente.is_connected and not self.caiu.is_set()

    # ------------------------------------------------------------------ recepção

    def _ao_notificar_leitura(self, _car, dados: bytearray) -> None:
        dados = bytes(dados)
        if not dados or dados[0] != 0x03:
            log.debug("<- 0x0017 (não é pedaço): %s", dados.hex())
            return
        try:
            pede_ack, mensagem = self.decoder.decodificar(dados)
        except Exception:  # noqa: BLE001 - um pedaço ruim não pode derrubar a sessão
            log.exception("falha ao decodificar pedaço %s", dados.hex())
            self.decoder.reiniciar()
            return
        if pede_ack:
            asyncio.get_running_loop().create_task(
                self._escrever(UUID_LEITURA, ack(self.decoder.ultimo_handle, self.decoder.ultimo_contador))
            )
        if mensagem is not None:
            endpoint, payload = mensagem
            log.debug("<- endpoint 0x%04x: %s", endpoint, payload.hex())
            for ouvinte in self._ouvintes:
                ouvinte(endpoint, payload)
            self._filas[endpoint].put_nowait(payload)

    def _ao_notificar_escrita(self, _car, dados: bytearray) -> None:
        log.debug("<- 0x0016 (ack da pulseira): %s", bytes(dados).hex())

    def ouvir(self, funcao) -> None:
        """Registra ``funcao(endpoint, payload)`` para toda mensagem que chegar."""
        self._ouvintes.append(funcao)

    async def receber(self, endpoint: int, timeout: float | None = None) -> bytes:
        return await asyncio.wait_for(self._filas[endpoint].get(), timeout or self.timeout)

    # ------------------------------------------------------------------ envio

    async def _escrever(self, uuid: str, dados: bytes) -> None:
        async with self._trava_escrita:
            com_resposta = self._com_resposta.get(uuid, False)
            await self.cliente.write_gatt_char(uuid, dados, response=com_resposta)

    async def enviar(self, endpoint: int, payload: bytes, criptografar: bool | None = None) -> None:
        """Manda ``payload`` para o endpoint, criptografando se a pulseira disse que precisa."""
        if criptografar is None:
            criptografar = self.criptografados.get(endpoint, False)
        log.debug("-> endpoint 0x%04x%s: %s", endpoint, " (AES)" if criptografar else "", payload.hex())
        for pedaco in self.encoder.codificar(endpoint, payload, criptografar):
            await self._escrever(UUID_ESCRITA, pedaco)

    # ------------------------------------------------------------------ autenticação e serviços

    async def _autenticar(self) -> None:
        auth = Autenticacao(self.auth_key)
        await self.enviar(ENDPOINT_AUTH, auth.mensagem_inicial(), criptografar=False)
        while not auth.autenticado:
            resposta = await self.receber(ENDPOINT_AUTH)
            proxima = auth.processar(resposta)  # levanta ErroAutenticacao se a chave for recusada
            if proxima is not None:
                await self.enviar(ENDPOINT_AUTH, proxima, criptografar=False)
        self.encoder.definir_criptografia(auth.seq_inicial, auth.chave_sessao)
        self.decoder.definir_criptografia(auth.chave_sessao)

    async def listar_servicos(self) -> dict[int, bool | None]:
        """Pede a lista de endpoints e guarda quais são criptografados."""
        await self.enviar(srv.ENDPOINT_SERVICOS, srv.pedir_lista(), criptografar=False)
        lista = srv.ler_lista(await self.receber(srv.ENDPOINT_SERVICOS))
        self.criptografados = {ep: bool(c) for ep, c in lista.items()}
        return lista


__all__ = ["SessaoZeppOS", "ErroConexao", "ErroAutenticacao", "UUID_ESCRITA", "UUID_LEITURA"]
