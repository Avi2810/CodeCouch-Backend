from pydantic import BaseModel, Field
from fastapi import Form

class User(BaseModel):
    id: str | None = Field(alias="_id")
    name: str
    displayname: str
    email: str
    password: str
    

def get_register_data(name: str = Form(...), email: str = Form(...), password: str = Form(...)):
    return {"name": name, "email": email, "password": password}