"""A ponte com uma sessão falsa: simula a pulseira sem Bluetooth."""

import asyncio
import json

from mibandponte import mensagens_app as msg
from mibandponte.ponte import Ponte

APP = 1207262


class SessaoFalsa:
    def __init__(self):
        self.ouvintes = []
        self.enviados = []

    def ouvir(self, f):
        self.ouvintes.append(f)

    async def enviar(self, endpoint, payload):
        self.enviados.append((endpoint, payload))

    def pulseira_manda(self, payload):
        for f in self.ouvintes:
            f(msg.ENDPOINT_APPS, payload)


def rodar(corotina):
    return asyncio.run(corotina)


def test_responde_o_shake_do_app_com_a_porta_dele():
    async def cenario():
        s = SessaoFalsa()
        p = Ponte(s, APP)
        s.pulseira_manda(msg.montar(1, msg.TIPO_SHAKE, 23, 0, APP, 0, bytes([APP & 0xFF])))
        assert await p.esperar_app(1)
        await asyncio.sleep(0)  # deixa a resposta sair
        endpoint, resposta = s.enviados[-1]
        q = msg.ler(resposta)
        assert endpoint == msg.ENDPOINT_APPS
        assert (q.tipo, q.port1, q.port2, q.app_id) == (msg.TIPO_SHAKE, 23, 1004, APP)
        await p.enviar_texto("oi")
        assert msg.ler(s.enviados[-1][1]).port1 == 23  # DATA vai para a porta que o app usou
    rodar(cenario())


def test_ignora_outros_apps_e_outros_endpoints():
    async def cenario():
        s = SessaoFalsa()
        p = Ponte(s, APP)
        s.pulseira_manda(msg.montar(1, msg.TIPO_SHAKE, 20, 0, 999, 0))
        for f in s.ouvintes:
            f(0x0001, msg.montar(1, msg.TIPO_SHAKE, 20, 0, APP, 0))
        assert not await p.esperar_app(0.05)
        assert s.enviados == []
    rodar(cenario())


def test_recebe_resposta_do_app_e_fechamento():
    async def cenario():
        s = SessaoFalsa()
        p = Ponte(s, APP)
        s.pulseira_manda(msg.montar(1, msg.TIPO_DATA, 20, 1004, APP, 0, b"ok:1:2"))
        assert await p.esperar_resposta(1) == b"ok:1:2"
        assert p.app_aberto.is_set()
        s.pulseira_manda(msg.montar(1, msg.TIPO_CLOSE, 20, 1004, APP, 0))
        assert not p.app_aberto.is_set()
    rodar(cenario())


def test_texto_com_titulo_vira_json():
    async def cenario():
        s = SessaoFalsa()
        p = Ponte(s, APP)
        await p.enviar_texto("12 dias", titulo="Ofensiva 🔥")
        corpo = msg.ler(s.enviados[-1][1]).corpo
        assert json.loads(corpo.decode()) == {"titulo": "Ofensiva 🔥", "texto": "12 dias"}
        await p.anunciar()
        assert msg.ler(s.enviados[-1][1]).tipo == msg.TIPO_SHAKE
    rodar(cenario())


def test_ao_abrir_roda_depois_de_responder_o_shake():
    async def cenario():
        s = SessaoFalsa()
        ordem = []

        async def reenviar():
            ordem.append(msg.ler(s.enviados[-1][1]).tipo)
            await p.enviar_texto("estado atual")

        p = Ponte(s, APP, ao_abrir=reenviar)
        s.pulseira_manda(msg.montar(1, msg.TIPO_SHAKE, 20, 0, APP, 0, bytes([APP & 0xFF])))
        for _ in range(5):
            await asyncio.sleep(0)
        assert ordem == [msg.TIPO_SHAKE]
        assert msg.ler(s.enviados[-1][1]).corpo == "estado atual".encode()
    rodar(cenario())
