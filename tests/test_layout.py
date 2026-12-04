"""Unit tests for the repository layout: each demo writes where the README says it does."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMOS = sorted((ROOT / "demos").glob("demo[0-9]_*.py"))


def output_dir(module: Path) -> str:
    """The literal passed to `OUT = Path(...)`, read without importing the module."""
    for node in ast.parse(module.read_text(encoding="utf-8")).body:
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "OUT" for t in node.targets)
            and isinstance(node.value, ast.Call)
        ):
            return node.value.args[0].value
    raise AssertionError(f"{module.name} defines no OUT = Path(...)")


def test_there_are_six_demos() -> None:
    assert len(DEMOS) == 6, [d.name for d in DEMOS]


def test_each_demo_writes_to_a_folder_named_after_it() -> None:
    for module in DEMOS:
        assert output_dir(module) == f"assets/{module.stem}", module.name


def test_each_demo_folder_exists_and_holds_artefacts() -> None:
    for module in DEMOS:
        folder = ROOT / "assets" / module.stem
        assert folder.is_dir(), folder
        assert any(folder.glob("*.txt")), f"{folder} has no artefact"
