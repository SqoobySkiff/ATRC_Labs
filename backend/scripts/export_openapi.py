import json
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_ROOT.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app

def main() -> None:
    out_path = REPO_ROOT / "docs" / "api" / "openapi.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    schema = app.openapi()
    out_path.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OpenAPI специфікацію збережено: {out_path} ({len(schema.get('paths', {}))} шляхів)")

if __name__ == "__main__":
    main()
