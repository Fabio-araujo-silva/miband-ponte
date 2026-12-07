import struct

import pytest

from mibandponte import servicos


def test_pedir_lista():
    assert servicos.pedir_lista() == b"\x03"


def test_ler_lista():
    payload = b"\x04" + struct.pack("<H", 3) + struct.pack("<HB", 0x0082, 0) + struct.pack("<HB", 0x00A0, 1) + struct.pack("<HB", 0x0013, 7)
    assert servicos.ler_lista(payload) == {0x0082: False, 0x00A0: True, 0x0013: None}


def test_recusa_o_que_nao_e_lista():
    with pytest.raises(ValueError):
        servicos.ler_lista(b"\x05\x00\x00")
