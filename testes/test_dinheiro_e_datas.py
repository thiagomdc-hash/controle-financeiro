from datetime import date

import pytest

from app import datas, dinheiro


@pytest.mark.parametrize("texto,centavos", [
    ("R$ 1.234,56", 123456), ("1234,56", 123456), ("0,01", 1), ("10", 1000), ("10,5", 1050),
    ("-R$ 7,00", -700), ("1.234.567,89", 123456789), ("R$\u00a00,30", 30),
])
def test_ler(texto, centavos):
    assert dinheiro.ler(texto) == centavos


@pytest.mark.parametrize("texto", ["", "abc", "1,234", "1.23", "12.34,00", "1,2,3", "--1", "1e3"])
def test_ler_recusa(texto):
    with pytest.raises(ValueError):
        dinheiro.ler(texto)


@pytest.mark.parametrize("centavos,texto", [
    (123456, "R$ 1.234,56"), (0, "R$ 0,00"), (-5, "-R$ 0,05"), (100000000, "R$ 1.000.000,00"),
])
def test_formatar(centavos, texto):
    assert dinheiro.formatar(centavos) == texto


@pytest.mark.parametrize("errado", [1.0, 0.1, True, "1"])
def test_formatar_so_aceita_inteiro(errado):
    with pytest.raises(TypeError):
        dinheiro.formatar(errado)


@pytest.mark.parametrize("mes,fim", [("2027-02", 28), ("2028-02", 29), ("2027-04", 30), ("2027-12", 31)])
def test_limites_do_mes(mes, fim):
    ano, m = map(int, mes.split("-"))
    assert datas.limites_do_mes(mes) == (date(ano, m, 1), date(ano, m, fim))


@pytest.mark.parametrize("mes", ["2027-13", "2027-0", "abc", "", "2027-1"])
def test_mes_invalido(mes):
    with pytest.raises(ValueError):
        datas.limites_do_mes(mes)


def test_hoje_usa_brasilia(monkeypatch):
    from datetime import datetime, timezone
    # 01:00 UTC do dia 1º ainda é dia 31 em Brasília
    monkeypatch.setattr(datas, "_agora", lambda: datetime(2027, 4, 1, 1, 0, tzinfo=timezone.utc))
    assert datas.hoje() == date(2027, 3, 31)
