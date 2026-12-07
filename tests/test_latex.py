import pytest

from mibandponte.latex import converter


@pytest.mark.parametrize("latex, esperado", [
    (r"$x^2 + y^2 = r^2$", "x² + y² = r²"),
    (r"a_n = a_{n-1} + 2", "aₙ = aₙ₋₁ + 2"),
    (r"\int_0^1 x^2\,dx = \frac{1}{3}", "∫₀¹ x² dx = 1/3"),
    (r"\sum_{k=1}^{n} k = \frac{n(n+1)}{2}", "∑ₖ₌₁ⁿ k = (n(n+1))/2"),
    (r"e^{i\pi} + 1 = 0", "e^(iπ) + 1 = 0"),
    (r"\forall \varepsilon > 0\ \exists \delta > 0", "∀ ε > 0 ∃ δ > 0"),
    (r"\sqrt{2} \approx 1.414", "√2 ≈ 1.414"),
    (r"x \in \mathbb{R}", "x ∈ ℝ"),
    (r"\lim_{x \to 0} \frac{\sin x}{x} = 1", "lim_(x → 0) (sin x)/x = 1"),
    (r"\nabla \cdot \vec{E} = \frac{\rho}{\varepsilon_0}", "∇ · E\u20d7 = ρ/ε₀"),
])
def test_converte(latex, esperado):
    assert converter(latex) == esperado


def test_comando_desconhecido_fica_sem_barra():
    assert converter(r"\foo{x}") == "foox"


def test_texto_sem_latex_passa_igual():
    assert converter("ação, coração 🔥") == "ação, coração 🔥"
