"""FastAPI application entrypoint for RailSync (Python + FastAPI + MySQL + HTML + CSS + SQL)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import api, config, db, pages

logger = logging.getLogger("railsync")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if config.AUTO_INIT_DB:
        try:
            db.init_mysql_database()
            logger.info("MySQL database '%s' initialized and seeded successfully.", config.MYSQL_DATABASE)
        except Exception as exc:
            logger.warning(
                "Could not connect to MySQL on %s:%s (%s). "
                "Start MySQL and configure .env, then restart the server.",
                config.MYSQL_HOST,
                config.MYSQL_PORT,
                exc,
            )
    yield


app = FastAPI(
    title="RailSync — Railway Reservation Management System",
    description="Python + FastAPI + MySQL + HTML/CSS + SQL Railway Reservation System with segment-aware availability, PNR generation, automatic refund calculation, and admin panel.",
    version="2.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")
app.include_router(api.router)
app.include_router(pages.router)
