"""O ECDH em Python precisa dar exatamente os mesmos bytes que o ECDH_B163.java original."""

import pytest

from conftest import b, carregar_vetores
from mibandponte import ecdh_b163 as ecdh

CASOS = carregar_vetores("ecdh")


@pytest.mark.parametrize("caso", CASOS, ids=[f"caso{i}" for i in range(len(CASOS))])
def test_publica_igual_ao_java(caso):
    assert ecdh.generate_public(b(caso["priv_a"])) == b(caso["pub_a"])
    assert ecdh.generate_public(b(caso["priv_b"])) == b(caso["pub_b"])


@pytest.mark.parametrize("caso", [c for c in CASOS if c["shared_ab"]], ids=lambda c: c["priv_a"][:8])
def test_segredo_igual_ao_java(caso):
    assert ecdh.generate_shared(b(caso["priv_a"]), b(caso["pub_b"])) == b(caso["shared_ab"])


def test_vetores_cobrem_o_caso_de_privada_pequena():
    assert any(c["pub_a"] is None for c in CASOS)
