"""Dinheiro é sempre um inteiro em centavos."""
import re

_FORMATO = re.compile(r"(-?)(?:R\$)?(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?")


def ler(texto: str) -> int:
    m = _FORMATO.fullmatch(re.sub(r"\s", "", texto))
    if not m:
        raise ValueError(f"Valor inválido: {texto!r}")
    sinal, reais, centavos = m.groups()
    total = int(reais.replace(".", "")) * 100 + int((centavos or "0").ljust(2, "0"))
    return -total if sinal else total


def numero(centavos: int) -> str:
    """1234,56, sem R$ nem ponto de milhar (para planilhas)."""
    if type(centavos) is not int:
        raise TypeError("Dinheiro precisa ser inteiro, em centavos")
    reais, resto = divmod(abs(centavos), 100)
    return f"{'-' if centavos < 0 else ''}{reais},{resto:02d}"


def formatar(centavos: int) -> str:
    reais, resto = numero(centavos).lstrip("-").split(",")
    return f"{'-' if centavos < 0 else ''}R$ {int(reais):,}".replace(",", ".") + f",{resto}"
