"""Classificação Short vs. vídeo regular (RV), metodologia de Violot et al. (2024).

A API v3 não informa se um vídeo é Short. A autoridade final de classificação é um
GET a youtube.com/shorts/<id> sem seguir redirecionamento: HTTP 200 na própria URL
= Short; redirect (30x) para /watch?v=<id> = RV.

Na coleta v2, cada vídeo novo é classificado nesta ordem (`classify_item`):
1. cache da v1 (`reuse.py`), sem GET;
2. duração acima de SHORTS_MAX_DURATION_SECONDS: RV, sem GET;
3. GET em /shorts/<id>.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Literal

import requests

logger = logging.getLogger("ytcollector.classify")

Classification = Literal["short", "rv", "unknown"]

# Limite real de duração de um Short: 3 minutos. Usamos 4 minutos (240s) como margem
# de segurança GENEROSA de propósito no atalho de classificação por duração, para
# nunca perder um Short por um corte apertado demais. Abaixo disso, quem decide é o GET.
SHORTS_MAX_DURATION_SECONDS = 4 * 60

METHOD_CACHE_V1 = "cache_v1"
METHOD_DURATION = "duration"
METHOD_HTTP = "http"

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_DURATION_RE = re.compile(
    r"P(?:(?P<days>\d+)D)?T?(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?"
)


def parse_iso8601_duration_to_seconds(duration: str | None) -> int:
    """Converte uma duração ISO 8601 (ex.: 'PT1M30S') em segundos.

    Retorna 0 se vazia/None/não reconhecida. Função pura.
    """
    if not duration:
        return 0
    m = _DURATION_RE.fullmatch(duration)
    if not m:
        return 0
    partes = m.groupdict(default="0")
    return (
        int(partes["days"]) * 86400
        + int(partes["hours"]) * 3600
        + int(partes["minutes"]) * 60
        + int(partes["seconds"])
    )


@dataclass
class ClassificationStats:
    """Contagem das classificações por GET de uma execução."""

    short: int = field(default=0)
    rv: int = field(default=0)
    unknown: int = field(default=0)

    def register(self, resultado: Classification, video_id: str) -> None:
        setattr(self, resultado, getattr(self, resultado) + 1)
        if resultado == "unknown":
            # "unknown" é explícito, nunca um chute: sem certeza da classificação, o
            # vídeo fica sem formato até ser reclassificado com sucesso.
            logger.warning(
                "%s: classificação indefinida (unknown). Total nesta execução: "
                "unknown=%s (short=%s, rv=%s). Uma taxa alta de unknown pode indicar "
                "bloqueio de IP/anti-bot.",
                video_id,
                self.unknown,
                self.short,
                self.rv,
            )


def check_short(
    video_id: str,
    stats: ClassificationStats,
    *,
    max_tentativas: int = 3,
    timeout: int = 15,
) -> tuple[Classification, int | None]:
    """Classifica um vídeo como 'short', 'rv' ou 'unknown' via GET sem redirect a
    youtube.com/shorts/<id>. Devolve também o status HTTP da última tentativa
    (None se não houve resposta). Esse GET é a autoridade final."""
    url = f"https://www.youtube.com/shorts/{video_id}"
    headers = {"User-Agent": _USER_AGENT}
    last_status: int | None = None

    for tentativa in range(1, max_tentativas + 1):
        resp = None
        try:
            resp = requests.get(url, headers=headers, allow_redirects=False, timeout=timeout)
        except requests.exceptions.Timeout:
            logger.info("%s: timeout na tentativa %s/%s.", video_id, tentativa, max_tentativas)
        except requests.exceptions.RequestException as e:
            logger.info(
                "%s: erro de conexão (%s) na tentativa %s/%s.", video_id, e, tentativa, max_tentativas
            )

        if resp is not None:
            last_status = resp.status_code
            if resp.status_code == 200:
                stats.register("short", video_id)
                return "short", last_status
            if resp.status_code in (301, 302, 303, 307, 308):
                location = resp.headers.get("Location", "")
                if "/watch" in location:
                    stats.register("rv", video_id)
                    return "rv", last_status
                logger.info("%s: redirect inesperado para '%s'.", video_id, location)
            elif resp.status_code in (403, 429):
                logger.warning(
                    "%s: HTTP %s (possível bloqueio anti-bot) na tentativa %s/%s.",
                    video_id,
                    resp.status_code,
                    tentativa,
                    max_tentativas,
                )
            else:
                logger.info(
                    "%s: HTTP inesperado %s na tentativa %s/%s.",
                    video_id,
                    resp.status_code,
                    tentativa,
                    max_tentativas,
                )

        if tentativa < max_tentativas:
            time.sleep(2)

    stats.register("unknown", video_id)
    return "unknown", last_status


def is_short(video_id: str, stats: ClassificationStats, **kwargs) -> Classification:
    """Só o rótulo de `check_short`."""
    return check_short(video_id, stats, **kwargs)[0]


@dataclass(frozen=True)
class ClassificationResult:
    format: Classification
    method: str  # METHOD_CACHE_V1, METHOD_DURATION ou METHOD_HTTP
    http_status: int | None = None


def classify_item(
    video_id: str,
    duration_seconds: int,
    cache: dict[str, str],
    stats: ClassificationStats,
    *,
    http_check: Callable[[str, ClassificationStats], tuple[Classification, int | None]] = check_short,
) -> ClassificationResult:
    """Classifica um vídeo novo: cache da v1, depois duração, depois GET."""
    cached = cache.get(video_id)
    if cached in ("short", "rv"):
        return ClassificationResult(cached, METHOD_CACHE_V1)
    if duration_seconds > SHORTS_MAX_DURATION_SECONDS:
        return ClassificationResult("rv", METHOD_DURATION)
    label, status = http_check(video_id, stats)
    return ClassificationResult(label, METHOD_HTTP, status)
