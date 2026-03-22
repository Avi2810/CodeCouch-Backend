from fastapi import Depends, HTTPException, APIRouter, Form
from fastapi.responses import JSONResponse
from backend.helpers.oauth2 import hash_password, create_access_token, verify_password, get_current_user
from backend.helpers.utils import get_decorated_name, check_ObjectId
from backend.models.models import get_register_data
from backend.db.db import get_db
from bson import ObjectId

router = APIRouter()

@router.post("/auth/register")
async def register(register_data: dict = Depends(get_register_data), db = Depends(get_db)):
    email = str(register_data['email']).lower()
    name = str(register_data['name'])
    password = register_data['password']
    # if name contains any symbol other than alphanumeric and space raise exception
    # if not name.isalnum() or name.strip() == "":
    if not name.replace(" ", "").isalnum() or name.strip() == "":
        raise HTTPException(status_code=400, detail="Name can only contain alphanumeric characters")
    if not email.count("@") == 1 or not email.count(".") >= 1:
        raise HTTPException(status_code=400, detail="Invalid email")
    
    user = await db.users.find_one({"email": email})
    if user:
        raise HTTPException(status_code=400, detail="Email already registered")
    await db.users.insert_one({"name": name, "displayname": get_decorated_name(name), "email": email, "password": hash_password(password), 'logged_in': False})
    return JSONResponse(content={'message': 'User created successfully'}, status_code=201)


@router.post("/auth/login")
async def login(form_data: dict = Depends(get_register_data), db = Depends(get_db)):
    email = str(form_data['email']).lower()

    user = await db.users.find_one({"email": email})

    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not verify_password(form_data["password"], user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    access_token = create_access_token(data={"id": str(user["_id"])})
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"logged_in": True}})
    return JSONResponse(content={"access_token": access_token, "name": user["name"]}, status_code=200)


@router.post("/auth/logout")
async def logout(current_user: dict = Depends(get_current_user), db = Depends(get_db)):
    if not check_ObjectId(current_user["id"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    user = await db.users.find_one({"_id": ObjectId(current_user["id"])})
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    await db.users.update_one({"_id": ObjectId(current_user["id"])}, {"$set": {"logged_in": False}})
    return JSONResponse(content={"message": "Logout successful"}, status_code=200)


@router.post("/auth/check")
async def check(current_user: dict = Depends(get_current_user), db = Depends(get_db)):
    if not check_ObjectId(current_user["id"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    user = await db.users.find_one({"_id": ObjectId(current_user["id"])})
    if user['logged_in']:
        return JSONResponse(content={"name": user["name"]}, status_code=200)
    else:
        return JSONResponse(content={"detail": "Unauthorized"}, status_code=401)

@router.post("/auth/change-password")
async def change_password(current_user: dict = Depends(get_current_user), db = Depends(get_db), curr_password: str = Form(...), new_password: str = Form(...), confirm_new_password: str = Form(...)):
    
    if not check_ObjectId(current_user["id"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    user = await db.users.find_one({"_id": ObjectId(current_user["id"])})
    
    if not verify_password(curr_password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if new_password != confirm_new_password:
        raise HTTPException(status_code=400, detail="New passwords do not match")
    await db.users.update_one({"_id": ObjectId(current_user["id"])}, {"$set": {"password": hash_password(new_password)}})
    return JSONResponse(content={"message": "Password changed successfully"}, status_code=200)