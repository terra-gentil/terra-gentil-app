"""Regressao (01/01/2027): foto grande era aberta inteira e o servidor ficava com 150 MB presos ate o restart."""
import io

import pytest
from PIL import Image

from app.routes import diagnostico
from app.services import claude_service, gemini_service, memoria


def _foto(largura: int, altura: int, formato: str = "JPEG", orientacao: int | None = None) -> bytes:
    buf = io.BytesIO()
    exif = Image.Exif()
    if orientacao:
        exif[274] = orientacao
    Image.new("RGB", (largura, altura), (0, 128, 0)).save(buf, format=formato, exif=exif)
    return buf.getvalue()


def test_claude_decodifica_jpeg_grande_ja_reduzido(monkeypatch):
    abertos = []
    original = claude_service.ImageOps.exif_transpose
    monkeypatch.setattr(
        claude_service.ImageOps, "exif_transpose", lambda img: abertos.append(img.size) or original(img)
    )
    _, tamanho, final = claude_service.preparar_imagem(_foto(8000, 6000))
    assert tamanho == (8000, 6000)  # o log continua com o tamanho de verdade
    assert final == (1568, 1176)
    assert abertos[0][0] <= 4000  # nunca os 8000 px inteiros


def test_claude_mantem_a_orientacao_da_foto():
    _, _, final = claude_service.preparar_imagem(_foto(8000, 6000, orientacao=6))
    assert final == (1176, 1568)


@pytest.mark.parametrize("formato", ["JPEG", "PNG", "WEBP"])
def test_gemini_recebe_foto_reduzida(formato):
    img = gemini_service._abrir_imagem(_foto(4000, 3000, formato))
    assert img.size == (2048, 1536)
    assert img.format == formato


def test_gemini_nao_mexe_em_foto_pequena():
    assert gemini_service._abrir_imagem(_foto(800, 600)).size == (800, 600)


def test_rota_devolve_memoria_no_fim():
    rota = next(r for r in diagnostico.router.routes if r.path.endswith("/diagnostico"))
    assert memoria.soltar_memoria_no_fim in [d.dependency for d in rota.dependencies]


def test_devolver_memoria_nunca_quebra(monkeypatch):
    monkeypatch.setattr(memoria.sys, "platform", "linux")
    monkeypatch.setattr(memoria.ctypes, "CDLL", lambda _: (_ for _ in ()).throw(OSError("sem glibc")))
    assert memoria.devolver_memoria() is False
