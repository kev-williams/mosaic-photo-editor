"""Prints the OpenAPI schema, from which the frontend's types are generated:
    python -m mosaic.api.schema > web/openapi.json
"""
from __future__ import annotations

import json

from fastapi import FastAPI

from .. import APP_NAME
from . import API_VERSION
from .app import api


def schema() -> dict:
    app = FastAPI(title=APP_NAME, version=str(API_VERSION))
    app.include_router(api)
    return app.openapi()


if __name__ == "__main__":
    print(json.dumps(schema(), indent=2, sort_keys=True, ensure_ascii=False))
