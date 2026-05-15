---
applyTo: "app/backend/**"
---

# Backend Conventions

## Router pattern
Every new feature gets its own file in `app/backend/routers/`. Register it in `main.py`:
```python
from backend.routers import my_router
app.include_router(my_router.router, prefix="/api/v1/my_resource")
```

Each router file follows this structure:
```python
"""
backend/routers/my_resource.py
================================
One-line description.
"""
from fastapi import APIRouter, HTTPException, Query
from backend.db import query_ctx
from backend.models.my_resource import MyModel

router = APIRouter(tags=["my_resource"])

@router.get("/", response_model=list[MyModel])
def list_items(limit: int = Query(100, ge=1, le=5000), offset: int = Query(0, ge=0)):
    ...
```

## Database access
Always use `query_ctx()` — never open a connection directly:
```python
with query_ctx() as conn:
    rows = conn.execute(sql, params).fetchall()
```
The connection is read-only. Use parameterised queries (`?` placeholders) — never f-string user input into SQL.

## Pydantic models
- Live in `app/backend/models/`. One file per domain object.
- Use `from __future__ import annotations` at the top.
- All fields from the DB that can be NULL must be `Optional[T] = None`.
- Use `BaseModel` directly — no ORM mode needed (DuckDB returns plain tuples).

## Error handling
Use FastAPI's `HTTPException`:
```python
if not rows:
    raise HTTPException(status_code=404, detail="Not found")
```

## Pagination
Consistent pattern across all list endpoints:
- `limit: int = Query(100, ge=1, le=5000)`
- `offset: int = Query(0, ge=0)`
