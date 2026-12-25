import json

from app.config import BACKEND_DIR
from app.main import app


def main() -> None:
    target = BACKEND_DIR.parent / "contracts" / "backend.openapi.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
