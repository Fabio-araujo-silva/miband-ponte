"""Pedaços em Python precisam sair e voltar exatamente como no Gadgetbridge original."""

import pytest

from conftest import b, carregar_vetores
from mibandponte.chunks import Decoder, Encoder

CENARIOS = carregar_vetores("chunks")
IDS = [f"mtu{c['mtu']}-{i}" for i, c in enumerate(CENARIOS)]


def _encoder(cenario):
    enc = Encoder(mtu=cenario["mtu"])
    enc.definir_criptografia(int(cenario["seq_inicial"]), b(cenario["chave_sessao"]))
    return enc


@pytest.mark.parametrize("cenario", CENARIOS, ids=IDS)
def test_encoder_gera_os_mesmos_pedacos(cenario):
    enc = _encoder(cenario)  # um encoder só: handle e sequência precisam avançar igual
    for n, envio in enumerate(cenario["envios"]):
        pedacos = enc.codificar(envio["endpoint"], b(envio["dados"]), envio["criptografar"])
        assert [p.hex() for p in pedacos] == envio["pedacos"], f"envio {n}"


@pytest.mark.parametrize("cenario", CENARIOS, ids=IDS)
def test_decoder_remonta_igual_ao_java(cenario):
    for n, envio in enumerate(cenario["envios"]):
        if not envio["pedacos"]:
            continue
        dec = Decoder()
        dec.definir_criptografia(b(cenario["chave_sessao"]))
        pede_ack, mensagem = False, None
        for p in envio["pedacos"]:
            pede_ack, mensagem = dec.decodificar(b(p))
        assert mensagem == (envio["decodificado_endpoint"], b(envio["decodificado_dados"])), f"envio {n}"
        assert pede_ack == envio["ultimo_pede_ack"], f"envio {n}"
        # e o que o Java remontou é o dado original
        assert envio["decodificado_dados"] == envio["dados"]
