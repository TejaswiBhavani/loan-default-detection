import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        folder = ROOT / "data"
        folder.mkdir(exist_ok=True)
        return f"sqlite:///{(folder / 'loanpredict.db').as_posix()}"
    # Hosts hand out postgres:// or postgresql://; SQLAlchemy also needs to know the driver.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


SESSION_DAYS = 14
GUEST_HOURS = 24
MAX_UPLOAD_BYTES = 2_000_000
MAX_ROWS = 5_000
FRONTEND = Path(os.environ.get("FRONTEND_DIR", ROOT / "frontend" / "dist"))
