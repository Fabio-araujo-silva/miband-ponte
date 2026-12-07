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

        antes = len(pulseira.recebidos)
        pulseira.abrir_app()
        await _esperar(lambda: len(pulseira.recebidos) == antes + 2)  # configurações + reenvio
        assert "config" in json.loads(pulseira.recebidos[-2])
        assert json.loads(pulseira.recebidos[-1]) == {"titulo": "t", "texto": "x²"}

        r = await s.mensagem("agora sim")
        assert r["entregue"] is True and r["resposta"] == f"ok:{antes + 3}"  # ignorou os oks antigos
        assert [h["texto"] for h in s.estado()["historico"]] == ["agora sim", "x²"]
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


def test_configuracoes_validadas_salvas_e_aplicadas(tmp_path):
    async def cenario():
        pulseira = PulseiraFalsa()
        mudancas = []
        s = Servico("x", b"k", fabrica_sessao=lambda: pulseira, arquivo_config=tmp_path / "config.json",
                    ao_mudar_inicializacao=mudancas.append)
        s.ligar()
        await _esperar(lambda: s.conectado)
        r = await s.mudar_config({"pulseira": {"nunca_apagar": True, "brilho": 500, "inventada": 1},
                                  "iniciar_com_windows": True})
        assert r["aplicado_na_pulseira"] is True
        assert r["config"]["pulseira"]["brilho"] == 100 and "inventada" not in r["config"]["pulseira"]
        assert json.loads(pulseira.recebidos[-1])["config"]["nunca_apagar"] is True
        assert mudancas == [True]
        salvo = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert salvo["pulseira"]["nunca_apagar"] is True
        # ao reiniciar, as configurações voltam do disco
        assert Servico("x", b"k", arquivo_config=tmp_path / "config.json").config["pulseira"]["nunca_apagar"]
        await s.desligar()
        assert s.fase == "desligado" and not s.conectado
    asyncio.run(cenario())


def test_trocar_de_pulseira_e_procurar():
    async def cenario():
        enderecos = []

        async def procurar():
            return [{"endereco": "AA", "nome": "Xiaomi Smart Band 7", "rssi": -50, "provavel": True}]

        s = Servico("DA", b"k", procurar=procurar, espera_inicial=0.01)
        s.fabrica_sessao = lambda: (enderecos.append(s.endereco), PulseiraFalsa())[1]
        status, r = await s._rota("POST", "/procurar", b"")
        assert r["pulseiras"][0]["nome"] == "Xiaomi Smart Band 7"
        await s._rota("POST", "/conectar", json.dumps({"endereco": "AA"}).encode())
        await _esperar(lambda: s.conectado)
        assert enderecos == ["AA"]
        status, previa = await s._rota("POST", "/previa", json.dumps({"texto": r"\alpha^2", "latex": True}).encode())
        assert previa["texto"] == "α²"
        status, pagina, tipo = await s._rota("GET", "/", b"")
        assert tipo.startswith("text/html") and b"Ponte" in pagina
        await s.desligar()
    asyncio.run(cenario())
