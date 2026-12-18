"""Cliente da YouTube Data API v3 com rotação de chaves.

`load_api_keys` é a borda fina de I/O que substitui `google.colab.userdata.get`:
as chaves agora vêm de uma variável de ambiente (JSON com uma lista de strings).
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

import httplib2
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError

from ytcollector.progress import MILESTONE, ProgressTracker, format_duration

logger = logging.getLogger("ytcollector.api")

YOUTUBE_API_SERVICE_NAME = "youtube"
YOUTUBE_API_VERSION = "v3"

# A partir desta tentativa seguida sem sucesso, a falha é logada como ERROR (e não
# mais WARNING): deixou de ser um soluço de rede e virou indisponibilidade.
PERSISTENT_FAILURE_ATTEMPTS = 10

# HTTP 429 seguidos na mesma chave a partir dos quais o limite é tratado como
# diário (troca de chave), mesmo que a mensagem não diga "per day". Um limite por
# minuto já teria passado depois de algumas esperas de try_again_timeout.
RATE_LIMIT_ROTATE_ATTEMPTS = 3

# `reason` de erro que indica quota diária esgotada na chave atual.
_DAILY_QUOTA_REASONS = frozenset({"quotaExceeded", "dailyLimitExceeded"})

# `reason` e trechos de mensagem que indicam chave inutilizável (suspensa,
# inválida, API desativada no projeto, restrição de IP/referer). Não passa com o
# tempo: a chave sai da rotação até o fim da execução.
_KEY_UNUSABLE_REASONS = frozenset(
    {"keyInvalid", "keyExpired", "accessNotConfigured", "ipRefererBlocked", "serviceDisabled"}
)
_KEY_UNUSABLE_MESSAGES = ("has been suspended", "api key not valid", "api key expired")

# Métodos sem restrição de acesso por item: um 403 neles é problema da chave, não
# do alvo (ao contrário de, ex., commentThreads de um vídeo restrito).
_KEY_SCOPED_403_METHODS = frozenset({"youtube.search.list"})

# As quotas diárias zeram à meia-noite no horário do Pacífico. Com todas as chaves
# esgotadas, o coletor espera essa virada mais QUOTA_RESET_MARGIN de folga.
QUOTA_RESET_TZ = ZoneInfo("America/Los_Angeles")
QUOTA_RESET_MARGIN = timedelta(minutes=10)
# Todas esgotadas até QUOTA_RESET_GRACE depois da virada: provável atraso do Google
# para zerar a quota. Em vez de esperar a virada seguinte (~24h), tenta de novo em
# QUOTA_RESET_RETRY.
QUOTA_RESET_GRACE = timedelta(hours=1)
QUOTA_RESET_RETRY = timedelta(minutes=20)

# Parâmetros que identificam o alvo de uma requisição nas mensagens de erro.
_TARGET_PARAMS = ("id", "videoId", "parentId", "q")


def _describe_target(kwargs: dict[str, Any]) -> str:
    return " ".join(f"{name}={kwargs[name]!r}" for name in _TARGET_PARAMS if kwargs.get(name))


def _error_field(error: HttpError, *path: str | int) -> str:
    """Campo do corpo JSON do erro, ou "" se o corpo não for o JSON esperado
    (ex.: página HTML de um 502)."""
    try:
        value: Any = json.loads(error.content)
        for step in path:
            value = value[step]
        return str(value)
    except (ValueError, KeyError, IndexError, TypeError):
        return ""


def seconds_until_quota_reset(now: datetime) -> float:
    """Espera (s) até voltar a usar as chaves depois que todas esgotaram. `now` com fuso."""
    now_pt = now.astimezone(QUOTA_RESET_TZ)
    last_reset = now_pt.replace(hour=0, minute=0, second=0, microsecond=0)
    if now_pt - last_reset < QUOTA_RESET_GRACE:
        return QUOTA_RESET_RETRY.total_seconds()
    next_reset = last_reset + timedelta(days=1) + QUOTA_RESET_MARGIN
    # Em UTC: a subtração entre datetimes do mesmo fuso ignora a troca de horário de verão.
    return (next_reset.astimezone(timezone.utc) - now_pt.astimezone(timezone.utc)).total_seconds()


def _error_reason(error: HttpError) -> str:
    return _error_field(error, "error", "errors", 0, "reason")


def _error_message(error: HttpError) -> str:
    return _error_field(error, "error", "message")


class ApiKeysMissingError(Exception):
    """Nenhuma chave de API disponível na variável de ambiente configurada."""


class ApiKeysUnusableError(Exception):
    """Todas as chaves foram descartadas (suspensas, inválidas etc.)."""


def _key_unusable(status: int, reason: str, message: str) -> bool:
    lowered = message.lower()
    return status in (400, 403) and (
        reason in _KEY_UNUSABLE_REASONS or any(text in lowered for text in _KEY_UNUSABLE_MESSAGES)
    )


def load_api_keys(env_var: str = "YOUTUBE_API_KEYS") -> list[str]:
    """Lê uma lista JSON de chaves da YouTube Data API a partir de uma env var."""
    raw = os.environ.get(env_var)
    if not raw:
        raise ApiKeysMissingError(
            f"Variável de ambiente {env_var!r} não definida ou vazia. Defina-a com uma "
            'lista JSON de chaves, ex.: YOUTUBE_API_KEYS=\'["AIza...", "AIza..."]\''
        )
    try:
        keys = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ApiKeysMissingError(f"Variável de ambiente {env_var!r} não é um JSON válido") from exc
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys):
        raise ApiKeysMissingError(
            f"Variável de ambiente {env_var!r} deve ser uma lista JSON não vazia de strings"
        )
    return keys


class YouTubeAPIManager:
    """Rotaciona chaves ao esgotar quota e faz retry em falhas transitórias."""

    def __init__(
        self,
        keys: list[str],
        *,
        try_again_timeout: int = 60,
        tracker: ProgressTracker | None = None,
    ):
        if not keys:
            raise ApiKeysMissingError("Nenhuma chave da API disponível!")
        self.keys = keys
        self.try_again_timeout = try_again_timeout
        self.tracker = tracker or ProgressTracker()
        # Quantas vezes todas as chaves esgotaram e o coletor esperou a virada da
        # quota. A busca compara esse número antes e depois de paginar para refazer
        # do zero uma janela cuja paginação atravessou a espera (search.py).
        self.quota_waits = 0
        # Índices de chaves descartadas nesta execução (ver _KEY_UNUSABLE_*).
        self.unusable_keys: set[int] = set()
        self.current_key_index = -1
        self.youtube: Resource = self._next_client()

    def _usable_indexes(self) -> list[int]:
        return [i for i in range(len(self.keys)) if i not in self.unusable_keys]

    def _discard_current_key(self, method_id: str, detail: str) -> None:
        self.unusable_keys.add(self.current_key_index)
        logger.warning(
            "Chave %s/%s inutilizável (%s, %s); fora da rotação até o fim da execução. "
            "Restam %s chave(s) utilizáveis.",
            self.current_key_index + 1,
            len(self.keys),
            method_id,
            detail,
            len(self._usable_indexes()),
            extra=MILESTONE,
        )
        if not self._usable_indexes():
            raise ApiKeysUnusableError(
                f"Todas as {len(self.keys)} chaves estão inutilizáveis (suspensas, inválidas ou bloqueadas)."
            )

    def _redact(self, text: str) -> str:
        """Tira a chave atual do texto: o Google a repete em algumas mensagens de erro."""
        return text.replace(self.keys[self.current_key_index], "<chave>")

    def _next_client(self) -> Resource:
        usable = self._usable_indexes()
        following = [i for i in usable if i > self.current_key_index]
        if following:
            self.current_key_index = following[0]
        else:
            now = datetime.now().astimezone()
            timeout = seconds_until_quota_reset(now)
            wake_at = now + timedelta(seconds=timeout)
            logger.info(
                "Todas as %s chaves utilizáveis excederam a quota. Aguardando %s (até %s, depois da "
                "virada diária da quota à meia-noite no horário do Pacífico) para recomeçar pela chave %s.",
                len(usable),
                format_duration(timeout),
                wake_at.strftime("%Y-%m-%d %H:%M"),
                usable[0] + 1,
                extra=MILESTONE,
            )
            self.quota_waits += 1
            with self.tracker.waiting("quota esgotada em todas as chaves", timeout):
                time.sleep(timeout)
            self.current_key_index = usable[0]
        developer_key = self.keys[self.current_key_index]
        logger.info("Usando chave %s/%s", self.current_key_index + 1, len(self.keys), extra=MILESTONE)
        self.tracker.api_key_changed(self.current_key_index + 1, len(self.keys))
        return build(YOUTUBE_API_SERVICE_NAME, YOUTUBE_API_VERSION, developerKey=developer_key)

    def _wait_before_retry(self) -> None:
        with self.tracker.waiting("nova tentativa após erro na API", self.try_again_timeout):
            time.sleep(self.try_again_timeout)

    def make_api_request(self, method_func: Callable[..., Any], **kwargs: Any) -> dict | None:
        """Executa `method_func(self.youtube, **kwargs).execute()`, com rotação de
        chave em `quotaExceeded` e em limites diários (HTTP 429, ex.: as 100
        buscas/dia por projeto), e retry em erros transitórios."""
        target = _describe_target(kwargs)
        attempt = 0
        rate_limited = 0  # HTTP 429 seguidos na chave atual
        while True:
            attempt += 1
            method_id = "?"
            try:
                request = method_func(self.youtube, **kwargs)
                method_id = getattr(request, "methodId", None) or method_id
                logger.debug("request %s %s", method_id, kwargs)
                response = request.execute()
                # Só depois do sucesso: tentativas recusadas não consomem quota.
                self.tracker.api_request(method_id)
                return response
            except HttpError as e:
                razao = _error_reason(e)
                message = self._redact(_error_message(e))
                detail = f"motivo={razao!r}" + (f": {message[:200]}" if message else "")
                if e.resp.status == 429:
                    rate_limited += 1
                if _key_unusable(e.resp.status, razao, message):
                    self._discard_current_key(method_id, detail)
                    rate_limited = 0
                    self.youtube = self._next_client()
                    continue
                if e.resp.status == 403 and method_id in _KEY_SCOPED_403_METHODS:
                    # 403 sem causa conhecida num método sem restrição por item:
                    # tenta a próxima chave em vez de pular a janela.
                    logger.warning(
                        "HTTP 403 (%s) em %s %s na chave %s/%s; trocando de chave.",
                        detail,
                        method_id,
                        target,
                        self.current_key_index + 1,
                        len(self.keys),
                    )
                    rate_limited = 0
                    self.youtube = self._next_client()
                    continue
                # A quota de buscas (100/dia por projeto) volta como HTTP 429
                # rateLimitExceeded, igual a um limite por minuto; o que separa os
                # dois é a mensagem ou o 429 persistir entre as esperas.
                if (
                    razao in _DAILY_QUOTA_REASONS
                    or "per day" in message.lower()
                    or rate_limited >= RATE_LIMIT_ROTATE_ATTEMPTS
                ):
                    logger.info(
                        "Quota excedida na chave %s/%s (%s, HTTP %s, %s); trocando de chave.",
                        self.current_key_index + 1,
                        len(self.keys),
                        method_id,
                        e.resp.status,
                        detail,
                        extra=MILESTONE,
                    )
                    self.tracker.api_quota_exceeded()
                    rate_limited = 0
                    self.youtube = self._next_client()
                elif razao == "commentsDisabled":
                    logger.info("Comentários desabilitados (%s).", target)
                    raise
                elif e.resp.status == 403:
                    logger.warning(
                        "Acesso restrito (HTTP 403, %s) em %s %s; pulando.", detail, method_id, target
                    )
                    return None
                else:
                    logger.log(
                        logging.ERROR if attempt >= PERSISTENT_FAILURE_ATTEMPTS else logging.WARNING,
                        "Erro HTTP %s (%s) em %s %s, tentativa %s; nova tentativa em %ss.",
                        e.resp.status,
                        detail,
                        method_id,
                        target,
                        attempt,
                        self.try_again_timeout,
                    )
                    self._wait_before_retry()
            except (OSError, httplib2.HttpLib2Error) as e:
                # Rede: timeout, conexão recusada/resetada, DNS, SSL.
                logger.log(
                    logging.ERROR if attempt >= PERSISTENT_FAILURE_ATTEMPTS else logging.WARNING,
                    "Falha de rede em %s %s (%s: %s), tentativa %s; nova tentativa em %ss.",
                    method_id,
                    target,
                    type(e).__name__,
                    e,
                    attempt,
                    self.try_again_timeout,
                )
                self._wait_before_retry()
            except Exception:
                logger.exception(
                    "Erro inesperado em %s %s, tentativa %s; nova tentativa em %ss.",
                    method_id,
                    target,
                    attempt,
                    self.try_again_timeout,
                )
                self._wait_before_retry()
