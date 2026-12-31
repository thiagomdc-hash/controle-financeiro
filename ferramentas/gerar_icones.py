"""Gera os PNGs do ícone a partir de web/icones/app.svg, usando o Chrome instalado.
Uso: .venv\\Scripts\\python ferramentas/gerar_icones.py"""
from pathlib import Path

from playwright.sync_api import sync_playwright

PASTA = Path(__file__).resolve().parent.parent / "web" / "icones"
svg = (PASTA / "app.svg").read_text(encoding="utf-8")

with sync_playwright() as p:
    chrome = p.chromium.launch(channel="chrome")
    for lado in (180, 192, 512):
        pagina = chrome.new_page(viewport={"width": lado, "height": lado})
        pagina.set_content(f"<style>body{{margin:0;background:#F5F2EB}}svg{{display:block;width:{lado}px;height:{lado}px}}</style>{svg}")
        pagina.screenshot(path=PASTA / f"{lado}.png")
        print(f"{lado}.png criado")
    chrome.close()
