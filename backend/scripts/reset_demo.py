"""一键重置 Demo 数据库：删库 → 建表 → 灌种子任务。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.models import Base  # noqa: E402
from scripts.seed import seed_tasks  # noqa: E402


def main() -> None:
    url = get_settings().database_url
    if url.startswith("sqlite:///"):
        db_file = Path(url.removeprefix("sqlite:///"))
        engine.dispose()
        if db_file.exists():
            db_file.unlink()
            print(f"removed {db_file}")
        else:
            print(f"no database file at {db_file}")
    else:
        print("非 SQLite 数据库，跳过删库，仅重建缺失表并刷新种子数据")

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        tasks = seed_tasks(db)
    print(f"reset done, {len(tasks)} tasks ready")


if __name__ == "__main__":
    main()
