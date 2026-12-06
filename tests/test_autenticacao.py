import os

import pytest

from conftest import b, carregar_vetores
from mibandponte import ecdh_b163
from mibandponte.autenticacao import Autenticacao, ErroAutenticacao, ler_auth_key
from mibandponte.cripto import aes_ecb_decrypt

CASOS = carregar_vetores("auth")


@pytest.mark.parametrize("caso", CASOS, ids=[f"caso{i}" for i in range(len(CASOS))])
def test_autenticacao_igual_ao_java(caso):
    auth = Autenticacao(b(caso["auth_key"]), privada=b(caso["priv_pc"]))
    assert auth.mensagem_inicial() == b(caso["mensagem_inicial"])
    assert auth.processar(b(caso["desafio"])) == b(caso["resposta_desafio"])
    assert auth.seq_inicial == int(caso["seq_inicial"])
    assert auth.chave_sessao == b(caso["chave_sessao"])


@pytest.mark.parametrize("caso", CASOS, ids=[f"caso{i}" for i in range(len(CASOS))])
def test_pulseira_simulada_aceita_a_resposta(caso):
    """Faz as contas do lado da pulseira e confere o que ela verificaria."""
    auth_key = b(caso["auth_key"])
    auth = Autenticacao(auth_key, privada=b(caso["priv_pc"]))
    resposta = auth.processar(b(caso["desafio"]))

    compartilhado = ecdh_b163.generate_shared(b(caso["priv_pulseira"]), auth.publica)
    chave_sessao_pulseira = bytes(compartilhado[8 + i] ^ auth_key[i] for i in range(16))
    aleatorio = b(caso["desafio"])[3:19]
    assert aes_ecb_decrypt(resposta[1:17], auth_key) == aleatorio
    assert aes_ecb_decrypt(resposta[17:33], chave_sessao_pulseira) == aleatorio


def test_sucesso_e_falha():
    auth = Autenticacao(os.urandom(16))
    assert auth.processar(bytes([0x10, 0x05, 0x01])) is None
    assert auth.autenticado
    with pytest.raises(ErroAutenticacao):
        Autenticacao(os.urandom(16)).processar(bytes([0x10, 0x05, 0x25]))
    with pytest.raises(ErroAutenticacao):
        Autenticacao(os.urandom(16)).processar(bytes([0x99]))


def test_ler_auth_key():
    chave = "0x" + "ab" * 16
    assert ler_auth_key(chave) == bytes([0xAB] * 16)
    assert ler_auth_key(" " + "AB" * 16 + "\n") == bytes([0xAB] * 16)
    with pytest.raises(ValueError):
        ler_auth_key("abc")
