import os

import pytest

from mibandponte import ecdh_b163 as ecdh


def test_ponto_base_esta_na_curva():
    assert ecdh._on_curve((ecdh.BASE_X, ecdh.BASE_Y))


def test_ordem_vezes_base_da_infinito():
    assert ecdh._point_mul((ecdh.BASE_X, ecdh.BASE_Y), ecdh.BASE_ORDER) == (0, 0)


def test_inverso_no_corpo():
    for _ in range(20):
        x = int.from_bytes(os.urandom(21), "little") & ((1 << 163) - 1) or 1
        assert ecdh._field_mul(x, ecdh._field_inv(x)) == 1


def test_publica_tem_48_bytes_e_cai_na_curva():
    publica = ecdh.generate_public(b"\xff" * 24)
    assert len(publica) == 48
    assert ecdh._on_curve(ecdh._point_from_bytes(publica))


def test_segredo_e_o_mesmo_dos_dois_lados():
    for _ in range(5):
        a, b = os.urandom(24), os.urandom(24)
        pa, pb = ecdh.generate_public(a), ecdh.generate_public(b)
        if pa is None or pb is None:
            continue
        assert ecdh.generate_shared(a, pb) == ecdh.generate_shared(b, pa)


def test_recusa_privada_pequena_demais():
    assert ecdh.generate_public(b"\x01" + b"\x00" * 23) is None


def test_recusa_publica_fora_da_curva():
    assert ecdh.generate_shared(b"\xff" * 24, b"\x01" * 48) is None
    assert ecdh.generate_shared(b"\xff" * 24, b"\x00" * 48) is None


def test_tamanhos_errados_levantam_erro():
    with pytest.raises(ValueError):
        ecdh.generate_public(b"\x00" * 23)
    with pytest.raises(ValueError):
        ecdh.generate_shared(b"\x00" * 24, b"\x00" * 47)
