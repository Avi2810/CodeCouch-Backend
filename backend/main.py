from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import backend.routers.auth as auth, backend.routers.room as room
from backend.db.db import connect_to_mongo, close_mongo_connection
from contextlib import asynccontextmanager
from backend.core.config import settings
from motor.motor_asyncio import AsyncIOMotorClient


@asynccontextmanager
async def lifespan(app: FastAPI):
    # app.state.mongo_client = AsyncIOMotorClient(settings.MONGO_URI)
    # app.state.db = app.state.mongo_client[settings.DB_NAME]
    # print("Connected to MongoDB")
    # yield
    # app.state.mongo_client.close()
    # print("Disconnected from MongoDB")
    await connect_to_mongo()
    yield
    await close_mongo_connection()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(room.router)


@app.get("/")
async def root():
    return JSONResponse(content={"message": "backend running"}, status_code=200)