import os
import json
import asyncio
from telegram import Update
from telegram.ext import Application, CommandHandler, ChatJoinRequestHandler, ChatMemberHandler, ContextTypes
from telegram.error import TelegramError, NetworkError, TimedOut

BOT_TOKEN = os.environ.get("BOT_TOKEN", "8816136841:AAFPZPrrz_7CHuotaUHMHCKZNOhwYowtFYc")
GROUP_ID = int(os.environ.get("GROUP_ID", "-1001234567890"))
TARGET_MEMBERS = int(os.environ.get("TARGET_MEMBERS", "5000"))
DATA_FILE = "join_queue.json"

file_lock = asyncio.Lock()
process_lock = asyncio.Lock()

def load_queue():
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []

def save_queue(queue):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(queue, f, ensure_ascii=False, indent=2)

async def add_to_queue(user_id: int):
    async with file_lock:
        queue = load_queue()
        if user_id not in queue:
            queue.append(user_id)
            save_queue(queue)

async def approve_needed_users(context: ContextTypes.DEFAULT_TYPE):
    async with process_lock:
        try:
            count = await context.bot.get_chat_member_count(GROUP_ID)
        except TelegramError:
            return

        if count >= TARGET_MEMBERS:
            return

        needed = TARGET_MEMBERS - count
        approved_now = 0

        while approved_now < needed:
            async with file_lock:
                queue = load_queue()
                if not queue:
                    break
                next_user_id = queue.pop(0)
                save_queue(queue)

            try:
                await context.bot.approve_chat_join_request(chat_id=GROUP_ID, user_id=next_user_id)
                approved_now += 1
                await asyncio.sleep(1.2)
            except TelegramError:
                continue

async def handle_join_request(update: Update, context: ContextTypes.DEFAULT_TYPE):
    req = update.chat_join_request
    if not req or req.chat.id != GROUP_ID:
        return
    await add_to_queue(req.from_user.id)
    await approve_needed_users(context)

async def handle_member_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    member_update = update.chat_member
    if not member_update or member_update.chat.id != GROUP_ID:
        return

    old_status = member_update.old_chat_member.status if member_update.old_chat_member else None
    new_status = member_update.new_chat_member.status if member_update.new_chat_member else None

    active_statuses = {"member", "administrator", "owner", "restricted"}
    inactive_statuses = {"left", "kicked", "banned"}

    if old_status in active_statuses and new_status in inactive_statuses:
        await approve_needed_users(context)

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("سلاو من کار دەکەم")

async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or update.effective_chat.id != GROUP_ID:
        return
    try:
        count = await context.bot.get_chat_member_count(GROUP_ID)
    except TelegramError:
        count = -1

    async with file_lock:
        queue_len = len(load_queue())

    text = f"Members: {count}/{TARGET_MEMBERS}\nQueued requests: {queue_len}"
    await update.message.reply_text(text)

async def cmd_setlimit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global TARGET_MEMBERS
    if not update.effective_chat or update.effective_chat.id != GROUP_ID:
        return
    if not context.args:
        await update.message.reply_text("Usage: /setlimit 5000")
        return
    try:
        val = int(context.args[0])
        if val < 1:
            raise ValueError
        TARGET_MEMBERS = val
        await update.message.reply_text(f"Target set to: {TARGET_MEMBERS}")
        await approve_needed_users(context)
    except ValueError:
        await update.message.reply_text("Invalid number")

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    if isinstance(context.error, (NetworkError, TimedOut)):
        return

def main():
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .connect_timeout(30.0)
        .read_timeout(30.0)
        .write_timeout(30.0)
        .build()
    )

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(ChatJoinRequestHandler(handle_join_request))
    app.add_handler(ChatMemberHandler(handle_member_update, ChatMemberHandler.CHAT_MEMBER))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("setlimit", cmd_setlimit))
    app.add_error_handler(error_handler)

    app.run_polling(allowed_updates=["message", "chat_member", "chat_join_request"])

if __name__ == "__main__":
    main()
    
