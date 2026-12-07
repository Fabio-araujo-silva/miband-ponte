"""O PC fazendo o papel do "side service" do celular para UM app da pulseira.

- responde o SHAKE do app (e também se anuncia, caso o app já esteja aberto)
- manda texto/JSON para o app
- recebe o que o app manda de volta (no app "Ponte": ``ok:<n>:<bytes>``)

Funciona sobre qualquer objeto com ``ouvir(funcao)`` e ``async enviar(endpoint, payload)``,
como o ``SessaoZeppOS`` (o que facilita testar sem Bluetooth).
"""

from __future__ import annotations

import asyncio
import json
import logging

from . import mensagens_app as msg

log = logging.getLogger("mibandponte")

APP_ID_PONTE = 1207262


class Ponte:
    def __init__(self, sessao, app_id: int = APP_ID_PONTE, porta_app: int = 20, ao_abrir=None):
        """``ao_abrir``: corrotina sem argumentos chamada logo depois de responder o SHAKE
        (ex.: reenviar a última mensagem, porque o app abriu do zero)."""
        self.sessao = sessao
        self.ao_abrir = ao_abrir
        self.app_id = app_id
        self.porta_app = porta_app
        self.app_aberto = asyncio.Event()
        self.respostas: asyncio.Queue[bytes] = asyncio.Queue()
        self._tarefas: set[asyncio.Task] = set()
        sessao.ouvir(self._ao_receber)

    # ------------------------------------------------------------------ recepção

    def _ao_receber(self, endpoint: int, payload: bytes) -> None:
        if endpoint != msg.ENDPOINT_APPS:
            return
        quadro = msg.ler(payload)
        if quadro is None or quadro.app_id != self.app_id:
            return
        if quadro.tipo == msg.TIPO_SHAKE:
            log.info("app %d abriu o canal (porta %d)", self.app_id, quadro.port1)
            self.porta_app = quadro.port1
            self.app_aberto.set()
            self._em_segundo_plano(self._responder_abertura(quadro))
        elif quadro.tipo == msg.TIPO_DATA:
            log.debug("app -> PC: %r", quadro.corpo)
            self.app_aberto.set()
            self.respostas.put_nowait(quadro.corpo)
        elif quadro.tipo == msg.TIPO_CLOSE:
            log.info("app %d fechou o canal", self.app_id)
            self.app_aberto.clear()

    async def _responder_abertura(self, quadro) -> None:
        # em sequência: o app só aceita DATA depois de receber o SHAKE de volta
        await self.sessao.enviar(msg.ENDPOINT_APPS, msg.responder_shake(quadro))
        if self.ao_abrir is not None:
            await self.ao_abrir()

    def _em_segundo_plano(self, corotina) -> None:
        tarefa = asyncio.get_running_loop().create_task(corotina)
        self._tarefas.add(tarefa)
        tarefa.add_done_callback(self._tarefas.discard)

    # ------------------------------------------------------------------ envio

    async def anunciar(self) -> None:
        """Manda um SHAKE de "celular" sem esperar o do app: se ele já estiver aberto, sabe que o PC chegou."""
        await self.sessao.enviar(
            msg.ENDPOINT_APPS,
            msg.montar(1, msg.TIPO_SHAKE, self.porta_app, msg.PORTA_CELULAR, self.app_id, 0),
        )

    async def enviar(self, corpo: bytes) -> None:
        await self.sessao.enviar(msg.ENDPOINT_APPS, msg.mensagem(self.app_id, self.porta_app, corpo))

    async def enviar_texto(self, texto: str, titulo: str | None = None) -> None:
        if titulo is None:
            await self.enviar(texto.encode("utf-8"))
        else:
            await self.enviar(json.dumps({"titulo": titulo, "texto": texto}, ensure_ascii=False).encode("utf-8"))

    async def esperar_app(self, timeout: float | None = None) -> bool:
        try:
            await asyncio.wait_for(self.app_aberto.wait(), timeout)
            return True
        except asyncio.TimeoutError:
            return False

    async def esperar_resposta(self, timeout: float = 10.0) -> bytes | None:
        try:
            return await asyncio.wait_for(self.respostas.get(), timeout)
        except asyncio.TimeoutError:
            return None
