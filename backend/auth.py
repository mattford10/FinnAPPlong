"""Opaque, revocable cookie sessions and single-use email recovery."""
import logging
import os
import secrets
import smtplib
import ssl
import time
from collections import defaultdict, deque
from email.message import EmailMessage
from hashlib import sha256
from threading import Lock
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field

from .market import cache
from .storage import connection

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["accounts"])
COOKIE = "equitylens_session"
SESSION_SECONDS = 7 * 24 * 3600
PASSWORDS = PasswordHasher()
DUMMY = PASSWORDS.hash(secrets.token_urlsafe(32))
WINDOW = 300
ATTEMPTS = defaultdict(deque)
LOCK = Lock()

class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class Recovery(BaseModel):
    email: EmailStr

class Reset(BaseModel):
    token: str = Field(min_length=32, max_length=100)
    password: str = Field(min_length=12, max_length=128)

def digest(token):
    return sha256(token.encode()).hexdigest()

def throttle(request, category, limit, identity=""):
    address = request.client.host if request.client else "unknown"
    if os.getenv("TRUST_PROXY_IP") == "1":
        address = request.headers.get("x-forwarded-for", address).split(",")[-1].strip()
    now = int(time.time())
    bucket = f"equity:limit:{category}:{digest(identity or address)}"
    redis = cache()
    if redis is not None:
        try:
            count = redis.eval(
                "local count = redis.call('incr', KEYS[1]); "
                "if count == 1 then redis.call('expire', KEYS[1], ARGV[1]) end; return count",
                1, bucket, WINDOW,
            )
            if count > limit:
                raise HTTPException(429, "Too many requests. Try again shortly.", headers={"Retry-After":str(WINDOW)})
            return
        except HTTPException:
            raise
        except Exception:
            if os.getenv("APP_ENV") == "production":
                raise HTTPException(503, "Account protection temporarily unavailable.")
    with LOCK:
        if len(ATTEMPTS) > 4096:
            expired = [key for key, queue in ATTEMPTS.items() if not queue or queue[-1] <= now-WINDOW]
            for key in expired:
                del ATTEMPTS[key]
            if len(ATTEMPTS) > 4096 and bucket not in ATTEMPTS:
                raise HTTPException(429, "Too many requests.")
        queue = ATTEMPTS[bucket]
        while queue and queue[0] <= now-WINDOW:
            queue.popleft()
        if len(queue) >= limit:
            raise HTTPException(429, "Too many requests. Try again shortly.", headers={"Retry-After":str(WINDOW)})
        queue.append(now)

def start_session(execute, response, user_id):
    raw = secrets.token_urlsafe(32)
    now = int(time.time())
    execute("DELETE FROM sessions WHERE expires<=?", (now,))
    execute("INSERT INTO sessions VALUES(?,?,?)", (digest(raw), user_id, now+SESSION_SECONDS))
    response.set_cookie(COOKIE, raw, max_age=SESSION_SECONDS, httponly=True, samesite="strict",
                        secure=os.getenv("APP_ENV")=="production", path="/")
    response.headers["Cache-Control"] = "no-store"

def get_user(request: Request):
    raw = request.cookies.get(COOKIE, "")
    if not raw or len(raw) > 100:
        return None
    with connection() as execute:
        row = execute("""SELECT users.id,users.email FROM users JOIN sessions ON users.id=sessions.user_id
                         WHERE sessions.token_hash=? AND sessions.expires>?""", (digest(raw), int(time.time()))).fetchone()
    return dict(row) if row else None

def require_user(request: Request):
    if (user := get_user(request)) is None:
        raise HTTPException(401, "Sign in to continue.")
    return user

@router.get("/me")
def me(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return get_user(request)

@router.post("/register", status_code=201)
def register(body: Credentials, request: Request, response: Response):
    throttle(request, "register", 6)
    if len(body.password) < 12:
        raise HTTPException(422, "Use at least 12 characters.")
    email = body.email.lower()
    user_id = str(uuid4())
    with connection() as execute:
        row = execute("""INSERT INTO users(id,email,password_hash) VALUES(?,?,?)
                       ON CONFLICT(email) DO NOTHING RETURNING id""",
                      (user_id, email, PASSWORDS.hash(body.password))).fetchone()
        if not row:
            raise HTTPException(409, "Account could not be created. Try signing in or using password recovery.")
        start_session(execute, response, user_id)
    return {"id":user_id, "email":email}

@router.post("/login")
def login(body: Credentials, request: Request, response: Response):
    email = body.email.lower()
    throttle(request, "login", 25)
    throttle(request, "login-email", 8, email)
    with connection() as execute:
        row = execute("SELECT id,email,password_hash FROM users WHERE email=?", (email,)).fetchone()
    with connection() as execute:
        stored = row["password_hash"] if row else DUMMY
        try:
            verified = PASSWORDS.verify(stored, body.password)
        except (VerificationError, InvalidHashError):
            verified = False
        if not row or not verified:
            raise HTTPException(401, "Invalid email or password.")
        updated_hash = PASSWORDS.hash(body.password) if PASSWORDS.check_needs_rehash(stored) else stored
        locked = execute("UPDATE users SET password_hash=? WHERE id=? AND password_hash=? RETURNING id",
                         (updated_hash, row["id"], stored)).fetchone()
        if not locked:
            raise HTTPException(401, "Invalid email or password.")
        if raw := request.cookies.get(COOKIE):
            execute("DELETE FROM sessions WHERE token_hash=?", (digest(raw),))
        start_session(execute, response, row["id"])
    return {"id":row["id"], "email":row["email"]}

@router.post("/logout")
def logout(request: Request, response: Response):
    if raw := request.cookies.get(COOKIE):
        with connection() as execute:
            execute("DELETE FROM sessions WHERE token_hash=?", (digest(raw),))
    response.delete_cookie(COOKIE, path="/", secure=os.getenv("APP_ENV")=="production",
                           httponly=True, samesite="strict")
    return {"ok":True}

def send_recovery(recipient, link):
    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = recipient
    message["Subject"] = "Reset your EquityLens password"
    message.set_content(f"Reset your EquityLens password using this link within 30 minutes:\n{link}")
    host = os.environ["SMTP_HOST"]
    port = int(os.getenv("SMTP_PORT", "465"))
    try:
        with smtplib.SMTP_SSL(host, port, timeout=12, context=ssl.create_default_context()) as smtp:
            if username := os.getenv("SMTP_USER"):
                smtp.login(username, os.environ["SMTP_PASSWORD"])
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException, KeyError) as exc:
        log.error("Unable to send password recovery email (%s)",type(exc).__name__)

@router.post("/forgot", status_code=202)
def forgot(body: Recovery, request: Request, tasks: BackgroundTasks):
    throttle(request, "forgot", 10)
    throttle(request, "forgot-email", 3, body.email.lower())
    public_url = os.getenv("APP_ORIGIN", "")
    smtp_ready = all(os.getenv(key) for key in ("SMTP_HOST","SMTP_FROM")) and bool(public_url)
    if not smtp_ready:
        raise HTTPException(503, "Password recovery email is unavailable.")
    with connection() as execute:
        row = execute("SELECT id,email FROM users WHERE email=?", (body.email.lower(),)).fetchone()
        if row:
            raw = secrets.token_urlsafe(32)
            now = int(time.time())
            execute("UPDATE users SET email=email WHERE id=?", (row["id"],))
            execute("DELETE FROM password_resets WHERE user_id=? OR expires<=?", (row["id"],now))
            execute("INSERT INTO password_resets VALUES(?,?,?)", (digest(raw),row["id"],now+1800))
            tasks.add_task(send_recovery, row["email"], f"{public_url.rstrip('/')}/reset?token={raw}")
    return {"ok":True, "message":"If an account matches, a recovery email will arrive shortly."}

@router.post("/reset")
def reset(body: Reset, request: Request, response: Response):
    throttle(request, "reset", 8)
    token = digest(body.token)
    with connection() as execute:
        row = execute("SELECT user_id FROM password_resets WHERE token_hash=? AND expires>?",
                      (token,int(time.time()))).fetchone()
    if row is None:
        raise HTTPException(400, "This recovery link has expired or was already used.")
    new_hash = PASSWORDS.hash(body.password)
    with connection() as execute:
        execute("UPDATE users SET email=email WHERE id=?", (row["user_id"],))
        consumed = execute("DELETE FROM password_resets WHERE token_hash=? AND expires>? RETURNING user_id",
                           (token,int(time.time()))).fetchone()
        if consumed is None:
            raise HTTPException(400, "This recovery link has expired or was already used.")
        execute("UPDATE users SET password_hash=? WHERE id=?", (new_hash,row["user_id"]))
        execute("DELETE FROM sessions WHERE user_id=?", (row["user_id"],))
        execute("DELETE FROM password_resets WHERE user_id=?", (row["user_id"],))
    response.delete_cookie(COOKIE, path="/", secure=os.getenv("APP_ENV")=="production",
                           httponly=True, samesite="strict")
    return {"ok":True}
