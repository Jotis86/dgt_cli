from __future__ import annotations

from pathlib import Path

import typer

from dgt.cli import app

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "dgt" / "SKILL.md"


def cli_commands() -> set[str]:
    command = typer.main.get_command(app)
    return set(getattr(command, "commands", {}))


def test_skill_documents_every_command():
    text = SKILL.read_text("utf-8")
    missing = sorted(name for name in cli_commands() if f"dgt {name}" not in text)
    assert not missing, f"la skill no documenta: {', '.join(missing)}"


def test_skill_mentions_exit_codes_and_zbe_caveat():
    text = SKILL.read_text("utf-8").casefold()
    assert "código" in text or "codigo" in text
    assert "depende" in text
    assert "residentes" in text


def test_skill_does_not_document_removed_commands():
    text = SKILL.read_text("utf-8")
    assert "dgt parkings" not in text
