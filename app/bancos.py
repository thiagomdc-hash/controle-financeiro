"""Lista dos bancos do Brasil, com nome, código e ícone. Vem com o app e se atualiza uma vez por semana.

Fonte: pacote público logos-bancos-br (MIT), que junta a lista do Banco Central e os ícones que os bancos publicam no Open Finance.
Os ícones são marcas dos bancos e servem só para identificar cada um. O app guarda uma cópia: o navegador nunca fala com a fonte.
"""
import base64
import binascii
import hashlib
import io
import json
import logging
import re
import tarfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .banco import normalizar

log = logging.getLogger("uvicorn.error")
FONTE = "https://registry.npmjs.org/logos-bancos-br/latest"
ARQUIVO = "bancos.zip"
DO_APP = Path(__file__).parent / ARQUIVO
SEMANA, TENTAR_DE_NOVO = timedelta(days=7), timedelta(hours=6)
PACOTE_MAXIMO, ICONE_MAXIMO, BANCOS_MINIMO = 20_000_000, 300_000, 300
PNG = b"\x89PNG\r\n\x1a\n"
# instituições que a pessoa pode ter e que não estão na lista do Banco Central
OUTRAS = [dict(id=i, codigo="", nome=n, oficial=o, popular=True, icone=False) for i, n, o in (
    ("rico", "Rico", "Corretora do grupo XP"), ("clear", "Clear", "Corretora do grupo XP"),
    ("brasilprev", "BrasilPrev", "Previdência do Banco do Brasil"), ("binance", "Binance", "Corretora de criptomoedas"))]

_lista: dict[str, dict] = {}
_icones: dict[str, bytes] = {}
_nomes: dict[str, str] = {}
_tentativa: datetime | None = None


def _ler(arquivo: Path) -> tuple[dict, dict]:
    with zipfile.ZipFile(arquivo) as z:
        lista = {b["id"]: b for b in json.loads(z.read("bancos.json"))}
        return lista, {i: z.read(f"{i}.png") for i, b in lista.items() if b["icone"]}


def _usar(lista: dict, icones: dict) -> None:
    global _lista, _icones, _nomes
    todas = lista | {b["id"]: b for b in OUTRAS}
    nomes = {}
    for b in sorted(todas.values(), key=lambda b: not b["popular"]):
        nomes.setdefault(normalizar(b["nome"]), b["id"])
    _lista, _icones, _nomes = todas, icones, nomes


def carregar(pasta: Path | None) -> None:
    """A lista guardada pela última atualização ou, sem ela, a que veio com o app."""
    global _tentativa
    _tentativa = None
    lista, icones = _ler(DO_APP)
    if pasta and (pasta / ARQUIVO).exists():
        try:
            nova, novos = _ler(pasta / ARQUIVO)
            lista, icones = lista | nova, icones | novos
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
            log.warning("A lista de bancos guardada estava com defeito. O app usa a que veio com ele.")
    _usar(lista, icones)


def listar() -> list[dict]:
    return list(_lista.values())


def icone(id_: str) -> bytes | None:
    return _icones.get(id_)


def nome(id_: str) -> str:
    """Banco fora da lista é guardado pelo próprio nome."""
    return _lista[id_]["nome"] if id_ in _lista else id_


def achar(texto: str) -> str:
    texto = " ".join(texto.split())
    return texto if texto in _lista else _nomes.get(normalizar(texto), texto)


# ---------- atualização ----------

def _pedir(url: str) -> bytes:
    with httpx.stream("GET", url, timeout=30, headers={"User-Agent": "FinUP/1.0"}) as r:
        r.raise_for_status()
        conteudo = b""
        for parte in r.iter_bytes():
            conteudo += parte
            if len(conteudo) > PACOTE_MAXIMO:
                raise ValueError("pacote grande demais")
        return conteudo


def _abrir_pacote(tgz: bytes) -> tuple[dict, dict]:
    """Lê só os arquivos que interessam, sem gravar nada do pacote no disco."""
    banks, imagens = None, {}
    with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as t:
        for m in t:
            if not m.isfile():
                continue
            if m.name == "package/data/bancos.json" and m.size < PACOTE_MAXIMO:
                banks = json.loads(t.extractfile(m).read())["banks"]
            elif (achado := re.fullmatch(r"package/logos/png/([0-9]{8})\.png", m.name)) and m.size <= ICONE_MAXIMO:
                imagem = t.extractfile(m).read()
                if imagem.startswith(PNG):
                    imagens[achado[1]] = imagem
    lista, icones = {}, {}
    for b in banks or []:
        id_, popular = str(b["ispb"]), b.get("displayName")
        if not re.fullmatch(r"[0-9]{8}", id_):
            continue
        do_banco = re.fullmatch(r"logos/png/([0-9]{8})\.png", (b.get("logo") or {}).get("png") or "")
        if do_banco and do_banco[1] in imagens:
            icones[id_] = imagens[do_banco[1]]
        lista[id_] = dict(id=id_, codigo=b.get("compe") or "", nome=" ".join(str(popular or b.get("shortName") or b["name"]).split())[:60],
                          oficial=" ".join(str(b["name"]).split())[:200], popular=bool(popular), icone=id_ in icones)
    if len(lista) < BANCOS_MINIMO:
        raise ValueError("a lista veio incompleta")
    return lista, icones


def _guardar(destino: Path, versao: str, lista: dict, icones: dict) -> None:
    parcial = destino.with_suffix(".parcial")
    with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED) as z:
        z.comment = versao.encode()[:100]
        z.writestr("bancos.json", json.dumps(list(lista.values()), ensure_ascii=False, separators=(",", ":")))
        for i, imagem in icones.items():
            z.writestr(f"{i}.png", imagem)
    parcial.replace(destino)


def baixar(pedir=_pedir) -> tuple[str, dict, dict]:
    ficha = json.loads(pedir(FONTE))
    endereco, selo = ficha["dist"]["tarball"], ficha["dist"]["integrity"]
    partes = urlsplit(endereco)
    if (partes.scheme, partes.hostname) != ("https", "registry.npmjs.org"):
        raise ValueError("o pacote veio de outro endereço")
    tgz = pedir(endereco)
    if "sha512-" + base64.b64encode(hashlib.sha512(tgz).digest()).decode() != selo:
        raise ValueError("o pacote chegou diferente do publicado")
    return str(ficha["version"]), *_abrir_pacote(tgz)


def atualizar(pasta: Path, pedir=_pedir) -> None:
    """Uma vez por semana. Se falhar, a lista que já existe continua valendo."""
    global _tentativa
    agora, destino = datetime.now(timezone.utc), pasta / ARQUIVO
    if destino.exists() and agora - datetime.fromtimestamp(destino.stat().st_mtime, timezone.utc) < SEMANA:
        return
    if _tentativa and agora - _tentativa < TENTAR_DE_NOVO:
        return
    _tentativa = agora
    versao, lista, icones = baixar(pedir)
    antigas = {i: b for i, b in _lista.items() if i not in {o["id"] for o in OUTRAS}}
    lista = antigas | {i: b | dict(icone=b["icone"] or i in _icones) for i, b in lista.items()}  # banco ou ícone que sumiu da fonte continua nas contas de quem usa
    icones = _icones | icones
    _guardar(destino, versao, lista, icones)
    _usar(lista, icones)


def conferir_imagem(texto: str) -> str:
    """Ícone que a própria pessoa enviou: só PNG, já reduzido pela tela."""
    comeco, conteudo = "data:image/png;base64,", b""
    if texto.startswith(comeco):
        try:
            conteudo = base64.b64decode(texto[len(comeco):], validate=True)
        except (binascii.Error, ValueError):
            pass
    if not conteudo.startswith(PNG) or len(conteudo) > 80_000:
        raise ValueError
    return texto


if __name__ == "__main__":  # refaz o arquivo que vem com o app: python -m app.bancos
    _guardar(DO_APP, *baixar())
else:
    carregar(None)
