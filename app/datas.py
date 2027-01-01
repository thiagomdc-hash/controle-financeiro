"""Datas no horário de Brasília."""
import re
from calendar import monthrange
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

BRASILIA = ZoneInfo("America/Sao_Paulo")


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def hoje() -> date:
    return _agora().astimezone(BRASILIA).date()


def limites_do_mes(mes: str) -> tuple[date, date]:
    if not re.fullmatch(r"\d{4}-\d{2}", mes):
        raise ValueError("Mês inválido")
    inicio = date.fromisoformat(mes + "-01")
    return inicio, inicio.replace(day=monthrange(inicio.year, inicio.month)[1])


def br(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")


def mes_por_extenso(mes: str) -> str:
    return MESES[int(mes[5:7]) - 1]
