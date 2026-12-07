"""Serviço residente: mantém o PC ligado à pulseira e serve a interface web em 127.0.0.1:4950.

Feito para ser estável:

- **reconecta sozinho** quando a conexão cai (com espera crescente, até 60 s);
- guarda a **última mensagem** (também em disco) e a **reenvia toda vez que o app abre**:
  se a tela apagou e o app fechou, ao abrir de novo ele mostra o conteúdo atual;
- manda as **configurações da pulseira** (tela, brilho, vibração, letra) toda vez que o app abre;
- se a pulseira **recusar a auth key**, para e avisa em vez de insistir
  (a chave só muda se a pulseira for resetada ou pareada de novo no Zepp Life).

API (só na própria máquina)::

    GET  /                -> interface web
    GET  /estado          -> {"fase", "conectado", "app_aberto", "endereco", "ultima", "historico", "erro"}
    GET  /log             -> {"linhas": [...]}
    GET  /config          -> configurações
    POST /config          {...parcial...} -> salva e aplica (na pulseira, se o app estiver aberto)
    POST /mensagem        {"texto", "titulo", "latex"} -> {"entregue", "resposta", "ms", "motivo"}
    POST /previa          {"texto", "titulo", "latex"} -> como o texto vai chegar
    POST /procurar        -> {"pulseiras": [{"endereco", "nome", "rssi", "provavel"}]}
    POST /conectar        {"endereco"?} -> liga a conexão (e troca de pulseira, se vier endereço)
    POST /desconectar     -> solta a pulseira (o celular pode pegar ela de volta)
"""

from __future__ import annotations

import asyncio
import collections
import copy
import json
import logging
import os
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
PAGINA = Path(__file__).with_name("web") / "index.html"
SITE = "https://miband-fabio-araujo.vercel.app"


def origens_permitidas(porta: int) -> set[str]:
    """Quem pode comandar a pulseira pelo navegador: o site publicado e a própria página local.
    Outras origens podem ser somadas em MIBAND_ORIGENS (separadas por vírgula)."""
    extras = {o.strip().rstrip("/") for o in os.environ.get("MIBAND_ORIGENS", "").split(",") if o.strip()}
    return {SITE, f"http://127.0.0.1:{porta}", f"http://localhost:{porta}"} | extras

CONFIG_PADRAO = {
    "endereco": None,            # None = o do .env
    "auto_conectar": True,       # conectar assim que o serviço liga
    "reconectar": True,          # reconectar sozinho quando cair
    "iniciar_com_windows": False,
    "pulseira": {
        "nunca_apagar": False,   # mantém a tela acesa enquanto o app estiver aberto
        "tempo_tela": 120,       # segundos de tela acesa (quando nunca_apagar é falso)
        "brilho": -1,            # 0-100; -1 = não mexer no brilho do sistema
        "vibrar": True,          # vibrar quando chega mensagem
        "tamanho_letra": 22,
        "cores_alternadas": True,
    },
}

LIMITES = {"tempo_tela": (5, 600), "brilho": (-1, 100), "tamanho_letra": (16, 36)}


def _mesclar(base: dict, novo: dict) -> dict:
    saida = copy.deepcopy(base)
    for chave, valor in (novo or {}).items():
        if chave not in base:
            continue
        if isinstance(base[chave], dict):
            saida[chave] = _mesclar(base[chave], valor if isinstance(valor, dict) else {})
        else:
            saida[chave] = valor
    for chave, (minimo, maximo) in LIMITES.items():
        if chave in saida.get("pulseira", {}):
            saida["pulseira"][chave] = max(minimo, min(maximo, int(saida["pulseira"][chave])))
    return saida


class _MemoriaDeLog(logging.Handler):
    def __init__(self, tamanho: int = 300):
        super().__init__()
        self.linhas: collections.deque[str] = collections.deque(maxlen=tamanho)
        self.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))

    def emit(self, registro: logging.LogRecord) -> None:
        self.linhas.append(self.format(registro))


async def procurar_pulseiras(segundos: float = 6.0) -> list[dict]:
    from bleak import BleakScanner

    achados = await BleakScanner.discover(timeout=segundos, return_adv=True)
    pulseiras = []
    for dispositivo, anuncio in achados.values():
        nome = anuncio.local_name or dispositivo.name or ""
        uuids = " ".join(anuncio.service_uuids or []).lower()
        provavel = any(p in nome.lower() for p in ("band", "xiaomi", "amazfit", "mi smart")) or "fee0" in uuids
        if nome or provavel:
            pulseiras.append({"endereco": dispositivo.address, "nome": nome or "(sem nome)",
                              "rssi": anuncio.rssi, "provavel": provavel})
    return sorted(pulseiras, key=lambda p: (not p["provavel"], -(p["rssi"] or -999)))


class Servico:
    def __init__(self, endereco: str, auth_key: bytes, porta: int = PORTA_PADRAO,
                 arquivo_estado: Path | None = None, fabrica_sessao=None, espera_inicial: float = 5.0,
                 timeout_resposta: float = 8.0, arquivo_config: Path | None = None,
                 procurar=procurar_pulseiras, ao_mudar_inicializacao=None):
        self.porta = porta
        self.auth_key = auth_key
        self.arquivo_estado = arquivo_estado
        self.arquivo_config = arquivo_config
        self.config = _mesclar(CONFIG_PADRAO, self._ler_json(arquivo_config) or {})
        self.endereco_env = endereco
        self.fabrica_sessao = fabrica_sessao or (lambda: SessaoZeppOS(self.endereco, self.auth_key))
        self.espera_inicial = espera_inicial
        self.timeout_resposta = timeout_resposta
        self._procurar = procurar
        self._ao_mudar_inicializacao = ao_mudar_inicializacao
        self.sessao = None
        self.ponte: Ponte | None = None
        self.erro: str | None = None
        self.fase = "desligado"
        self.ultima: dict | None = self._ler_json(arquivo_estado)
        self.historico: collections.deque[dict] = collections.deque(maxlen=30)
        self.memoria_log = _MemoriaDeLog()
        self._tarefa: asyncio.Task | None = None
        self._trava_envio = asyncio.Lock()
        self._servidor: asyncio.base_events.Server | None = None

    # ------------------------------------------------------------------ disco

    @staticmethod
    def _ler_json(arquivo: Path | None):
        if arquivo and arquivo.exists():
            try:
                return json.loads(arquivo.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
        return None

    @staticmethod
    def _gravar_json(arquivo: Path | None, dados) -> None:
        if arquivo:
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")

    @property
    def endereco(self) -> str:
        return self.config.get("endereco") or self.endereco_env

    # ------------------------------------------------------------------ conexão

    @property
    def conectado(self) -> bool:
        return self.ponte is not None

    @property
    def app_aberto(self) -> bool:
        return self.ponte is not None and self.ponte.app_aberto.is_set()

    async def _ao_abrir_app(self) -> None:
        log.info("app aberto na pulseira: mandando configurações e a última mensagem")
        await self._enviar_config_pulseira()
        if self.ultima and self.ponte:
            await self.ponte.enviar_texto(self.ultima["texto"], self.ultima.get("titulo"))

    async def _enviar_config_pulseira(self) -> None:
        if self.ponte:
            corpo = json.dumps({"config": self.config["pulseira"]}, ensure_ascii=False).encode("utf-8")
            await self.ponte.enviar(corpo)

    def ligar(self) -> None:
        if self._tarefa is None or self._tarefa.done():
            self.erro = None
            self._tarefa = asyncio.get_running_loop().create_task(self.manter_conectado())

    async def desligar(self) -> None:
        if self._tarefa and not self._tarefa.done():
            self._tarefa.cancel()
            try:
                await self._tarefa
            except asyncio.CancelledError:
                pass
        self._tarefa = None
        self.fase = "desligado"
        log.info("desconectado a pedido: a pulseira está livre para o celular")

    async def manter_conectado(self) -> None:
        espera = self.espera_inicial
        while True:
            sessao = self.fabrica_sessao()
            caiu_sozinha = False
            try:
                self.fase = "procurando"
                await sessao.conectar(tentativas=1)
                await sessao.listar_servicos()
                self.sessao = sessao
                self.ponte = Ponte(sessao, ao_abrir=self._ao_abrir_app)
                self.erro = None
                self.fase = "conectado"
                await self.ponte.anunciar()
                await self._ao_abrir_app()  # se o app já estiver aberto, atualiza a tela
                log.info("pronto: ligado à pulseira %s", self.endereco)
                espera = self.espera_inicial
                await sessao.caiu.wait()
                caiu_sozinha = True
                log.warning("a pulseira desconectou")
            except ErroAutenticacao as e:
                self.erro = (f"a pulseira recusou a auth key ({e}). Ela muda só se a pulseira for "
                             "resetada ou pareada de novo; pegue a chave nova (docs/AUTH-KEY.md).")
                self.fase = "erro"
                log.error(self.erro)
                return
            except (ErroConexao, asyncio.TimeoutError, OSError) as e:
                self.erro = f"sem conexão: {e}"
                log.warning("%s", self.erro)
            finally:
                self.ponte = None
                self.sessao = None
                await sessao.desconectar()
            if caiu_sozinha and not self.config["reconectar"]:
                self.fase = "desligado"
                log.info("reconexão automática desligada nas configurações")
                return
            self.fase = "esperando"
            log.info("nova tentativa em %.0f s", espera)
            await asyncio.sleep(espera)
            espera = min(espera * 2, 60)

    # ------------------------------------------------------------------ mensagens e configurações

    def _previa(self, texto: str, titulo: str | None, latex: bool) -> tuple[str, str | None]:
        if latex:
            return converter(texto), (converter(titulo) if titulo else titulo)
        return texto, titulo

    async def _enviar_e_esperar(self, corpo_ou_texto, titulo=None, *, cru: bool = False) -> bytes | None:
        async with self._trava_envio:
            while not self.ponte.respostas.empty():  # descarta confirmações antigas (ex.: do reenvio)
                self.ponte.respostas.get_nowait()
            if cru:
                await self.ponte.enviar(corpo_ou_texto)
            else:
                await self.ponte.enviar_texto(corpo_ou_texto, titulo)
            return await self.ponte.esperar_resposta(self.timeout_resposta)

    async def mensagem(self, texto: str, titulo: str | None = None, latex: bool = False) -> dict:
        texto, titulo = self._previa(texto, titulo, latex)
        quando = time.strftime("%Y-%m-%d %H:%M:%S")
        self.ultima = {"texto": texto, "titulo": titulo, "quando": quando}
        self._gravar_json(self.arquivo_estado, self.ultima)
        if self.ponte is None:
            r = {"entregue": False, "motivo": "pulseira desconectada; a mensagem aparece quando ela voltar e o app abrir"}
        else:
            inicio = time.perf_counter()
            resposta = await self._enviar_e_esperar(texto, titulo)
            if resposta is None:
                r = {"entregue": False, "motivo": "app fechado; a mensagem aparece quando você abrir o app"}
            else:
                r = {"entregue": True, "resposta": resposta.decode("utf-8", "replace"),
                     "ms": round((time.perf_counter() - inicio) * 1000)}
        self.historico.appendleft({"quando": quando, "titulo": titulo, "texto": texto, **r})
        return r

    async def mudar_config(self, novo: dict) -> dict:
        antes = self.config
        self.config = _mesclar(self.config, novo)
        self._gravar_json(self.arquivo_config, self.config)
        if self.config["iniciar_com_windows"] != antes["iniciar_com_windows"] and self._ao_mudar_inicializacao:
            self._ao_mudar_inicializacao(self.config["iniciar_com_windows"])
        if self.config["endereco"] != antes["endereco"] and self._tarefa:
            await self.desligar()
            self.ligar()
        aplicado = False
        if self.config["pulseira"] != antes["pulseira"] and self.ponte is not None:
            resposta = await self._enviar_e_esperar(
                json.dumps({"config": self.config["pulseira"]}, ensure_ascii=False).encode("utf-8"), cru=True)
            aplicado = resposta is not None
        log.info("configurações salvas%s", " e aplicadas na pulseira" if aplicado else "")
        return {"config": self.config, "aplicado_na_pulseira": aplicado}

    def estado(self) -> dict:
        return {"fase": self.fase, "conectado": self.conectado, "app_aberto": self.app_aberto,
                "endereco": self.endereco, "ultima": self.ultima, "historico": list(self.historico),
                "erro": self.erro}

    # ------------------------------------------------------------------ HTTP local

    async def _rota(self, metodo: str, caminho: str, corpo: bytes):
        dados = json.loads(corpo.decode("utf-8") or "{}") if corpo else {}
        if metodo == "GET" and caminho in ("/", "/index.html"):
            return 200, PAGINA.read_bytes(), "text/html; charset=utf-8"
        if metodo == "GET" and caminho == "/estado":
            return 200, self.estado()
        if metodo == "GET" and caminho == "/log":
            return 200, {"linhas": list(self.memoria_log.linhas)}
        if metodo == "GET" and caminho == "/config":
            return 200, self.config
        if metodo == "POST" and caminho == "/config":
            return 200, await self.mudar_config(dados)
        if metodo == "POST" and caminho in ("/mensagem", "/previa"):
            if not isinstance(dados.get("texto"), str):
                return 400, {"erro": "faltou o campo texto"}
            if caminho == "/previa":
                texto, titulo = self._previa(dados["texto"], dados.get("titulo"), bool(dados.get("latex")))
                return 200, {"texto": texto, "titulo": titulo}
            return 200, await self.mensagem(dados["texto"], dados.get("titulo"), bool(dados.get("latex")))
        if metodo == "POST" and caminho == "/procurar":
            if self.fase in ("procurando",):
                return 409, {"erro": "o serviço já está procurando a pulseira para conectar; espere ou desconecte"}
            log.info("procurando pulseiras por perto...")
            pulseiras = await self._procurar()
            log.info("%d aparelho(s) encontrado(s)", len(pulseiras))
            return 200, {"pulseiras": pulseiras}
        if metodo == "POST" and caminho == "/conectar":
            if dados.get("endereco") and dados["endereco"] != self.endereco:
                await self.mudar_config({"endereco": dados["endereco"]})
            self.ligar()
            return 200, self.estado()
        if metodo == "POST" and caminho == "/desconectar":
            await self.desligar()
            return 200, self.estado()
        return 404, {"erro": "rota desconhecida"}

    def _barrar(self, metodo: str, cabecalhos: dict[str, str]) -> str | None:
        """Motivo para recusar o pedido, ou None. Protege a pulseira de outros sites abertos no navegador."""
        if cabecalhos.get("host", "").lower() not in {f"127.0.0.1:{self.porta}", f"localhost:{self.porta}"}:
            return "host não permitido"  # evita DNS rebinding
        origem = cabecalhos.get("origin")
        if origem and origem.rstrip("/") not in origens_permitidas(self.porta):
            return f"origem não permitida: {origem}"
        if metodo == "POST" and not cabecalhos.get("content-type", "").startswith("application/json"):
            return "POST precisa de Content-Type: application/json"
        return None

    async def _atender(self, leitor: asyncio.StreamReader, escritor: asyncio.StreamWriter) -> None:
        tipo = "application/json; charset=utf-8"
        cors = ""
        try:
            metodo, caminho, _ = (await leitor.readline()).decode("latin-1").split(" ", 2)
            cabecalhos = {}
            while (linha := await leitor.readline()) not in (b"\r\n", b"\n", b""):
                chave, _, valor = linha.decode("latin-1").partition(":")
                cabecalhos[chave.strip().lower()] = valor.strip()
            corpo = await leitor.readexactly(int(cabecalhos.get("content-length") or 0))
            motivo = self._barrar(metodo, cabecalhos)
            if motivo:
                log.warning("pedido recusado (%s %s): %s", metodo, caminho, motivo)
                status, resposta = 403, {"erro": motivo}
            else:
                if cabecalhos.get("origin"):
                    cors = (f"Access-Control-Allow-Origin: {cabecalhos['origin']}\r\nVary: Origin\r\n"
                            "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
                            "Access-Control-Allow-Headers: Content-Type\r\n"
                            "Access-Control-Allow-Private-Network: true\r\nAccess-Control-Max-Age: 600\r\n")
                if metodo == "OPTIONS":  # pré-voo do navegador (CORS + acesso à rede local)
                    status, resposta = 204, b""
                else:
                    resultado = await self._rota(metodo, caminho.split("?")[0], corpo)
                    status, resposta = resultado[0], resultado[1]
                    if len(resultado) == 3:
                        tipo = resultado[2]
        except Exception as e:  # noqa: BLE001 - pedido ruim não derruba o serviço
            log.debug("pedido HTTP com erro: %r", e)
            status, resposta = 400, {"erro": repr(e)}
        dados = resposta if isinstance(resposta, bytes) else json.dumps(resposta, ensure_ascii=False).encode("utf-8")
        escritor.write(
            f"HTTP/1.1 {status} X\r\nContent-Type: {tipo}\r\nCache-Control: no-store\r\n{cors}"
            f"Content-Length: {len(dados)}\r\nConnection: close\r\n\r\n".encode() + dados
        )
        await escritor.drain()
        escritor.close()

    async def iniciar_http(self) -> None:
        self._servidor = await asyncio.start_server(self._atender, "127.0.0.1", self.porta)
        log.info("interface em http://127.0.0.1:%d", self.porta)

    async def rodar(self) -> None:
        logging.getLogger("mibandponte").addHandler(self.memoria_log)
        await self.iniciar_http()
        if self.config["auto_conectar"]:
            self.ligar()
        async with self._servidor:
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
