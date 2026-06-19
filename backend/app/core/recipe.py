"""Product recipe data layer (feat/packing-detection).

A recipe binds a product to:
  - a YOLO weights file (trained specifically for that product's classes)
  - a YOLO-format data.yaml (source of the class names)
  - a list of steps, each with a `target_class` (one of the YOLO class names)
    and `prerequisites: List[str]` of other step ids (DAG dependencies).

Recipes are stored as one JSON file per recipe under
`backend/storage/recipes/{id}.json`. This keeps the dependency surface
minimal (no DB, no migrations) and the data git-friendly.
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from .config import BACKEND_ROOT, settings

logger = logging.getLogger(__name__)


_SAFE_ID = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


class RecipeStep(BaseModel):
    model_config = {"protected_namespaces": ()}
    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=128)
    target_class: str = Field(..., min_length=1, max_length=128)
    prerequisites: List[str] = Field(default_factory=list)
    min_duration_sec: float = 2.0
    yolo_conf_threshold: float = 0.25

    @field_validator("id")
    @classmethod
    def _check_id(cls, v: str) -> str:
        if not _SAFE_ID.match(v):
            raise ValueError(
                f"step id must match {_SAFE_ID.pattern}; got {v!r}"
            )
        return v


class Recipe(BaseModel):
    model_config = {"protected_namespaces": ()}
    id: str
    name: str
    model_path: str
    data_yaml: str
    classes: List[str] = Field(default_factory=list)
    steps: List[RecipeStep]
    created_at: str
    updated_at: str


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _recipe_path(recipe_id: str) -> Path:
    if not _SAFE_ID.match(recipe_id):
        raise ValueError(f"invalid recipe id: {recipe_id!r}")
    return settings.recipes_dir / f"{recipe_id}.json"


def _validate_dag(steps: List[RecipeStep]) -> None:
    """Reject cycles and references to unknown step ids."""
    by_id = {s.id: s for s in steps}
    for s in steps:
        for pre in s.prerequisites:
            if pre == s.id:
                raise ValueError(f"step {s.id!r} depends on itself")
            if pre not in by_id:
                raise ValueError(
                    f"step {s.id!r} references unknown prerequisite {pre!r}"
                )
    # Kahn's algorithm — topological sort to detect cycles
    indeg: Dict[str, int] = {s.id: len(s.prerequisites) for s in steps}
    succ: Dict[str, List[str]] = {s.id: [] for s in steps}
    for s in steps:
        for pre in s.prerequisites:
            succ[pre].append(s.id)
    queue = [sid for sid, d in indeg.items() if d == 0]
    visited = 0
    while queue:
        sid = queue.pop(0)
        visited += 1
        for nxt in succ[sid]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if visited != len(steps):
        raise ValueError("step prerequisite graph contains a cycle")


def _infer_classes_from_yaml(data_yaml_path: str) -> List[str]:
    """Read the `names` map from a YOLO data.yaml without depending on ultralytics."""
    p = Path(data_yaml_path)
    if not p.exists():
        return []
    try:
        # Avoid importing ultralytics here — keep this module light
        # (ultralytics has heavy import side-effects).
        import yaml  # type: ignore
        spec = yaml.safe_load(p.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning("failed to parse %s: %s", p, e)
        return []
    names = spec.get("names") or []
    if isinstance(names, dict):
        return [names[k] for k in sorted(names.keys(), key=lambda x: int(x) if str(x).isdigit() else x)]
    return list(names)


def _resolve_data_yaml_path(data_yaml: str) -> Path:
    """Resolve and sandbox-validate the data.yaml path.

    Accepted forms:
      - absolute path: ``C:\\path\\to\\data.yaml``
      - relative to backend root (``backend/``): ``storage/datasets/x/data.yaml``
      - relative to cwd (i.e. the value pasted from the docs):
        ``backend/storage/datasets/x/data.yaml``

    The resolved path must live inside ``settings.datasets_dir`` to
    defend against directory-traversal attacks via the recipe JSON.
    """
    p = Path(data_yaml)
    if p.is_absolute():
        candidate = p
    elif p.parts and p.parts[0] == BACKEND_ROOT.name:
        # Leading component already names the backend root (typical
        # pattern from docs and .env examples).
        candidate = BACKEND_ROOT / Path(*p.parts[1:])
    else:
        candidate = BACKEND_ROOT / p
    candidate = candidate.resolve()
    allowed = settings.datasets_dir.resolve()
    try:
        candidate.relative_to(allowed)
    except ValueError:
        raise ValueError(
            f"data_yaml must be inside {allowed}; got {candidate}"
        )
    return candidate


def _default_model_path(recipe_id: str) -> str:
    return str((settings.yolo_recipes_dir / recipe_id / "weights" / "best.pt").resolve())


class RecipeStore:
    """File-system-backed recipe persistence.

    Each recipe is one JSON file at `settings.recipes_dir/{id}.json`.
    """

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self._base = Path(base_dir) if base_dir else settings.recipes_dir
        self._base.mkdir(parents=True, exist_ok=True)

    def list_all(self) -> List[Recipe]:
        out: List[Recipe] = []
        for p in sorted(self._base.glob("*.json")):
            try:
                out.append(self._load_path(p))
            except Exception as e:
                logger.warning("skipping unreadable recipe %s: %s", p, e)
        return out

    def get(self, recipe_id: str) -> Optional[Recipe]:
        p = self._path(recipe_id)
        if not p.exists():
            return None
        return self._load_path(p)

    def require(self, recipe_id: str) -> Recipe:
        r = self.get(recipe_id)
        if r is None:
            raise FileNotFoundError(f"recipe not found: {recipe_id!r}")
        return r

    def create(
        self,
        *,
        recipe_id: str,
        name: str,
        data_yaml: str,
        steps: List[RecipeStep],
        model_path: Optional[str] = None,
    ) -> Recipe:
        if not _SAFE_ID.match(recipe_id):
            raise ValueError(f"invalid recipe id: {recipe_id!r}")
        if self.get(recipe_id) is not None:
            raise FileExistsError(f"recipe already exists: {recipe_id!r}")
        if not steps:
            raise ValueError("recipe must have at least one step")
        _validate_dag(steps)
        data_yaml_path = _resolve_data_yaml_path(data_yaml)
        resolved_model = Path(model_path).resolve() if model_path else Path(_default_model_path(recipe_id))
        resolved_model.parent.mkdir(parents=True, exist_ok=True)
        classes = _infer_classes_from_yaml(str(data_yaml_path))
        # Validate target_class references a known class
        known = set(classes)
        for s in steps:
            if classes and s.target_class not in known:
                raise ValueError(
                    f"step {s.id!r} target_class {s.target_class!r} not in YOLO classes {classes}"
                )
        now = _now_iso()
        r = Recipe(
            id=recipe_id,
            name=name,
            model_path=str(resolved_model),
            data_yaml=str(data_yaml_path),
            classes=classes,
            steps=steps,
            created_at=now,
            updated_at=now,
        )
        self._save(r)
        return r

    def update(
        self,
        recipe_id: str,
        *,
        name: Optional[str] = None,
        steps: Optional[List[RecipeStep]] = None,
    ) -> Recipe:
        r = self.require(recipe_id)
        if name is not None:
            r.name = name
        if steps is not None:
            if not steps:
                raise ValueError("recipe must have at least one step")
            _validate_dag(steps)
            known = set(r.classes)
            for s in steps:
                if r.classes and s.target_class not in known:
                    raise ValueError(
                        f"step {s.id!r} target_class {s.target_class!r} not in YOLO classes {r.classes}"
                    )
            r.steps = steps
        r.updated_at = _now_iso()
        self._save(r)
        return r

    def delete(self, recipe_id: str) -> None:
        p = self._path(recipe_id)
        if not p.exists():
            raise FileNotFoundError(f"recipe not found: {recipe_id!r}")
        p.unlink()

    def _path(self, recipe_id: str) -> Path:
        if not _SAFE_ID.match(recipe_id):
            raise ValueError(f"invalid recipe id: {recipe_id!r}")
        return self._base / f"{recipe_id}.json"

    def _load_path(self, p: Path) -> Recipe:
        data = json.loads(p.read_text(encoding="utf-8"))
        return Recipe.model_validate(data)

    def _save(self, r: Recipe) -> None:
        # Pydantic v2's model_dump_json doesn't accept ensure_ascii.
        # Encode with json.dumps + ensure_ascii=False for readable Chinese.
        import json
        payload = json.dumps(r.model_dump(mode="json"), indent=2, ensure_ascii=False)
        self._path(r.id).write_text(payload, encoding="utf-8")


# Singleton — also used by the API routers and lifespan startup
recipe_store = RecipeStore()
