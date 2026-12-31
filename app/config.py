"""Configuração, toda por variável de ambiente."""
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Config:
    nome: str
    url: str
    google_id: str
    google_segredo: str
    emails: frozenset[str]
    pasta: Path
    simulado: bool = False
    indicadores: bool = True
    chave: str = ""

    @property
    def banco(self) -> Path:
        return self.pasta / "app.db"

    @property
    def copias(self) -> Path:
        return self.pasta / "copias"

    @property
    def seguro(self) -> bool:
        return self.url.startswith("https://")

    @classmethod
    def do_ambiente(cls, amb=os.environ) -> "Config":
        local = urlsplit(amb.get("APP_URL", "")).hostname in ("localhost", "127.0.0.1")
        simulado = amb.get("LOGIN_SIMULADO") == "1"
        if simulado and not local:
            raise ValueError("LOGIN_SIMULADO só pode ser usado no próprio computador (localhost).")
        obrigatorias = ["APP_URL", "EMAILS_PERMITIDOS"] + ([] if simulado else ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"])
        if faltam := [v for v in obrigatorias if not amb.get(v, "").strip()]:
            raise ValueError("Preencha estas variáveis: " + ", ".join(faltam))
        url = amb["APP_URL"].strip().rstrip("/")
        if not local and not url.startswith("https://"):
            raise ValueError("APP_URL precisa começar com https://")
        chave = amb.get("INVESTIMENTOS_CHAVE", "").strip()
        if chave and len(chave) < 32:
            raise ValueError("INVESTIMENTOS_CHAVE precisa ter pelo menos 32 caracteres.")
        return cls(
            nome=amb.get("APP_NOME", "").strip() or "FinUp", url=url,
            google_id=amb.get("GOOGLE_CLIENT_ID", "").strip(), google_segredo=amb.get("GOOGLE_CLIENT_SECRET", "").strip(),
            emails=frozenset(e.strip().lower() for e in amb["EMAILS_PERMITIDOS"].split(",") if e.strip()),
            pasta=Path(amb.get("DADOS") or "dados"), simulado=simulado,
            indicadores=amb.get("INDICADORES") != "0", chave=chave)
