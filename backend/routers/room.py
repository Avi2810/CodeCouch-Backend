import asyncio
from typing import Dict
from bson import ObjectId
from jose import jwt, JWTError
from fastapi.responses import JSONResponse
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase
from y_py import YDoc, apply_update, encode_state_as_update
from backend.helpers.oauth2 import SECRET_KEY, get_current_user
from backend.helpers.utils import check_ObjectId, generate_room_id
from backend.db.db import get_db
from backend.helpers.utils import run_code, language_display
from backend.core.config import settings

router = APIRouter()

class Room:
    def __init__(self):
        self.doc = YDoc()
        self.owner_id: str = None
        self.doc_connections: Dict[str, WebSocket] = {}
        self.app_connections: Dict[str, WebSocket] = {}
        self.users: Dict[str, str] = {}
        self.names: Dict[str, str] = {}
        self.aliases: Dict[str, str] = {}
        self.lock = asyncio.Lock()

class ConnectionManager:
    def __init__(self):
        self.rooms: Dict[str, Room] = {}
    
    def create_blank_room(self, room_id: str, curr_user_id: str, db: AsyncIOMotorDatabase):
        # Creating blank room setting doc text as "# Start coding..."
        self.rooms[room_id] = Room()
        self.rooms[room_id].owner_id = curr_user_id
        with self.rooms[room_id].doc.begin_transaction() as txn:
            self.rooms[room_id].doc.get_text("monaco").insert(txn, 0, "# Start coding...") # 🔥 Setting doc text as "# Start coding..."
        db.rooms.insert_one({"room_id": room_id, "owner_id": curr_user_id, "code": "# Start coding...", "users": {}, "names": {}, "aliases": {}})

    def restore_room(self, room_data: dict):
        room = Room()
        room.owner_id = room_data["owner_id"]
        room.users = room_data["users"]
        room.names = room_data["names"]
        room.aliases = room_data["aliases"]
        room.doc = YDoc()
        with room.doc.begin_transaction() as txn:
            room.doc.get_text("monaco").insert(txn, 0, room_data["code"])
        self.rooms[room_data["room_id"]] = room

    async def connect_editor(self, room_id: str, curr_user: dict, editor_websocket: WebSocket):
        room = self.rooms[room_id]
        curr_user_id = str(curr_user["_id"])
        if curr_user_id == room.owner_id:
            room.users[curr_user_id] = "editor"
        else:
            room.users[curr_user_id] = "viewer"
        room.doc_connections[curr_user_id] = editor_websocket

        await self.send_message(room_id, "user_update", f"{curr_user['name']} joined the room")
        # 🔥 Send full document state to new client
        async with room.lock:
            state = encode_state_as_update(room.doc)
        await editor_websocket.send_bytes(state)
        await room.app_connections[curr_user_id].send_json({"type": "editor_access", "data": True if room.users[curr_user_id] == "editor" else False})

    async def connect_app(self, room_id: str, curr_user: dict, app_websocket: WebSocket, db: AsyncIOMotorDatabase):
        if room_id not in self.rooms:
            await app_websocket.close(code=1000, reason="Room does not exist")
            return

        curr_user_id = str(curr_user["_id"])

        room = self.rooms[room_id]
        room.app_connections[curr_user_id] = app_websocket
        room.names[curr_user_id] = curr_user["name"]
        room.aliases[curr_user_id] = curr_user["displayname"]
        db.rooms.update_one({"room_id": room_id}, {"$set": {f"users.{curr_user_id}": room.users[curr_user_id], f"names.{curr_user_id}": curr_user["name"], f"aliases.{curr_user_id}": curr_user["displayname"]}})

    async def disconnect_app(self, room_id: str, curr_user: dict, db: AsyncIOMotorDatabase):
        room = self.rooms.get(room_id)
        if not room:
            return
        curr_user_id = str(curr_user["_id"])
        room.app_connections.pop(curr_user_id, None)
        room.names.pop(curr_user_id, None)
        room.aliases.pop(curr_user_id, None)
        db.rooms.update_one({"room_id": room_id}, {"$unset": {f"names.{curr_user_id}": "", f"aliases.{curr_user_id}": ""}})

    async def disconnect_editor(self, room_id: str, curr_user: dict, db: AsyncIOMotorDatabase):
        room = self.rooms.get(room_id)
        if not room:
            return
        curr_user_id = str(curr_user["_id"])
        room.doc_connections.pop(curr_user_id, None)
        await self.send_message(room_id, "user_update", f"{curr_user['name']} left the room")
        # save code
        code = room.doc.get_text("monaco").to_json()[1:-1]
        db.rooms.update_one({"room_id": room_id}, {"$set": {"code": code}})

    async def handle_doc_update(self, room_id: str, curr_user: dict, update: bytes):
        room = self.rooms[room_id]
        curr_user_id = str(curr_user["_id"])
        if room.users[curr_user_id] != "editor":
            await room.app_connections[curr_user_id].send_json({"type": "editor_access", "data": False})
            return
        
        async with room.lock:
            # ✅ Apply update to server YDoc
            apply_update(room.doc, update)

        # Broadcast to other clients
        for user_id in room.doc_connections.keys():
            if user_id != curr_user_id and room.users[user_id] != "pending":
                await room.doc_connections[user_id].send_bytes(update)

    async def send_join_request(self, room_id: str, curr_user: dict, app_websocket: WebSocket, db: AsyncIOMotorDatabase):
        if room_id not in self.rooms:
            room_data = await db.rooms.find_one({"room_id": room_id.upper()})
            if not room_data:
                await app_websocket.close(code=1000, reason="Room does not exist")
                return
            else:
                self.restore_room(room_data)
                room = self.rooms[room_id]
        curr_user_id = str(curr_user["_id"])
        
        # Check if user is owner of the room before connecting to it. If yes, connect directly. If no, send join request to owner.
        if curr_user_id == self.rooms[room_id].owner_id:
            self.rooms[room_id].users[curr_user_id] = "editor"
            await self.connect_app(room_id, curr_user, app_websocket, db)
            await app_websocket.send_json({"type": "connected"})
            return

        # Check if user is already in the room. If yes, connect directly. If no, send join request to owner.
        if curr_user_id in self.rooms[room_id].users and self.rooms[room_id].users[curr_user_id] != "pending":
            await self.connect_app(room_id, curr_user, app_websocket, db)
            await app_websocket.send_json({"type": "connected"})
            return

        room = self.rooms[room_id]
        room.app_connections[curr_user_id] = app_websocket
        room.users[curr_user_id] = "pending"
        owner_app_ws = room.app_connections[room.owner_id]
        await self.connect_app(room_id, curr_user, app_websocket, db)
        await owner_app_ws.send_json({"type": "join_request", "data": {"name": curr_user["name"], "user_id": curr_user_id}})
    
    async def handle_join_response(self, room_id: str, curr_user: dict, other_user_id: str, db: AsyncIOMotorDatabase):
        if room_id not in self.rooms:
            return
        curr_user_id = str(curr_user["_id"])
        room = self.rooms[room_id]
        if curr_user_id != room.owner_id:
            return
        if other_user_id not in room.users:
            return
        if other_user_id not in room.app_connections:
            return
        room.users[other_user_id] = "viewer"
        db.rooms.update_one({"room_id": room_id}, {"$set": {f"users.{other_user_id}": "viewer"}})
        await room.app_connections[other_user_id].send_json({"type": "connected"})

    async def handle_reject_join_response(self, room_id: str, curr_user: dict, other_user_id: str):
        if room_id not in self.rooms:
            return
        curr_user_id = str(curr_user["_id"])
        room = self.rooms[room_id]
        if curr_user_id != room.owner_id:
            return
        if other_user_id not in room.users:
            return
        if other_user_id not in room.app_connections:
            return
        await room.app_connections[other_user_id].close(code=1000, reason="Join request rejected")
        room.users.pop(other_user_id, None)
        room.app_connections.pop(other_user_id, None)

    async def edit_access(self, room_id: str, curr_user: dict, other_user_id: str, access: str, db: AsyncIOMotorDatabase):
        room = self.rooms[room_id]
        curr_user_id = str(curr_user["_id"])
        if curr_user_id != room.owner_id:
            return
        if other_user_id not in room.users:
            return
        db.rooms.update_one({"room_id": room_id}, {"$set": {f"users.{other_user_id}": access}})
        room.users[other_user_id] = access
        await self.get_users(room_id, curr_user)
        await room.app_connections[other_user_id].send_json({"type": "editor_access", "data": True if access == "editor" else False})
        await room.app_connections[other_user_id].send_json({"type": "message", "data": f"Access changed to {access}"})
        await room.app_connections[curr_user_id].send_json({"type": "message", "data": f"{room.names[other_user_id]}'s access changed to {access}"})

    async def send_message(self, room_id: str, type: str, message: str):
        if room_id not in self.rooms:
            return
        
        room = self.rooms[room_id]
        for app_ws in room.app_connections.values():
            await app_ws.send_json({'type': type, "data": message})

    async def get_users(self, room_id: str, curr_user: dict):
        if room_id not in self.rooms:
            return []
        curr_user_id = str(curr_user["_id"])    
        room = self.rooms[room_id]
        if curr_user_id not in room.users:
            return []
        ws = room.app_connections[curr_user_id]

        if room.owner_id == curr_user_id:
            # send user list with access
            await ws.send_json({"type": "users_list", "data": [{"user_id": user_id, "name": room.names[user_id], 'alias': room.aliases[user_id], "access": room.users[user_id]} for user_id in room.doc_connections.keys() if user_id != curr_user_id and room.users[user_id] != "pending"]})
        else:
            # send user list without access
            await ws.send_json({"type": "users_list", "data": [{"user_id": user_id, "name": room.names[user_id], 'alias': room.aliases[user_id]} for user_id in room.doc_connections.keys() if user_id != curr_user_id and room.users[user_id] != "pending"]})

    async def send_awareness(self, room_id: str, curr_user: dict, offset: int):
        room = self.rooms.get(room_id)
        if not room:
            return
        curr_user_id = str(curr_user["_id"])
        for user_id, app_ws in room.app_connections.items():
            if user_id == curr_user_id or room.users.get(user_id) == "pending":
                continue
            
            try:
                await app_ws.send_json({
                    "type": "awareness",
                    "user_id": curr_user_id,
                    "alias": room.aliases[curr_user_id],
                    "data": offset
                })
            except:
                pass

    async def send_chat_message(self, room_id: str, curr_user: dict, message: str):
        room = self.rooms.get(room_id)
        if not room:
            return
        curr_user_id = str(curr_user["_id"])
        for user_id, app_ws in room.app_connections.items():
            if room.users.get(user_id) == "pending":
                continue
            
            name = ""
            if user_id == curr_user_id:
                name = "-your-"
            else:
                name = curr_user["displayname"] # 🔥 Send message with name as "-your-" if message is sent by current user. Otherwise, send name of the user who sent the message.
            try:
                await app_ws.send_json({"type": "chat_message", "name": name, "data": message}) # 🔥 Send message to all users in the room.
            except:
                pass

    async def execute_code(self, room_id: str, curr_user: dict, language: str, stdin: str, db: AsyncIOMotorDatabase):
        room = self.rooms.get(room_id)
        if not room:
            return
        curr_user_id = str(curr_user["_id"])
        if room.users[curr_user_id] != "editor":
            return
        try:
            code = room.doc.get_text("monaco").to_json()[1:-1]
            db.rooms.update_one({"room_id": room_id}, {"$set": {"code": code}})
            result = run_code(code, language, stdin)
        except Exception as e:
            await self.send_message(room_id, "error", str(e))
            return
        for user_id, app_ws in room.app_connections.items():
            if room.users.get(user_id) == "pending":
                continue
            try:
                await app_ws.send_json({"type": "code_output", "data": result})
            except:
                pass

manager = ConnectionManager()

@router.websocket("/ws/room/{room_id}")
async def websocket_editor(websocket: WebSocket, room_id: str, db = Depends(get_db)):
    token = websocket.query_params.get("token")
    await websocket.accept()
    user_id = None
    if not token:
        await websocket.close(code=1008, reason="Unauthorized")
        return
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        user_id = payload.get("id")
        if (user_id is None) or (not check_ObjectId(user_id)):
            await websocket.close(code=4000, reason="Unauthorized")
            return
    except JWTError:
        await websocket.close(code=1008, reason="Unauthorized")
        return
    
    current_user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not current_user:
        await websocket.close(code=4000, reason="Unauthorized")
        return
    if not current_user["logged_in"]:
        await websocket.close(code=4000, reason="Unauthorized")
        return

    room_id = room_id.upper()
    await manager.connect_editor(room_id, current_user, websocket)
    try:
        while True:
            socket_data = await websocket.receive_bytes()
            await manager.handle_doc_update(room_id, current_user, socket_data)
    except WebSocketDisconnect:
        await manager.disconnect_editor(room_id, current_user, db)


@router.websocket("/ws/app/{room_id}")
async def websocket_app(websocket: WebSocket, room_id: str, db = Depends(get_db)):
    token = websocket.query_params.get("token")
    await websocket.accept()
    current_user_id = None
    if not token:
        await websocket.close(code=1008, reason="Unauthorized")
        return
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        current_user_id = payload.get("id")
        if (current_user_id is None) or (not check_ObjectId(current_user_id)):
            await websocket.close(code=4000, reason="Unauthorized")
            return
    except JWTError:
        await websocket.close(code=1008, reason="Unauthorized")
        return
    
    current_user = await db.users.find_one({"_id": ObjectId(current_user_id)})
    if not current_user:
        await websocket.close(code=4000, reason="Unauthorized")
        return
    if not current_user["logged_in"]:
        await websocket.close(code=4000, reason="Unauthorized")
        return

    room_id = room_id.upper()
    await manager.send_join_request(room_id, current_user, websocket, db)
    try:
        while True:
            socket_data = await websocket.receive_json() #types --> join_request, join_response, message, edit_access
            if socket_data["type"] == "join_response":
                await manager.handle_join_response(room_id, current_user, socket_data["data"], db)
            elif socket_data["type"] == "reject_join_response":
                await manager.handle_reject_join_response(room_id, current_user, socket_data["data"])
            elif socket_data["type"] == "get_users":
                await manager.get_users(room_id, current_user)
            elif socket_data["type"] == "message":
                await manager.send_message(room_id, "info", socket_data["data"])
            elif socket_data["type"] == "edit_access":
                await manager.edit_access(room_id, current_user, socket_data["data"]["user_id"], socket_data["data"]["access"], db)
            elif socket_data["type"] == "awareness":
                await manager.send_awareness(room_id, current_user, socket_data["data"])
            elif socket_data["type"] == "execute_code":
                await manager.execute_code(room_id, current_user, socket_data["data"]["language"], socket_data["data"]["stdin"], db)
            elif socket_data["type"] == "chat_message":
                await manager.send_chat_message(room_id, current_user, socket_data["data"])
    except WebSocketDisconnect:
        await manager.disconnect_app(room_id, current_user, db)


@router.post("/create-room")
async def create_room(user: dict = Depends(get_current_user), db = Depends(get_db)):
    user_id = user["id"]
    if not check_ObjectId(user_id):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    last_room = await db.rooms.find_one(sort=[("_id", -1)])
    room_id = generate_room_id(last_room.get("room_id") if last_room else None)
    manager.create_blank_room(room_id, user_id, db)
    return JSONResponse(content={"room_id": room_id}, status_code=200)

@router.get("/get-language-data")
async def get_language_data():
    return JSONResponse(content=language_display, status_code=200)