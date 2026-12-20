import ast
import sys
from pathlib import Path

ALLOWED = {"ai_selector", "fastapi", "starlette", "pydantic", "httpx"} | set(sys.stdlib_module_names)


def test_module_does_not_import_app_code():
    for path in (Path(__file__).parents[1] / "ai_selector").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module]
            for name in names:
                assert name.split(".")[0] in ALLOWED, f"{path.name}: {name}"
