"""
Devolve ao sistema a memoria que as fotos ocuparam.

No Linux (glibc) a memoria liberada pelo Pillow pode ficar presa no processo: uma foto grande fazia o servidor
passar de 230 para 380 MB ate o proximo restart, e o Railway cobra memoria parada. Fora do Linux nao faz nada.
"""
import asyncio
import ctypes
import gc
import sys
from collections.abc import AsyncIterator


def devolver_memoria() -> bool:
    """True se pediu a devolucao. Nunca levanta erro."""
    if not sys.platform.startswith("linux"):
        return False
    try:
        gc.collect()
        ctypes.CDLL("libc.so.6").malloc_trim(0)
        return True
    except (OSError, AttributeError):
        return False


async def soltar_memoria_no_fim() -> AsyncIterator[None]:
    """Dependencia da rota: roda depois do atendimento, com ou sem erro."""
    try:
        yield
    finally:
        await asyncio.to_thread(devolver_memoria)
