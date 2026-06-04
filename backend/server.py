"""FastAPI entrypoint for the Attendance Management SaaS."""
from dotenv import load_dotenv
from pathlib import Path
import os
import logging

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

from fastapi import FastAPI, APIRouter
from starlette.middleware.cors import CORSMiddleware
import socketio

from db import get_db, close_db
from seed import startup as seed_startup
from sockets import sio

# Import sub-routers
from routes.auth import router as auth_router
from routes.users import router as users_router
from routes.subjects import router as subjects_router
from routes.attendance import router as attendance_router
from routes.medical import router as medical_router
from routes.timetable import router as timetable_router
from routes.alerts import router as alerts_router
from routes.holidays import router as holidays_router
from routes.extra_classes import router as extra_router
from routes.audit import router as audit_router


logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

fastapi_app = FastAPI(title="Attendance Management SaaS")

# /api umbrella router
api_router = APIRouter(prefix="/api")


@api_router.get("/health")
async def health():
    return {"status": "ok"}


api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(subjects_router)
api_router.include_router(attendance_router)
api_router.include_router(medical_router)
api_router.include_router(timetable_router)
api_router.include_router(alerts_router)
api_router.include_router(holidays_router)
api_router.include_router(extra_router)
api_router.include_router(audit_router)

fastapi_app.include_router(api_router)

# CORS
fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@fastapi_app.on_event("startup")
async def on_startup():
    try:
        await seed_startup()
        logger.info("Seed + indexes complete.")
    except Exception as e:
        logger.exception("Startup error: %s", e)


@fastapi_app.on_event("shutdown")
async def on_shutdown():
    close_db()


# Mount Socket.IO on top of the FastAPI app.
# The combined ASGI app is what supervisor / uvicorn will serve.
app = socketio.ASGIApp(sio, other_asgi_app=fastapi_app, socketio_path="/api/socket.io")
