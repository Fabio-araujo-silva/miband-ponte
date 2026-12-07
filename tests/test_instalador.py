import pytest

from mibandponte import instalador as inst


def test_comando_info_igual_ao_buildFirmwareInfoCommand():
    # d2, tipo 8, tamanho 4190 (LE), crc 0xaef7218a (LE), pedaço 2048 (LE), 00, ff
    assert inst.comando_info(4190, 0xAEF7218A, 2048).hex() == "d2085e1000008a21f7ae00080" + "0ff"


def test_le_tamanho_do_pedaco():
    assert inst.ler_tamanho_pedaco(bytes.fromhex("10d001000008")) == 0x0800


def test_le_progresso():
    assert inst.ler_progresso(bytes.fromhex("10d400080000")) == 2048
    assert inst.ler_progresso(bytes.fromhex("10d301")) is None


def test_erros_conhecidos():
    with pytest.raises(inst.ErroInstalacao, match="bateria"):
        inst._verificar(bytes.fromhex("10d222"), inst.CMD_INFO)
    with pytest.raises(inst.ErroInstalacao, match="espaço"):
        inst._verificar(bytes.fromhex("10d347"), inst.CMD_INICIAR)
    with pytest.raises(inst.ErroInstalacao):
        inst._verificar(bytes.fromhex("10d602"), inst.CMD_FINALIZAR)


def test_fatiar_respeita_o_mtu_e_o_pedaco():
    dados = bytes(range(256)) * 20  # 5120 bytes
    escritas = inst.fatiar(dados, 0, 2048, mtu=247)
    assert [len(e) for e in escritas] == [244] * 8 + [96]
    assert b"".join(escritas) == dados[:2048]
    ultimo = inst.fatiar(dados, 4096, 2048, mtu=247)
    assert b"".join(ultimo) == dados[4096:]
