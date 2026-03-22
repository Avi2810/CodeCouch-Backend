# user_data_db = {'avi@mail.com': {"name": "Avi", "password": "12231659beeeb752de481a34df55147287c0accd3cef2785ad18786db899e914", "logged_in": False},
#                 'avi2@mail.com': {"name": "Avi2", "password": "12231659beeeb752de481a34df55147287c0accd3cef2785ad18786db899e914", "logged_in": False}}
# room_data_db = {}


# from fastapi import Request
from motor.motor_asyncio import AsyncIOMotorClient
from backend.core.config import settings

client: AsyncIOMotorClient | None = None

async def connect_to_mongo():
    global client
    client = AsyncIOMotorClient(settings.MONGO_URI)
    client.admin.command("ping")

async def close_mongo_connection():
    global client
    if client:
        client.close()

def get_db():
    # return request.app.state.db
    return client[settings.DB_NAME]