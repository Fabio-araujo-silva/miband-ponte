import pytest

from conftest import b, carregar_vetores
from mibandponte import mensagens_app as app

CASOS = carregar_vetores("mensagens_app")


@pytest.mark.parametrize("caso", CASOS, ids=[c["app_id"] for c in CASOS])
def test_le_o_shake_igual_ao_java(caso):
    quadro = app.ler(b(caso["shake"]))
    assert quadro.tipo == caso["lido_tipo"] == app.TIPO_SHAKE
    assert quadro.port1 == caso["lido_port1"]
    assert quadro.app_id == int(caso["lido_app_id"])
    assert quadro.corpo == b(caso["lido_corpo"])


@pytest.mark.parametrize("caso", CASOS, ids=[c["app_id"] for c in CASOS])
def test_responde_o_shake_igual_ao_java(caso):
    assert app.responder_shake(app.ler(b(caso["shake"]))) == b(caso["resposta_shake"])


@pytest.mark.parametrize("caso", CASOS, ids=[c["app_id"] for c in CASOS])
def test_monta_data_igual_ao_java(caso):
    assert app.mensagem(int(caso["app_id"]), caso["porta_app"], b(caso["corpo"])) == b(caso["mensagem"])


def test_ignora_o_que_nao_e_mensagem_de_app():
    assert app.ler(b"\x02" + bytes(20)) is None
    assert app.ler(b"\x01" + bytes(5)) is None


def test_so_responde_shake():
    data = app.ler(app.mensagem(1, 20, b"oi"))
    with pytest.raises(ValueError):
        app.responder_shake(data)
