"""CLI en JSON para datos públicos de la DGT."""

from importlib.metadata import PackageNotFoundError, version


def package_version() -> str | None:
    try:
        return version("dgt-cli")
    except PackageNotFoundError:
        return None
