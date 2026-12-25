"""把 data/tasks_seed.json 导入数据库（可重复执行，按 code 幂等 upsert）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db import SessionLocal, engine  # noqa: E402
from app.models import Base, Task, TaskDependency, TaskVariant  # noqa: E402

SEED_PATH = ROOT / "data" / "tasks_seed.json"


def seed_tasks(db: Session, seed_path: Path = SEED_PATH) -> list[Task]:
    data = json.loads(seed_path.read_text(encoding="utf-8"))
    interest = data.get("interest", "gardening")
    existing = {task.code: task for task in db.scalars(select(Task))}
    tasks: dict[str, Task] = {}

    for spec in data["tasks"]:
        task = existing.get(spec["code"])
        if task is None:
            task = Task(
                code=spec["code"],
                interest=interest,
                title=spec["title"],
                skill_point=spec["skill_point"],
                action_text=spec["action_text"],
                criteria_text=spec["criteria_text"],
                difficulty=spec["difficulty"],
                min_minutes=spec["min_minutes"],
                requires_balcony=1 if spec["requires_balcony"] else 0,
                sort_order=spec["sort_order"],
                status="APPROVED",
                reviewed_by="seed",
            )
            db.add(task)
        task.interest = interest
        task.title = spec["title"]
        task.skill_point = spec["skill_point"]
        task.action_text = spec["action_text"]
        task.criteria_text = spec["criteria_text"]
        task.materials_json = list(spec.get("materials", []))
        task.difficulty = spec["difficulty"]
        task.min_minutes = spec["min_minutes"]
        task.requires_balcony = 1 if spec["requires_balcony"] else 0
        task.sort_order = spec["sort_order"]
        task.status = "APPROVED"
        db.flush()
        tasks[task.code] = task

        variants = {
            variant.variant_no: variant
            for variant in db.scalars(select(TaskVariant).where(TaskVariant.task_id == task.id))
        }
        for v_spec in spec.get("variants", []):
            variant = variants.get(v_spec["variant_no"])
            if variant is None:
                variant = TaskVariant(task_id=task.id, variant_no=v_spec["variant_no"])
                db.add(variant)
            variant.is_primary = 1 if v_spec.get("is_primary") else 0
            variant.explanation_text = v_spec["explanation_text"]

    db.flush()

    for spec in data["tasks"]:
        task = tasks[spec["code"]]
        easier_code = spec.get("easier_code")
        task.easier_task_id = tasks[easier_code].id if easier_code else None

        db.execute(delete(TaskDependency).where(TaskDependency.task_id == task.id))
        for parent_code in spec.get("depends_on", []):
            db.add(TaskDependency(task_id=task.id, depends_on_task_id=tasks[parent_code].id))

    db.commit()
    return list(tasks.values())


def main() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        tasks = seed_tasks(db)
    print(f"seeded {len(tasks)} tasks: {', '.join(sorted(task.code for task in tasks))}")


if __name__ == "__main__":
    main()
