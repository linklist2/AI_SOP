"""Recipe CRUD + class introspection endpoints (feat/packing-detection)."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import List

from fastapi import APIRouter, HTTPException, Request, Response

from ..core.config import settings
from ..core.recipe import RecipeStore, recipe_store
from ..core.model_cache import YoloModelCache
from ..schemas import (
    CreateRecipeRequest,
    RecipeClassesInfo,
    RecipeInfo,
    UpdateRecipeRequest,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/recipes", tags=["recipes"])


def _to_info(r) -> RecipeInfo:
    model_path = Path(r.model_path)
    return RecipeInfo(
        id=r.id,
        name=r.name,
        model_path=str(r.model_path),
        data_yaml=r.data_yaml,
        classes=list(r.classes),
        steps=list(r.steps),
        created_at=r.created_at,
        updated_at=r.updated_at,
        model_exists=model_path.exists(),
        step_count=len(r.steps),
    )


@router.get("", response_model=List[RecipeInfo])
async def list_recipes() -> List[RecipeInfo]:
    return [_to_info(r) for r in recipe_store.list_all()]


@router.post("", response_model=RecipeInfo, status_code=201)
async def create_recipe(req: CreateRecipeRequest) -> RecipeInfo:
    try:
        r = recipe_store.create(
            recipe_id=req.id,
            name=req.name,
            data_yaml=req.data_yaml,
            steps=req.steps,
            model_path=req.model_path,
        )
    except FileExistsError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    return _to_info(r)


@router.get("/{recipe_id}", response_model=RecipeInfo)
async def get_recipe(recipe_id: str) -> RecipeInfo:
    try:
        r = recipe_store.require(recipe_id)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return _to_info(r)


@router.patch("/{recipe_id}", response_model=RecipeInfo)
async def update_recipe(recipe_id: str, req: UpdateRecipeRequest) -> RecipeInfo:
    try:
        r = recipe_store.update(
            recipe_id,
            name=req.name,
            steps=req.steps,
        )
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return _to_info(r)


@router.delete("/{recipe_id}", status_code=204, response_class=Response)
async def delete_recipe(recipe_id: str) -> Response:
    try:
        recipe_store.delete(recipe_id)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return Response(status_code=204)


@router.get("/{recipe_id}/classes", response_model=RecipeClassesInfo)
async def get_recipe_classes(recipe_id: str, request: Request) -> RecipeClassesInfo:
    """Return the YOLO class list bound to this recipe.

    The ``yolo_loaded`` flag tells the frontend whether the model is
    currently resident in the LRU cache (so opening a session will be
    fast) or will need a load on first use.
    """
    try:
        r = recipe_store.require(recipe_id)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    cache: YoloModelCache | None = getattr(request.app.state, "yolo_cache", None)
    cached = cache is not None and Path(r.model_path) in cache.cached_paths()
    return RecipeClassesInfo(
        recipe_id=r.id,
        model_path=r.model_path,
        model_exists=Path(r.model_path).exists(),
        classes=list(r.classes),
        yolo_loaded=cached,
    )
