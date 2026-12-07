import pytest

from mibandponte import config


def test_le_o_env(tmp_path, monkeypatch):
    monkeypatch.delenv("MIBAND_AUTH_KEY", raising=False)
    monkeypatch.delenv("MIBAND_ENDERECO", raising=False)
    env = tmp_path / ".env"
    env.write_text("# comentário\nMIBAND_AUTH_KEY=" + "0f" * 16 + "\nMIBAND_ENDERECO=AA:BB:CC:DD:EE:FF\n", encoding="utf-8")
    cfg = config.carregar(env)
    assert cfg.auth_key == bytes([0x0F] * 16)
    assert cfg.endereco == "AA:BB:CC:DD:EE:FF"


def test_ambiente_tem_prioridade(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("MIBAND_AUTH_KEY=" + "00" * 16 + "\nMIBAND_ENDERECO=AA:BB:CC:DD:EE:FF\n", encoding="utf-8")
    monkeypatch.setenv("MIBAND_AUTH_KEY", "11" * 16)
    assert config.carregar(env).auth_key == bytes([0x11] * 16)


def test_avisa_o_que_falta(tmp_path, monkeypatch):
    monkeypatch.delenv("MIBAND_AUTH_KEY", raising=False)
    monkeypatch.delenv("MIBAND_ENDERECO", raising=False)
    with pytest.raises(SystemExit):
        config.carregar(tmp_path / "nao-existe.env")
