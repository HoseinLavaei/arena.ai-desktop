"""arena-cli.spec must bundle every module the app can import at run time."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _hidden_imports():
    tree = ast.parse((ROOT / "arena-cli.spec").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg == "hiddenimports":
            return {item.value for item in node.value.elts}
    raise AssertionError("hiddenimports not found in arena-cli.spec")


def test_every_arena_module_is_listed():
    modules = set()
    for path in (ROOT / "arena").rglob("*.py"):
        parts = list(path.relative_to(ROOT).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        modules.add(".".join(parts))
    assert modules - _hidden_imports() == set()


def test_exe_is_not_upx_packed():
    assert "upx=False" in (ROOT / "arena-cli.spec").read_text(encoding="utf-8")
