"""Serviço com pulseira simulada: reconexão, reenvio ao abrir o app, auth key recusada e HTTP."""

import asyncio
import json

from mibandponte import mensagens_app as msg
from mibandponte.autenticacao import ErroAutenticacao
from mibandponte.conexao import ErroConexao
from mibandponte.servico import Servico, chamar

APP = 1207262


class PulseiraFalsa:
    """Sessão falsa; com app_aberto=True responde ok a cada DATA, como o app Ponte."""

    def __init__(self, app_aberto=True, erro=None):
        self.app_aberto = app_aberto
        self.erro = erro
        self.caiu = asyncio.Event()
        self.ouvintes = []
        self.recebidos = []

    async def conectar(self, tentativas=1):
        if self.erro:
            raise self.erro

    async def listar_servicos(self):
        return {}

    async def desconectar(self):
        pass

    def ouvir(self, f):
        self.ouvintes.append(f)

    def _manda(self, quadro):
        for f in self.ouvintes:
            f(msg.ENDPOINT_APPS, quadro)

    async def enviar(self, endpoint, payload):
        q = msg.ler(payload)
        if q.tipo == msg.TIPO_DATA:
            self.recebidos.append(q.corpo)
            if self.app_aberto:
                self._manda(msg.montar(1, msg.TIPO_DATA, 20, 1004, APP, 0, f"ok:{len(self.recebidos)}".encode()))

    def abrir_app(self):
        self.app_aberto = True
        self._manda(msg.montar(1, msg.TIPO_SHAKE, 20, 0, APP, 0, bytes([APP & 0xFF])))


async def _esperar(condicao, limite=2.0):
    for _ in range(int(limite / 0.01)):
        if condicao():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condição não aconteceu")


def test_entrega_guarda_e_reenvia_quando_o_app_abre(tmp_path):
    async def cenario():
        pulseira = PulseiraFalsa(app_aberto=False)
        s = Servico("x", b"k", arquivo_estado=tmp_path / "ultima.json", fabrica_sessao=lambda: pulseira,
                    timeout_resposta=0.3)
        tarefa = asyncio.create_task(s.manter_conectado())
        await _esperar(lambda: s.conectado)

        r = await s.mensagem("x^2", titulo="t", latex=True)
        assert r["entregue"] is False and "app fechado" in r["motivo"]
        assert json.loads((tmp_path / "ultima.json").read_text(encoding="utf-8"))["texto"] == "x²"

        pulseira.abrir_app()
        await _esperar(lambda: len(pulseira.recebidos) == 2)  # reenviou sozinho
        assert json.loads(pulseira.recebidos[-1]) == {"titulo": "t", "texto": "x²"}

        r = await s.mensagem("agora sim")
        assert r["entregue"] is True and r["resposta"] == "ok:3"  # ignorou o ok antigo do reenvio
        tarefa.cancel()
    asyncio.run(cenario())


def test_reconecta_quando_cai():
    async def cenario():
        sessoes = []

        def fabrica():
            sessoes.append(PulseiraFalsa())
            return sessoes[-1]

        s = Servico("x", b"k", fabrica_sessao=fabrica, espera_inicial=0.01)
        tarefa = asyncio.create_task(s.manter_conectado())
        await _esperar(lambda: s.conectado)
        sessoes[0].caiu.set()
        await _esperar(lambda: len(sessoes) == 2 and s.conectado)
        assert (await s.mensagem("oi"))["entregue"]
        tarefa.cancel()
    asyncio.run(cenario())


def test_tenta_de_novo_sem_conexao_mas_para_com_auth_key_recusada():
    async def cenario():
        erros = [ErroConexao("sumiu"), ErroAutenticacao("10 05 25")]
        s = Servico("x", b"k", fabrica_sessao=lambda: PulseiraFalsa(erro=erros.pop(0)), espera_inicial=0.01)
        await asyncio.wait_for(s.manter_conectado(), 2)  # termina sozinho
        assert "auth key" in s.erro and not erros
        r = await s.mensagem("guardada")
        assert r["entregue"] is False and "desconectada" in r["motivo"]
    asyncio.run(cenario())


def test_api_http(tmp_path):
    async def cenario():
        s = Servico("x", b"k", porta=49517, fabrica_sessao=lambda: PulseiraFalsa())
        await s.iniciar_http()
        tarefa = asyncio.create_task(s.manter_conectado())
        await _esperar(lambda: s.conectado)
        r = await asyncio.to_thread(chamar, "/mensagem", {"texto": "olá 🔥", "titulo": "PC"}, 49517)
        assert r["entregue"] is True
        estado = await asyncio.to_thread(chamar, "/estado", None, 49517)
        assert estado["conectado"] and estado["ultima"]["texto"] == "olá 🔥"
        assert (await asyncio.to_thread(chamar, "/nada", None, 49517))["erro"]
        tarefa.cancel()
    asyncio.run(cenario())


def test_cliente_devolve_none_sem_servico():
    assert chamar("/estado", porta=49518, timeout=2) is None
