"""O padrão de cores: o que não é categoria nem titular usa só as cores do guia, e a mesma ideia tem a mesma cor."""
import re
from pathlib import Path

from app import painel

CSS = Path("web/estilo.css").read_text(encoding="utf-8")
RAIZ = re.search(r":root \{(.*?)\n\}", CSS, re.S)[1]
TOKENS = dict(re.findall(r"--([\w-]+): (#[0-9a-f]+)", RAIZ))
# branco, o fundo das janelas e a roda de cores da categoria, que mostra todas
LIVRES = {"#fff", "#f4f3ee", "#e9e8e2", "#ba6866", "#d4af5c", "#488c58", "#38b3b3", "#5672b2", "#9077bc"}


def test_sem_cor_solta_no_estilo():
    assert set(re.findall(r"#[0-9a-f]{3,8}\b", CSS.replace(RAIZ, ""))) - LIVRES - {"#planilha"} == set()


def test_valores_usam_uma_familia_so():
    assert {"valor", "valor-2", "valor-3", "neutro", "falta"} <= TOKENS.keys()
    saldos = Path("web/js/saldos.js").read_text(encoding="utf-8")
    assert set(re.findall(r"var\(--([\w-]+)\)", saldos)) == {"valor", "valor-2", "valor-3", "neutro"}


def test_fatura_sem_detalhe_igual_nos_dois_graficos():
    assert painel.SEM_DETALHE == TOKENS["falta"]


def test_guia_tem_as_mesmas_cores():
    guia = Path("DESIGN.md").read_text(encoding="utf-8")
    for nome in ("valor", "valor-2", "valor-3", "neutro", "falta", "partial-text"):
        assert f"| `--{nome}` | `{TOKENS[nome]}` |" in guia, nome
