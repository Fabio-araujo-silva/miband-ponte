"""Serviço residente: mantém o PC ligado à pulseira e recebe mensagens por HTTP local.

Feito para ser estável:

- **reconecta sozinho** quando a conexão cai (com espera crescente, até 60 s);
- guarda a **última mensagem** (também em disco) e a **reenvia toda vez que o app abre**:
  se a tela apagou e o app fechou, ao abrir de novo ele mostra o conteúdo atual;
- se a pulseira **recusar a auth key**, para e avisa em vez de insistir
  (a chave só muda se a pulseira for resetada ou pareada de novo no Zepp Life).

API em ``http://127.0.0.1:4950`` (só na própria máquina)::

    GET  /estado     -> {"conectado", "app_aberto", "ultima", "erro"}
    POST /mensagem   {"texto": "...", "titulo": "...", "latex": false}
                     -> {"entregue": bool, "resposta": "ok:...", "ms": n, "motivo": "..."}
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import urllib.error
import urllib.request
from pathlib import Path

from .autenticacao import ErroAutenticacao
from .conexao import ErroConexao, SessaoZeppOS
from .latex import converter
from .ponte import Ponte

log = logging.getLogger("mibandponte")

PORTA_PADRAO = 4950


class Servico:
    def __init__(self, endereco: str, auth_key: bytes, porta: int = PORTA_PADRAO,
                 arquivo_estado: Path | None = None, fabrica_sessao=None, espera_inicial: float = 5.0,
                 timeout_resposta: float = 8.0):
        self.porta = porta
        self.arquivo_estado = arquivo_estado
        self.fabrica_sessao = fabrica_sessao or (lambda: SessaoZeppOS(endereco, auth_key))
        self.espera_inicial = espera_inicial
        self.timeout_resposta = timeout_resposta
        self.sessao = None
        self.ponte: Ponte | None = None
        self.erro: str | None = None
        self.ultima: dict | None = self._carregar_estado()
        self._trava_envio = asyncio.Lock()
        self._servidor: asyncio.base_events.Server | None = None

    # ------------------------------------------------------------------ estado em disco

    def _carregar_estado(self) -> dict | None:
        if self.arquivo_estado and self.arquivo_estado.exists():
            try:
                return json.loads(self.arquivo_estado.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
        return None

    def _salvar_estado(self) -> None:
        if self.arquivo_estado:
            self.arquivo_estado.parent.mkdir(parents=True, exist_ok=True)
            self.arquivo_estado.write_text(json.dumps(self.ultima, ensure_ascii=False), encoding="utf-8")

    # ------------------------------------------------------------------ conexão

    @property
    def conectado(self) -> bool:
        return self.ponte is not None

    @property
    def app_aberto(self) -> bool:
        return self.ponte is not None and self.ponte.app_aberto.is_set()

    async def _reenviar_ultima(self) -> None:
        if self.ultima and self.ponte:
            log.info("app abriu: reenviando a última mensagem")
            await self.ponte.enviar_texto(self.ultima["texto"], self.ultima.get("titulo"))

    async def manter_conectado(self) -> None:
        espera = self.espera_inicial
        while True:
            sessao = self.fabrica_sessao()
            try:
                await sessao.conectar(tentativas=1)
                await sessao.listar_servicos()
                self.sessao = sessao
                self.ponte = Ponte(sessao, ao_abrir=self._reenviar_ultima)
                self.erro = None
                await self.ponte.anunciar()
                await self._reenviar_ultima()  # se o app já estiver aberto, atualiza a tela
                log.info("pronto: ligado à pulseira")
                espera = self.espera_inicial
                await sessao.caiu.wait()
                log.warning("a pulseira desconectou; reconectando...")
            except ErroAutenticacao as e:
                self.erro = (f"a pulseira recusou a auth key ({e}). Ela muda só se a pulseira for "
                             "resetada ou pareada de novo; pegue a chave nova (docs/AUTH-KEY.md).")
                log.error(self.erro)
                return
            except (ErroConexao, asyncio.TimeoutError, OSError) as e:
                self.erro = f"sem conexão: {e}"
                log.warning("%s (nova tentativa em %.0f s)", self.erro, espera)
            finally:
                self.ponte = None
                self.sessao = None
                await sessao.desconectar()
            await asyncio.sleep(espera)
            espera = min(espera * 2, 60)

    # ------------------------------------------------------------------ mensagens

    async def mensagem(self, texto: str, titulo: str | None = None, latex: bool = False) -> dict:
        if latex:
            texto = converter(texto)
            titulo = converter(titulo) if titulo else titulo
        self.ultima = {"texto": texto, "titulo": titulo, "quando": time.strftime("%Y-%m-%d %H:%M:%S")}
        self._salvar_estado()
        if self.ponte is None:
            return {"entregue": False, "motivo": "pulseira desconectada; a mensagem aparece quando ela voltar e o app abrir"}
        async with self._trava_envio:
            while not self.ponte.respostas.empty():  # descarta confirmações antigas (ex.: do reenvio)
                self.ponte.respostas.get_nowait()
            inicio = time.perf_counter()
            await self.ponte.enviar_texto(texto, titulo)
            resposta = await self.ponte.esperar_resposta(self.timeout_resposta)
        if resposta is None:
            return {"entregue": False, "motivo": "app fechado; a mensagem aparece quando você abrir o app"}
        return {"entregue": True, "resposta": resposta.decode("utf-8", "replace"),
                "ms": round((time.perf_counter() - inicio) * 1000)}

    def estado(self) -> dict:
        return {"conectado": self.conectado, "app_aberto": self.app_aberto, "ultima": self.ultima, "erro": self.erro}

    # ------------------------------------------------------------------ HTTP local

    async def _rota(self, metodo: str, caminho: str, corpo: bytes) -> tuple[int, dict]:
        if metodo == "GET" and caminho == "/estado":
            return 200, self.estado()
        if metodo == "POST" and caminho == "/mensagem":
            dados = json.loads(corpo.decode("utf-8") or "{}")
            if not isinstance(dados.get("texto"), str):
                return 400, {"erro": "faltou o campo texto"}
            return 200, await self.mensagem(dados["texto"], dados.get("titulo"), bool(dados.get("latex")))
        return 404, {"erro": "use GET /estado ou POST /mensagem"}

    async def _atender(self, leitor: asyncio.StreamReader, escritor: asyncio.StreamWriter) -> None:
        try:
            metodo, caminho, _ = (await leitor.readline()).decode("latin-1").split(" ", 2)
            cabecalhos = {}
            while (linha := await leitor.readline()) not in (b"\r\n", b"\n", b""):
                chave, _, valor = linha.decode("latin-1").partition(":")
                cabecalhos[chave.strip().lower()] = valor.strip()
            corpo = await leitor.readexactly(int(cabecalhos.get("content-length") or 0))
            status, resposta = await self._rota(metodo, caminho, corpo)
        except Exception as e:  # noqa: BLE001 - pedido ruim não derruba o serviço
            status, resposta = 400, {"erro": repr(e)}
        dados = json.dumps(resposta, ensure_ascii=False).encode("utf-8")
        escritor.write(
            f"HTTP/1.1 {status} X\r\nContent-Type: application/json; charset=utf-8\r\n"
            f"Content-Length: {len(dados)}\r\nConnection: close\r\n\r\n".encode() + dados
        )
        await escritor.drain()
        escritor.close()

    async def iniciar_http(self) -> None:
        self._servidor = await asyncio.start_server(self._atender, "127.0.0.1", self.porta)
        log.info("API local em http://127.0.0.1:%d", self.porta)

    async def rodar(self) -> None:
        await self.iniciar_http()
        async with self._servidor:
            await self.manter_conectado()
            if self.erro:  # erro definitivo (auth key): mantém a API de pé para mostrar o motivo
                await asyncio.Event().wait()


# ---------------------------------------------------------------------- cliente

def chamar(caminho: str, dados: dict | None = None, porta: int = PORTA_PADRAO, timeout: float = 20) -> dict | None:
    """Fala com o serviço; devolve ``None`` se ele não estiver rodando."""
    corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8") if dados is not None else None
    pedido = urllib.request.Request(f"http://127.0.0.1:{porta}{caminho}", data=corpo,
                                    headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode("utf-8"))
    except (urllib.error.URLError, ConnectionError):
        return None
