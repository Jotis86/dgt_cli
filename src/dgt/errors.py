"""Errores tipados y códigos de salida.

Errores a stderr como {"error": {...}}; stdout solo lleva el resultado. Los códigos son estables
para que un script pueda distinguir "no existe" de "la fuente falla".
"""

from __future__ import annotations

from typing import Any

EXIT_INTERNAL = 1
EXIT_USAGE = 2
EXIT_NOT_FOUND = 4
EXIT_UPSTREAM = 5
EXIT_API_CHANGED = 7


class DgtError(Exception):
    error_type = "internal"
    exit_code = EXIT_INTERNAL

    def __init__(
        self,
        message: str,
        *,
        http_status: int | None = None,
        code: str | int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status
        self.code = str(code) if code is not None else None
        self.extra = extra or {}

    def to_payload(self) -> dict[str, Any]:
        error: dict[str, Any] = {
            "type": self.error_type,
            "message": self.message,
            "exit_code": self.exit_code,
        }
        if self.http_status is not None:
            error["http_status"] = self.http_status
        if self.code is not None:
            error["code"] = self.code
        error.update(self.extra)
        return {"error": error}


class UsageError(DgtError):
    error_type = "usage"
    exit_code = EXIT_USAGE


class NotFoundError(DgtError):
    error_type = "not_found"
    exit_code = EXIT_NOT_FOUND


class BlockedError(DgtError):
    error_type = "blocked"
    exit_code = EXIT_UPSTREAM

    def __init__(
        self,
        message: str = "la fuente bloqueó la petición (bot protection o rate limit); espera un poco",
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)


class UpstreamError(DgtError):
    error_type = "upstream_unavailable"
    exit_code = EXIT_UPSTREAM

    def __init__(
        self,
        message: str = "la fuente no está disponible, ha caducado o ha devuelto un error; inténtalo más tarde",
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)


class OfflineError(UpstreamError):
    def __init__(
        self,
        message: str = "modo offline: no hay una copia en cache para este dato",
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)


class ApiChangedError(DgtError):
    error_type = "api_changed"
    exit_code = EXIT_API_CHANGED

    def __init__(
        self,
        message: str = "la fuente ha devuelto un formato inesperado; puede haber cambiado",
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)


class InternalError(DgtError):
    error_type = "internal"
    exit_code = EXIT_INTERNAL
