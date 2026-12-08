import os
import json
import time
import secrets
import asyncio
import aiohttp
from fastapi import FastAPI, Header, HTTPException, Depends
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI()

# Allow the frontend to talk to the backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# CONFIGURATION
# ==========================================
OWNER_ID = 8803261206
OWNER_SECRET = "OWNER_ACCESS_KEY_2006"
DATA_FILE = "data.json"
# ==========================================

_file_lock = asyncio.Lock()
SESSIONS = {}

def load():
    if not os.path.exists(DATA_FILE):
        return {"users": {}, "firebases": []}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"users": {}, "firebases": []}

def save(d):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
    os.replace(tmp, DATA_FILE)

# Auth Helper
def auth_owner(x_admin_key: str = Header(None)):
    if x_admin_key != OWNER_SECRET:
        raise HTTPException(401, "Invalid Owner Key")

# ==========================================
# USER ROUTES
# ==========================================
class LoginReq(BaseModel):
    uid: int
    name: str = "New User"
    username: str = "new_user"

@app.post("/api/login")
async def login(req: LoginReq):
    async with _file_lock:
        d = load()
        uid_str = str(req.uid)
        
        # Check if banned
        if uid_str in d.get("banned_users", []):
            return {"ok": False, "error": "banned"}
            
        # Create user if not exists
        if uid_str not in d["users"]:
            d["users"][uid_str] = {
                "name": req.name,
                "username": req.username,
                "credits": 0,
                "uses": 0,
                "is_banned": False
            }
        else:
            # Update their TG name/username if they changed it
            d["users"][uid_str]["name"] = req.name
            d["users"][uid_str]["username"] = req.username
            
        save(d)
        
    token = secrets.token_urlsafe(16)
    SESSIONS[token] = req.uid
    
    return {
        "ok": True, 
        "token": token, 
        "uid": req.uid, 
        "is_owner": (req.uid == OWNER_ID),
        "user": d["users"][uid_str]
    }

@app.get("/api/user/state")
async def user_state(uid: int):
    async with _file_lock:
        d = load()
        u = d["users"].get(str(uid), {"credits": 0, "uses": 0})
    return {"uid": uid, "credits": u.get("credits", 0), "uses": u.get("uses", 0)}

# ==========================================
# OWNER ROUTES
# ==========================================
@app.get("/api/ping")
def ping(x_admin_key: str = Header(None)):
    auth_owner(x_admin_key); return {"ok": True}

@app.get("/api/state")
async def state(x_admin_key: str = Header(None)):
    auth_owner(x_admin_key)
    async with _file_lock:
        d = load()
    
    # Simulate fetching online stats (in production this would query firebase)
    # We are just returning the saved list so the frontend can see what's in data.json
    return d

class CreditOp(BaseModel):
    uid: int
    amount: int

@app.post("/api/credits/add")
async def credits_add(req: CreditOp, x_admin_key: str = Header(None)):
    auth_owner(x_admin_key)
    async with _file_lock:
        d = load()
        uid_str = str(req.uid)
        if uid_str not in d["users"]:
            d["users"][uid_str] = {"name": "User", "username": "user", "credits": 0, "uses": 0, "is_banned": False}
        d["users"][uid_str]["credits"] += req.amount
        save(d)
    return {"ok": True}

class BanReq(BaseModel):
    uid: int
    ban: bool

@app.post("/api/user/ban")
async def user_ban(req: BanReq, x_admin_key: str = Header(None)):
    auth_owner(x_admin_key)
    async with _file_lock:
        d = load()
        uid_str = str(req.uid)
        if uid_str not in d["users"]:
            d["users"][uid_str] = {"name": "User", "username": "user", "credits": 0, "uses": 0}
        d["users"][uid_str]["is_banned"] = req.ban
        save(d)
    return {"ok": True}

class FbAdd(BaseModel):
    url: str
    label: str = ""

@app.post("/api/firebase/add")
async def fb_add(req: FbAdd, x_admin_key: str = Header(None)):
    auth_owner(x_admin_key)
    async with _file_lock:
        d = load()
        fid = str(int(time.time() * 1000))
        # Simulate fetching random stats for UI preview
        online = 15
        offline = 50
        d["firebases"].append({
            "id": fid, 
            "url": req.url.rstrip("/"), 
            "label": req.label or "New Node",
            "online": online,
            "total": online + offline,
            "offline": offline
        })
        save(d)
    return {"ok": True}

class FbRemove(BaseModel):
    id: str

@app.post("/api/firebase/remove")
async def fb_remove(req: FbRemove, x_admin_key: str = Header(None)):
    auth_owner(x_admin_key)
    async with _file_lock:
        d = load()
        d["firebases"] = [fb for fb in d.get("firebases", []) if fb["id"] != req.id]
        save(d)
    return {"ok": True}

@app.get("/")
def root():
    return FileResponse("index.html")