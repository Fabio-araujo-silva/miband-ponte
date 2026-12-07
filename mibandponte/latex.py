"""LaTeX → texto Unicode, para mostrar fórmulas numa tela que só desenha texto.

Não é um renderizador: troca comandos por símbolos (``\\int`` → ∫, ``\\alpha`` → α),
expoentes e índices simples por sobrescritos/subscritos (``x^2`` → x², ``a_n`` → aₙ)
e estruturas por texto linear (``\\frac{a}{b}`` → a/b, ``\\sqrt{x}`` → √x).
O que não reconhece fica como está, sem a barra invertida.
"""

from __future__ import annotations

import re

SIMBOLOS = {
    # gregas
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ",
    "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ",
    "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π",
    "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    # operadores grandes
    "int": "∫", "iint": "∬", "oint": "∮", "sum": "∑", "prod": "∏", "lim": "lim",
    "partial": "∂", "nabla": "∇", "infty": "∞",
    # relações
    "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠", "ne": "≠", "approx": "≈",
    "equiv": "≡", "sim": "∼", "propto": "∝", "ll": "≪", "gg": "≫",
    # conjuntos e lógica
    "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆", "cup": "∪", "cap": "∩",
    "emptyset": "∅", "forall": "∀", "exists": "∃", "neg": "¬", "land": "∧", "lor": "∨",
    # setas
    "to": "→", "rightarrow": "→", "leftarrow": "←", "Rightarrow": "⇒", "Leftarrow": "⇐",
    "iff": "⇔", "Leftrightarrow": "⇔", "mapsto": "↦",
    # operações
    "cdot": "·", "times": "×", "div": "÷", "pm": "±", "mp": "∓", "circ": "∘",
    "ldots": "…", "cdots": "⋯", "dots": "…",
    # funções (ficam como texto)
    "sin": "sin", "cos": "cos", "tan": "tan", "log": "log", "ln": "ln", "exp": "exp",
    "det": "det", "max": "max", "min": "min",
    # espaços e pontuação
    ",": " ", ";": " ", "quad": "  ", "qquad": "    ", "!": "", "{": "{", "}": "}",
    "left": "", "right": "", "displaystyle": "",
}

CONJUNTOS = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ"}

SOBRESCRITO = dict(zip("0123456789+-=()niax", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵃˣ"))
SUBSCRITO = dict(zip("0123456789+-=()aeijknmoxt", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢⱼₖₙₘₒₓₜ"))


def _grupo(texto: str, i: int) -> tuple[str, int]:
    """Lê ``{...}`` (com chaves aninhadas) ou um único caractere/comando a partir de ``i``."""
    if i < len(texto) and texto[i] == "{":
        nivel, j = 0, i
        while j < len(texto):
            if texto[j] == "{":
                nivel += 1
            elif texto[j] == "}":
                nivel -= 1
                if nivel == 0:
                    return texto[i + 1:j], j + 1
            j += 1
        return texto[i + 1:], len(texto)
    if i < len(texto) and texto[i] == "\\":
        m = re.match(r"\\[A-Za-z]+", texto[i:])
        if m:
            return m.group(0), i + len(m.group(0))
    return texto[i:i + 1], i + 1


def _script(conteudo: str, tabela: dict[str, str], marca: str) -> str:
    convertido = converter(conteudo)
    if convertido and all(c in tabela for c in convertido):
        return "".join(tabela[c] for c in convertido)
    if len(convertido) == 1:
        return marca + convertido
    return f"{marca}({convertido})"


def _envolver(parte: str) -> str:
    return parte if re.fullmatch(r"[\w.·²³]+", parte) else f"({parte})"


def converter(texto: str) -> str:
    saida: list[str] = []
    i = 0
    while i < len(texto):
        c = texto[i]
        if c == "$":
            i += 1
            continue
        if c in "^_":
            conteudo, i = _grupo(texto, i + 1)
            saida.append(_script(conteudo, SOBRESCRITO if c == "^" else SUBSCRITO, c))
            continue
        if c == "{" or c == "}":
            i += 1
            continue
        if c != "\\":
            saida.append(c)
            i += 1
            continue

        m = re.match(r"\\([A-Za-z]+|.)", texto[i:])
        nome = m.group(1)
        i += len(m.group(0))
        if nome == "frac":
            num, i = _grupo(texto, i)
            den, i = _grupo(texto, i)
            saida.append(f"{_envolver(converter(num))}/{_envolver(converter(den))}")
        elif nome == "sqrt":
            raiz, i = _grupo(texto, i)
            saida.append("√" + _envolver(converter(raiz)))
        elif nome in ("mathbb", "mathbf", "mathrm", "text", "operatorname", "mathit"):
            dentro, i = _grupo(texto, i)
            saida.append(CONJUNTOS.get(dentro, converter(dentro)) if nome == "mathbb" else converter(dentro))
        elif nome in ("vec", "hat", "bar", "dot"):
            dentro, i = _grupo(texto, i)
            marca = {"vec": "⃗", "hat": "̂", "bar": "̄", "dot": "̇"}[nome]
            saida.append(converter(dentro) + marca)
        elif nome in SIMBOLOS:
            saida.append(SIMBOLOS[nome])
        else:
            saida.append(nome)
    return "".join(saida)
