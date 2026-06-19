"""Train a YOLOv8 model for the packing-detection branch.

Usage::

    python -m backend.scripts.train_yolo_packing \\
        --recipe-id 330 \\
        --data backend/storage/datasets/330/data.yaml \\
        --epochs 80 --imgsz 960

The script trains YOLOv8s on the user-supplied data.yaml (typically
produced by the M-Train labeling tool) and writes the resulting weights
into the recipe's slot::

    backend/models/yolo/recipes/<recipe_id>/weights/best.pt

Logs are streamed to stdout; the parent FastAPI process captures them
into ``backend/storage/train_jobs/<job_id>.log`` via subprocess.Popen
in ``backend.app.api.train``.

This script intentionally does NOT touch the SOP-mode weights at
``backend/models/yolo/weights/best.pt`` so multiple products (each with
its own YOLO model) can coexist.
"""
from __future__ import annotations

import argparse
import logging
import re
import shutil
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("train_yolo_packing")


_SAFE_ID = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


def _backend_root() -> Path:
    """backend/scripts/train_yolo_packing.py → backend/."""
    return Path(__file__).resolve().parents[2]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Train a YOLOv8 model bound to a packing recipe.",
    )
    p.add_argument("--recipe-id", required=True,
                   help="Recipe identifier (also used as the weights subdir).")
    p.add_argument("--data", required=True,
                   help="Path to the user's data.yaml (YOLO format).")
    p.add_argument("--model", default="yolov8s.pt",
                   help="Base YOLO model. Defaults to the small variant.")
    p.add_argument("--epochs", type=int, default=80)
    p.add_argument("--imgsz", type=int, default=960)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--device", default=0,
                   help='GPU index, "cpu", or "mps". Default 0.')
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--name", default=None,
                   help="ultralytics run name. Defaults to the recipe-id.")
    p.add_argument("--project", default=None,
                   help="ultralytics project dir. Defaults to backend/models/yolo/recipes.")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if not _SAFE_ID.match(args.recipe_id):
        logger.error("invalid --recipe-id %r; must match %s", args.recipe_id, _SAFE_ID.pattern)
        return 2

    backend_root = _backend_root()
    data_yaml = Path(args.data).resolve()
    if not data_yaml.exists():
        logger.error("data.yaml not found: %s", data_yaml)
        return 2

    name = args.name or args.recipe_id
    project = args.project or str((backend_root / "models" / "yolo" / "recipes").resolve())

    # Sanity-check data.yaml
    try:
        import yaml  # type: ignore
        spec = yaml.safe_load(data_yaml.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error("failed to parse %s: %s", data_yaml, e)
        return 2
    names = spec.get("names") if isinstance(spec, dict) else None
    if not names:
        logger.error("data.yaml is missing or empty 'names': %s", data_yaml)
        return 2
    logger.info("Training recipe %s on %d classes: %s",
                args.recipe_id, len(names), list(names.values())
                if isinstance(names, dict) else list(names))

    from ultralytics import YOLO  # type: ignore  # heavy import deferred

    model = YOLO(args.model)
    model.train(
        data=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        workers=args.workers,
        device=args.device,
        project=project,
        name=name,
        patience=0,
        pretrained=True,
        optimizer="auto",
        amp=True,
        cache=False,
        verbose=True,
    )

    # Promote best.pt into the canonical recipe slot
    runs_root = Path(project) / name / "weights"
    src_best = runs_root / "best.pt"
    src_last = runs_root / "last.pt"
    recipe_dir = (backend_root / "models" / "yolo" / "recipes" / args.recipe_id).resolve()
    recipe_dir.mkdir(parents=True, exist_ok=True)
    dst_best = recipe_dir / "weights" / "best.pt"
    dst_best.parent.mkdir(parents=True, exist_ok=True)

    if src_best.exists():
        shutil.copy2(src_best, dst_best)
        logger.info("promoted %s -> %s", src_best, dst_best)
    else:
        logger.error("training did not produce %s", src_best)
        return 1
    if src_last.exists():
        shutil.copy2(src_last, recipe_dir / "weights" / "last.pt")

    # Write a "training complete" flag so the API can quickly detect
    # that the weights were updated.
    (recipe_dir / "done.flag").write_text(
        f"{__import__('time').time()}\n", encoding="utf-8"
    )
    logger.info("recipe %s training complete. weights=%s", args.recipe_id, dst_best)
    return 0


if __name__ == "__main__":
    sys.exit(main())