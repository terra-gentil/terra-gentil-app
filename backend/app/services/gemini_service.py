"""
Serviço de integração com Google Gemini.

Responsável por enviar imagens de plantas e receber diagnósticos estruturados.
"""
from __future__ import annotations

import json
import logging
import time
from io import BytesIO

import google.generativeai as genai
from PIL import Image

from app.core.config import settings
from app.prompts.diagnostico_v1 import PROMPT_DIAGNOSTICO_V1
from app.schemas.diagnostico import DiagnosticoResponse

logger = logging.getLogger(__name__)


class GeminiServiceError(Exception):
    """Erro genérico do GeminiService."""


class GeminiInvalidResponseError(GeminiServiceError):
    """Gemini retornou resposta que não é JSON válido ou não bate com schema."""


class GeminiQuotaError(GeminiServiceError):
    """Limite de uso (cota) do Gemini atingido."""


class GeminiTimeoutError(GeminiServiceError):
    """Gemini demorou mais que o limite de tempo."""


# Limite de tempo de uma chamada ao Gemini. Sem isso a biblioteca pode ficar minutos
# esperando e tentando de novo quando bate o limite por minuto.
GEMINI_TIMEOUT_S = 45

# Lado maior da foto enviada ao Gemini
LADO_MAXIMO_PX = 2048

# Acrescentado ao prompt v1 quando chegam outros angulos da mesma planta
NOTA_VARIAS_FOTOS = (
    "\n\nAs imagens a seguir são {n} fotos da MESMA planta, em ângulos diferentes. "
    "A primeira é a principal. Faça um único diagnóstico juntando o que todas mostram."
)


def _abrir_imagem(image_bytes: bytes) -> Image.Image:
    try:
        pil_image = Image.open(BytesIO(image_bytes))
        pil_image.verify()
        img = Image.open(BytesIO(image_bytes))
        if max(img.size) > LADO_MAXIMO_PX:
            # O SDK recomprime a imagem em WebP sem perda: com foto de celular inteira, custava centenas de MB
            formato = img.format
            img.thumbnail((LADO_MAXIMO_PX, LADO_MAXIMO_PX), Image.Resampling.LANCZOS)
            img.format = formato
        return img
    except Exception as exc:
        raise GeminiServiceError(f"Imagem invalida ou corrompida: {exc}") from exc


def _classificar_erro(exc: Exception) -> GeminiServiceError:
    nome = type(exc).__name__
    texto = str(exc)
    if nome == "ResourceExhausted" or "429" in texto or "quota" in texto.lower():
        return GeminiQuotaError(f"Cota do Gemini esgotada: {exc}")
    if nome in ("DeadlineExceeded", "RetryError", "TimeoutError") or "deadline" in texto.lower():
        return GeminiTimeoutError(f"Gemini demorou demais: {exc}")
    return GeminiServiceError(f"Falha ao chamar Gemini: {exc}")


DIAGNOSTICO_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "eh_planta": {"type": "boolean"},
        "especie_identificada": {"type": "string"},
        "nome_popular": {"type": "string"},
        "confianca": {"type": "number"},
        "estado_saude": {
            "type": "string",
            "enum": ["saudavel", "atencao", "doente", "critico", "nao_aplicavel"],
        },
        "toxica_para_pets": {"type": "boolean"},
        "toxicidade_detalhes": {"type": "string"},
        "nivel_luz": {
            "type": "string",
            "enum": ["sol_pleno", "meia_sombra", "indireta_brilhante", "sombra", "nao_aplicavel"],
        },
        "rega_dias": {"type": "integer"},
        "rega_condicao": {"type": "string"},
        "temperatura_ideal": {"type": "string"},
        "nivel_dificuldade": {
            "type": "string",
            "enum": ["facil", "medio", "dificil", "nao_aplicavel"],
        },
        "luz_porcentagem": {"type": "integer"},
        "luz_veredito": {"type": "string"},
        "diagnostico_titulo": {"type": "string"},
        "diagnostico_explicacao": {"type": "string"},
        "problemas_detectados": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "descricao": {"type": "string"},
                    "gravidade": {"type": "string"},
                    "causa_provavel": {"type": "string"},
                },
                "required": ["descricao", "gravidade", "causa_provavel"],
            },
        },
        "plano_tratamento": {"type": "string"},
        "plano_timeline": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "etapa": {"type": "string"},
                    "acao": {"type": "string"},
                },
                "required": ["etapa", "acao"],
            },
        },
        "precisa_retorno": {"type": "boolean"},
        "mensagem_retorno": {"type": "string"},
    },
    "required": [
        "eh_planta",
        "especie_identificada",
        "nome_popular",
        "confianca",
        "estado_saude",
        "toxica_para_pets",
        "toxicidade_detalhes",
        "nivel_luz",
        "rega_dias",
        "rega_condicao",
        "temperatura_ideal",
        "nivel_dificuldade",
        "luz_porcentagem",
        "luz_veredito",
        "diagnostico_titulo",
        "diagnostico_explicacao",
        "problemas_detectados",
        "plano_tratamento",
        "plano_timeline",
        "precisa_retorno",
        "mensagem_retorno",
    ],
}


class GeminiService:
    def __init__(self) -> None:
        if not settings.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY nao configurada.")
        genai.configure(api_key=settings.GEMINI_API_KEY)
        self.model_name = settings.GEMINI_MODEL
        self.model = genai.GenerativeModel(self.model_name)
        logger.info("GeminiService inicializado com modelo %s", self.model_name)

    def hello(self) -> str:
        response = self.model.generate_content(
            "Responda em portugues: diga apenas 'Ola do Terra Gentil, conectado ao Gemini'."
        )
        return response.text.strip()

    def diagnosticar(
        self,
        image_bytes: bytes,
        tentativas: int = 2,
        fotos_extras: list[bytes] | None = None,
    ) -> DiagnosticoResponse:
        """
        tentativas=1 quando o Gemini e reserva do Claude, para caber no tempo da rota.
        fotos_extras: outros angulos da mesma planta, enviados no mesmo pedido.
        """
        start = time.time()

        pil_image = _abrir_imagem(image_bytes)
        extras = [_abrir_imagem(b) for b in (fotos_extras or [])]
        prompt = PROMPT_DIAGNOSTICO_V1
        if extras:
            prompt += NOTA_VARIAS_FOTOS.format(n=len(extras) + 1)

        logger.info(
            "Enviando imagem ao Gemini: formato=%s tamanho=%sx%s bytes=%s",
            pil_image.format,
            pil_image.width,
            pil_image.height,
            len(image_bytes),
        )

        generation_config = genai.types.GenerationConfig(
            response_mime_type="application/json",
            response_schema=DIAGNOSTICO_JSON_SCHEMA,
            max_output_tokens=16384,
            temperature=0.7,
        )

        last_error = None
        for attempt in range(tentativas):
            try:
                response = self.model.generate_content(
                    [prompt, pil_image, *extras],
                    generation_config=generation_config,
                    request_options={"timeout": GEMINI_TIMEOUT_S, "retry": None},
                )
            except Exception as exc:
                raise _classificar_erro(exc) from exc

            elapsed_ms = int((time.time() - start) * 1000)
            raw_text = response.text.strip()

            logger.info(
                "Gemini respondeu em %sms com %s chars (tentativa %s)",
                elapsed_ms,
                len(raw_text),
                attempt + 1,
            )

            try:
                data = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                logger.error(
                    "JSON truncado do Gemini (primeiros 2000 chars): %s",
                    raw_text[:2000],
                )
                logger.warning("Tentativa %s falhou: %s", attempt + 1, exc)
                last_error = exc
                if attempt + 1 < tentativas:
                    logger.info("Retry automatico...")
                    continue
                raise GeminiInvalidResponseError(
                    f"Gemini retornou resposta fora do formato esperado: {exc}"
                ) from exc

            try:
                return DiagnosticoResponse(**data)
            except Exception as exc:
                logger.error("Resposta nao bate com schema: %s", data)
                logger.warning("Tentativa %s falhou: %s", attempt + 1, exc)
                last_error = exc
                if attempt + 1 < tentativas:
                    logger.info("Retry automatico...")
                    continue
                raise GeminiInvalidResponseError(
                    f"Resposta do Gemini nao bate com o schema: {exc}"
                ) from exc

        raise GeminiInvalidResponseError(
            f"Falha apos {tentativas} tentativas: {last_error}"
        )
