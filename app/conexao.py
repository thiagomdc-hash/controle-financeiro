"""O que Belvo e Pluggy têm em comum: erros, autorização cifrada e leitura dos valores."""
import base64
import hashlib
import logging
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import httpx
from cryptography.fernet import Fernet, InvalidToken

from .config import Config
from .regras import VALOR_MAXIMO

for _nome in ("httpx", "httpcore"):  # no modo normal, eles escrevem endereços com o código do banco
    logging.getLogger(_nome).setLevel(logging.WARNING)
log = logging.getLogger("uvicorn.error")
TIPOS = {"VARIABLE_INCOME": "Ações e fundos imobiliários", "TREASURY_BOND": "Tesouro Direto", "FIXED_INCOME_BANKING": "CDB, LCI e LCA",
         "FIXED_INCOME_CREDIT": "Debêntures, CRI e CRA", "INVESTMENT_FUND": "Fundos de investimento", "PREVIDENCIA": "Previdência", "COE": "COE", "OUTROS": "Outros investimentos"}


class PrecisaEntrar(Exception):
    """A autorização acabou ou não abre mais."""


class Falha(Exception):
    """O serviço não respondeu como esperado. O texto nunca leva dado da pessoa."""


class Desconectou(Exception):
    """A pessoa desconectou ou entrou de novo enquanto a busca corria."""


def disponivel(config: Config) -> bool:
    return config.simulado or bool(config.chave and config.seguro)


def http() -> httpx.Client:
    return httpx.Client(timeout=60)


def _cofre(config: Config) -> Fernet:
    chave = config.chave or "simulado"  # sem chave, só chega aqui o login simulado, que não usa autorização de verdade
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(chave.encode()).digest()))


def cifrar(config: Config, texto: str) -> bytes:
    return _cofre(config).encrypt(texto.encode())


def decifrar(config: Config, cifrada: bytes) -> str:
    try:
        return _cofre(config).decrypt(cifrada).decode()
    except InvalidToken:
        raise PrecisaEntrar


def decimal(v) -> Decimal | None:
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return None
    return d if d.is_finite() and 0 <= d <= VALOR_MAXIMO // 100 else None


def centavos(reais: Decimal | None) -> int | None:
    return None if reais is None else int((reais * 100).quantize(Decimal(1), ROUND_HALF_UP))


def quantia(v) -> str | None:
    """Quantidade como texto, sem arredondar. Zero ou nada: None."""
    d = decimal(v)
    return f"{d.normalize():f}" if d else None


def preco(*valores) -> int | None:
    """O primeiro preço informado, em centavos. Zero não é preço."""
    return centavos(next((d for v in valores if (d := decimal(v))), None))


def dia(v) -> str | None:
    try:
        return date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError:
        return None


def limpo(*nomes, tamanho=120) -> str:
    return " ".join(str(next((n for n in nomes if n), "")).split())[:tamanho]


def em_ordem(grupos: dict) -> dict:
    """Sempre na mesma ordem, para a mesma lista não parecer mudança."""
    for lista in grupos.values():
        lista.sort(key=lambda i: (-(i["valor"] or 0), i["nome"], i["vencimento"] or ""))
    return grupos
