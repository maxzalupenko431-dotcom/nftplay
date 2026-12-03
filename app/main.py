import os, json, hmac, hashlib, asyncio, time
from pathlib import Path
from urllib.parse import parse_qsl
from contextlib import asynccontextmanager
import aiosqlite
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message, WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton

BASE = Path(__file__).resolve().parent
DB = BASE.parent / "nftplay.db"
TOKEN = os.getenv("BOT_TOKEN", "")
URL = os.getenv("PUBLIC_URL", "").rstrip("/")
bot = Bot(TOKEN) if TOKEN and "PASTE_" not in TOKEN else None
dp = Dispatcher()
ITEMS = [
    {"id":"spark","name":"Искра","rarity":"Обычный","emoji":"✨"},
    {"id":"crystal","name":"Кристалл","rarity":"Редкий","emoji":"💎"},
    {"id":"comet","name":"Комета","rarity":"Эпический","emoji":"☄️"},
]

async def init_db():
    async with aiosqlite.connect(DB) as db:
        await db.execute("CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, username TEXT, points INTEGER NOT NULL DEFAULT 100, last_daily TEXT DEFAULT '')")
        await db.execute("CREATE TABLE IF NOT EXISTS inventory(user_id INTEGER, item_id TEXT, quantity INTEGER DEFAULT 0, PRIMARY KEY(user_id,item_id))")
        await db.execute("CREATE TABLE IF NOT EXISTS tasks(user_id INTEGER, task_id TEXT, completed INTEGER DEFAULT 0, PRIMARY KEY(user_id,task_id))")
        await db.commit()

def auth(init_data):
    if not bot or not init_data:
        raise HTTPException(401, "Открой NFTPLAY через Telegram")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received = pairs.pop("hash", None)
    if not received:
        raise HTTPException(401, "Не удалось проверить Telegram")
    check = "\n".join(f"{k}={v}" for k,v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    actual = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(actual, received):
        raise HTTPException(401, "Неверная подпись Telegram")
    if abs(int(time.time()) - int(pairs.get("auth_date","0"))) > 86400:
        raise HTTPException(401, "Сессия устарела. Перезапусти приложение")
    try:
        return json.loads(pairs["user"])
    except Exception:
        raise HTTPException(401, "Не удалось прочитать профиль Telegram")

def tg_user(request):
    return auth(request.headers.get("X-Telegram-Init-Data",""))

async def ensure_user(user):
    uid, username = int(user["id"]), user.get("username","")
    async with aiosqlite.connect(DB) as db:
        await db.execute("INSERT OR IGNORE INTO users(user_id,username) VALUES(?,?)",(uid,username))
        await db.execute("UPDATE users SET username=? WHERE user_id=?",(username,uid))
        cur = await db.execute("SELECT points,last_daily FROM users WHERE user_id=?",(uid,))
        row = await cur.fetchone()
        await db.commit()
    return {"id":uid,"username":username,"points":row[0],"last_daily":row[1]}

async def profile(user):
    u = await ensure_user(user)
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT item_id,quantity FROM inventory WHERE user_id=? AND quantity>0",(u["id"],))
        rows = await cur.fetchall()
    catalog = {x["id"]:x for x in ITEMS}
    u["inventory"] = [{**catalog[i],"quantity":q} for i,q in rows if i in catalog]
    return u

@dp.message(CommandStart())
async def start(message: Message):
    if URL:
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Открыть NFTPLAY 🎮", web_app=WebAppInfo(url=URL))
        ]])
        await message.answer("Добро пожаловать в NFTPLAY! Играй, выполняй задания и собирай цифровые предметы. Очки виртуальные и не имеют денежной стоимости.", reply_markup=kb)
    else:
        await message.answer("NFTPLAY готов. Добавь PUBLIC_URL в .env после размещения приложения на HTTPS.")


@asynccontextmanager
async def lifespan(app):
    await init_db()
    await start_bot()
    try:
        yield
    finally:
        await stop_bot()


app = FastAPI(title="NFTPLAY", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE/"static"), name="static")

@app.get("/")
async def home():
    return FileResponse(BASE/"static"/"index.html")

@app.get("/api/me")
async def me(request: Request):
    return await profile(tg_user(request))

@app.post("/api/daily")
async def daily(request: Request):
    user = tg_user(request); u = await ensure_user(user)
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT date(last_daily),date('now') FROM users WHERE user_id=?",(u["id"],))
        last,today = await cur.fetchone()
        if last == today:
            raise HTTPException(400,"Бонус уже получен сегодня")
        await db.execute("UPDATE users SET points=points+50,last_daily=datetime('now') WHERE user_id=?",(u["id"],))
        await db.commit()
    return await profile(user)

@app.post("/api/task/{task_id}")
async def task(task_id: str, request: Request):
    user = tg_user(request)
    if task_id not in {"welcome","collection"}:
        raise HTTPException(404,"Задание не найдено")
    u = await ensure_user(user)
    reward = 25 if task_id == "welcome" else 40
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT completed FROM tasks WHERE user_id=? AND task_id=?",(u["id"],task_id))
        row = await cur.fetchone()
        if row and row[0]:
            raise HTTPException(400,"Задание уже выполнено")
        await db.execute("INSERT OR REPLACE INTO tasks(user_id,task_id,completed) VALUES(?,?,1)",(u["id"],task_id))
        await db.execute("UPDATE users SET points=points+? WHERE user_id=?",(reward,u["id"]))
        await db.commit()
    return await profile(user)

@app.post("/api/upgrade/{item_id}")
async def upgrade(item_id: str, request: Request):
    user = tg_user(request)
    if item_id not in {x["id"] for x in ITEMS}:
        raise HTTPException(404,"Предмет не найден")
    u = await ensure_user(user); cost = 30
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT points FROM users WHERE user_id=?",(u["id"],))
        points = (await cur.fetchone())[0]
        if points < cost:
            raise HTTPException(400,"Недостаточно очков")
        await db.execute("UPDATE users SET points=points-? WHERE user_id=?",(cost,u["id"]))
        await db.execute("INSERT INTO inventory(user_id,item_id,quantity) VALUES(?,?,1) ON CONFLICT(user_id,item_id) DO UPDATE SET quantity=quantity+1",(u["id"],item_id))
        await db.commit()
    return await profile(user)

async def start_bot():
    if bot:
        await bot.delete_webhook(drop_pending_updates=False)
        app.state.polling_task = asyncio.create_task(dp.start_polling(bot))

async def stop_bot():
    task = getattr(app.state,"polling_task",None)
    if task: task.cancel()
    if bot: await bot.session.close()
