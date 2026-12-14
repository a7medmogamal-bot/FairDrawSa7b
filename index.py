import os
import json
import asyncio
import random
import hashlib
import requests
from datetime import datetime, timedelta
from flask import Flask, request, send_from_directory, Response
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, Bot
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters

# ==========================================
# 1. الإعدادات
# ==========================================
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID", "@FairDrawSa7b")
CHANNEL_LINK = os.getenv("CHANNEL_LINK", "https://t.me/FairDrawSa7b")
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x]

FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "fairdrawsa7b")
FIREBASE_API_KEY = os.getenv("FIREBASE_API_KEY")
FIRESTORE_URL = f"https://firestore.googleapis.com/v1/projects/{FIREBASE_PROJECT_ID}/databases/(default)/documents"

app = Flask(__name__)
bot = Bot(token=BOT_TOKEN)

# ==========================================
# 2. دوال Firebase
# ==========================================
def firestore_create(collection, data):
    url = f"{FIRESTORE_URL}/{collection}?key={FIREBASE_API_KEY}"
    fields = {}
    for k, v in data.items():
        if v is None: continue
        if isinstance(v, bool): fields[k] = {"booleanValue": v}
        elif isinstance(v, int): fields[k] = {"integerValue": str(v)}
        elif isinstance(v, str): fields[k] = {"stringValue": v}
        elif isinstance(v, datetime): fields[k] = {"timestampValue": v.isoformat() + "Z"}
    res = requests.post(url, json={"fields": fields})
    return res.json().get('name', '').split('/')[-1]

def firestore_get(collection, filters=None):
    url = f"{FIRESTORE_URL}/{collection}?key={FIREBASE_API_KEY}"
    res = requests.get(url)
    docs = res.json().get('documents', [])
    results = []
    for doc in docs:
        fields = doc.get('fields', {})
        item = {}
        for k, v in fields.items():
            if 'stringValue' in v: item[k] = v['stringValue']
            elif 'integerValue' in v: item[k] = int(v['integerValue'])
            elif 'booleanValue' in v: item[k] = v['booleanValue']
            elif 'timestampValue' in v: item[k] = v['timestampValue']
        item['id'] = doc.get('name', '').split('/')[-1]
        results.append(item)
    if filters:
        for key, val in filters.items():
            results = [r for r in results if str(r.get(key)) == str(val)]
    return results

def firestore_update(collection, doc_id, data):
    url = f"{FIRESTORE_URL}/{collection}/{doc_id}?key={FIREBASE_API_KEY}"
    fields = {}
    for k, v in data.items():
        if isinstance(v, str): fields[k] = {"stringValue": v}
        elif isinstance(v, int): fields[k] = {"integerValue": str(v)}
        elif isinstance(v, bool): fields[k] = {"booleanValue": v}
    requests.patch(url, json={"fields": fields})

# ==========================================
# 3. دوال مساعدة
# ==========================================
def is_admin(uid: int) -> bool: return uid in ADMIN_IDS

async def is_subscribed(bot_instance, user_id: int) -> bool:
    try:
        m = await bot_instance.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return m.status in ("member", "administrator", "creator")
    except: return False

def generate_seed(ids: list) -> str:
    return hashlib.sha256(",".join(str(i) for i in sorted(ids)).encode()).hexdigest()

# ==========================================
# 4. لوحة التحكم (BotFather Style)
# ==========================================
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text(
            "أهلاً بيك في **FairDrawSa7b**! 🎲\n\nأنا بوت سحوبات عادل وشفاف.\nللاستخدام، لازم تكون مشرف في جروب وتضيفني فيه.",
            parse_mode="Markdown"
        )
        return
    text = "🤖 **أهلاً بك في لوحة التحكم!**\n\nمن هنا تقدر تتحكم في كل حاجة تخص السحوبات."
    keyboard = [
        [InlineKeyboardButton("🚀 إنشاء سحب جديد", callback_data="panel_new")],
        [InlineKeyboardButton("📊 الإحصائيات", callback_data="panel_stats"), InlineKeyboardButton("⚙️ الإعدادات", callback_data="panel_settings")]
    ]
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def show_dashboard(update_or_query, context, is_edit=False):
    ud = context.user_data
    title, prize = ud.get('draft_title', 'غير محدد ❌'), ud.get('draft_prize', 'غير محدد ❌')
    winners, max_p, duration = ud.get('draft_winners', 1), ud.get('draft_max_p', 0), ud.get('draft_duration', 0)
    max_p_text = "مفتوح" if max_p == 0 else str(max_p)
    duration_text = "بدون وقت" if duration == 0 else f"{duration} دقيقة [Beta]"
    text = f"⚙️ **إعداد السحب**\n\n📝 الاسم: {title}\n🎁 الجايزة: {prize}\n🏆 الفائزين: {winners}\n👥 الحد الأقصى: {max_p_text}\n⏳ المدة: {duration_text}\n\nاضغط على أي زر للتعديل."
    keyboard = [
        [InlineKeyboardButton("✏️ الاسم", callback_data="dash_title"), InlineKeyboardButton("🎁 الجايزة", callback_data="dash_prize")],
        [InlineKeyboardButton(f"🏆 الفائزين ({winners})", callback_data="dash_winners"), InlineKeyboardButton(f"👥 الحد الأقصى ({max_p_text})", callback_data="dash_maxp")],
        [InlineKeyboardButton(f"⏳ المدة ({duration_text})", callback_data="dash_duration")],
        [InlineKeyboardButton("🚀 إرسال السحب للجروب", callback_data="dash_send")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    if is_edit: await update_or_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else: await update_or_query.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def handle_text_input(update: Update, context):
    waiting = context.user_data.get('waiting_for')
    if not waiting: return
    text, ud = update.message.text, context.user_data
    if waiting == 'title': ud['draft_title'] = text
    elif waiting == 'prize': ud['draft_prize'] = text
    elif waiting in ('winners', 'maxp', 'duration'):
        try:
            val = int(text)
            if waiting == 'winners': ud['draft_winners'] = max(1, val)
            elif waiting == 'maxp': ud['draft_max_p'] = max(0, val)
            elif waiting == 'duration': ud['draft_duration'] = max(0, val)
        except: return await update.message.reply_text("❌ رقم غير صحيح.")
    ud['waiting_for'] = None
    await update.message.reply_text("✅ تم التحديث!")
    await show_dashboard(update, context)

async def on_dashboard_button(update: Update, context):
    q = update.callback_query
    if not is_admin(q.from_user.id): return await q.answer("❌ للمشرفين فقط.", show_alert=True)
    data, ud = q.data, context.user_data
    if data == "panel_new":
        await q.answer()
        ud.update({'draft_title': None, 'draft_prize': None, 'draft_winners': 1, 'draft_max_p': 0, 'draft_duration': 0, 'waiting_for': None, 'target_chat_id': q.message.chat_id})
        await show_dashboard(q, context)
    elif data == "panel_stats":
        await q.answer()
        await q.message.reply_text(f"📊 **الإحصائيات:**\n\nإجمالي السحوبات: {len(firestore_get('giveaways'))}")
    elif data == "panel_settings":
        await q.answer()
        await q.message.reply_text("⚙️ **الإعدادات:**\n\nقريباً...")
    elif data == "dash_title": ud['waiting_for'] = 'title'; await q.message.reply_text("✏️ اكتب الاسم:")
    elif data == "dash_prize": ud['waiting_for'] = 'prize'; await q.message.reply_text("🎁 اكتب الجايزة:")
    elif data == "dash_winners": ud['waiting_for'] = 'winners'; await q.message.reply_text("🏆 عدد الفائزين:")
    elif data == "dash_maxp": ud['waiting_for'] = 'maxp'; await q.message.reply_text("👥 الحد الأقصى (0 للمفتوح):")
    elif data == "dash_duration": ud['waiting_for'] = 'duration'; await q.message.reply_text("⏳ المدة بالدقايق (0 بدون) [Beta]:")
    elif data == "dash_send":
        if not ud.get('draft_title') or not ud.get('draft_prize'): return await q.answer("⚠️ حدد الاسم والجايزة!", show_alert=True)
        chat_id, duration_mins = ud.get('target_chat_id'), ud.get('draft_duration', 0)
        end_time = datetime.utcnow() + timedelta(minutes=duration_mins) if duration_mins > 0 else None
        gid = firestore_create("giveaways", {
            "chat_id": chat_id, "title": ud['draft_title'], "prize": ud['draft_prize'],
            "max_participants": ud.get('draft_max_p', 0), "winners_count": ud.get('draft_winners', 1),
            "status": "active", "end_time": end_time, "message_id": None, "created_at": datetime.utcnow()
        })
        g = {"id": gid, "title": ud['draft_title'], "prize": ud['draft_prize'], "max_participants": ud.get('draft_max_p', 0), "winners_count": ud.get('draft_winners', 1)}
        text, kb = build_giveaway_message(g, 0, True, end_time)
        msg = await context.bot.send_message(chat_id=chat_id, text=text, reply_markup=kb, parse_mode="Markdown")
        firestore_update("giveaways", gid, {"message_id": msg.message_id})
        await q.edit_message_text(f"✅ **تم إرسال السحب!**\n\n🎰 {g['title']}")
        for key in list(ud.keys()): ud.pop(key, None)

# ==========================================
# 5. التفاعل والسحب
# ==========================================
def build_giveaway_message(g: dict, count: int, is_admin_user: bool, end_time=None):
    max_p = g.get('max_participants', 0)
    text = f"🎰 **{g['title']}**\n\n🎁 الجايزة: **{g['prize']}**\n🏆 الفائزين: **{g.get('winners_count', 1)}**\n👥 المشاركين: **{count}** / {max_p if max_p > 0 else 'مفتوح'}\n"
    if end_time and (end_time - datetime.utcnow()).total_seconds() > 0:
        mins, secs = divmod(int((end_time - datetime.utcnow()).total_seconds()), 60)
        text += f"⏳ **متبقي:** `{mins:02d}:{secs:02d}` [Beta]\n"
    text += f"\n🔗 القناة: {CHANNEL_LINK}\n\nاضغط انضمام للمشاركة!"
    buttons = [[InlineKeyboardButton("🎉 انضمام", callback_data="join"), InlineKeyboardButton("⏰ فكرني", callback_data="remind")]]
    if is_admin_user: buttons.append([InlineKeyboardButton("🎲 بدء السحب", callback_data="draw"), InlineKeyboardButton("🛑 إلغاء", callback_data="cancel")])
    return text, InlineKeyboardMarkup(buttons)

async def on_button(update: Update, context):
    q = update.callback_query
    user, chat_id, data = q.from_user, q.message.chat_id, q.data
    if data == "join":
        active = firestore_get("giveaways", {"chat_id": str(chat_id), "status": "active"})
        if not active: return await q.answer("⚠️ السحب انتهى!", show_alert=True)
        g = active[0]
        if not await is_subscribed(context.bot, user.id): return await q.answer(f"❌ لازم تنضم للقناة:\n{CHANNEL_LINK}", show_alert=True)
        if firestore_get(f"giveaways/{g['id']}/participants", {"user_id": str(user.id)}): return await q.answer("⚠️ مسجل بالفعل!", show_alert=True)
        firestore_create(f"giveaways/{g['id']}/participants", {"user_id": user.id, "first_name": user.first_name or "", "username": user.username or ""})
        await q.answer(f"✅ تم تسجيلك!")
    elif data == "draw":
        if not is_admin(user.id): return await q.answer("❌ للمشرفين فقط.", show_alert=True)
        active = firestore_get("giveaways", {"chat_id": str(chat_id), "status": "active"})
        if not active: return await q.answer("مفيش سحب.", show_alert=True)
        await q.answer()
        await do_draw(chat_id, context, reply_to=q.message, gid=active[0]['id'])
    elif data == "cancel":
        if not is_admin(user.id): return await q.answer("❌ للمشرفين فقط.", show_alert=True)
        active = firestore_get("giveaways", {"chat_id": str(chat_id), "status": "active"})
        if active: firestore_update("giveaways", active[0]['id'], {"status": "cancelled"}); await q.answer("🛑 اتلغى"); await q.edit_message_text("🛑 تم إلغاء السحب.")

async def do_draw(chat_id, context, reply_to, gid):
    g_docs = firestore_get("giveaways", {"id": gid})
    if not g_docs: return
    g = g_docs[0]
    ps = firestore_get(f"giveaways/{gid}/participants")
    if not ps: return await reply_to.send_message(chat_id=chat_id, text="😅 مفيش مشاركين.")
    valid = [p for p in ps if await is_subscribed(context.bot, p["user_id"])]
    if not valid:
        firestore_update("giveaways", gid, {"status": "ended"})
        return await reply_to.send_message(chat_id=chat_id, text="❌ كل المشاركين خرجوا.")
    seed = generate_seed([p["user_id"] for p in valid])
    random.seed(seed)
    shuffled = random.sample(valid, len(valid))
    selected = shuffled[:g.get('winners_count', 1)]
    txt = f"🏆 **نتيجة {g['title']}!**\n\n"
    for idx, w in enumerate(selected, start=1): txt += f"{idx}. **{w['first_name']}**\n"
    txt += f"\n🎁 الجايزة: **{g['prize']}**\n🔐 `Seed: {seed[:16]}...`"
    firestore_update("giveaways", gid, {"status": "ended", "seed": seed})
    await reply_to.send_message(chat_id=chat_id, text=txt, parse_mode="Markdown")

# ==========================================
# 6. Vercel Routes (Webhook & Cron & Web Page)
# ==========================================
@app.route('/webhook', methods=['POST'])
def webhook():
    try:
        update_data = request.get_json(force=True)
        application = Application.builder().token(BOT_TOKEN).build()
        application.add_handler(CommandHandler("start", cmd_start))
        application.add_handler(CommandHandler("new", cmd_start))
        application.add_handler(CallbackQueryHandler(on_dashboard_button, pattern="^(dash_|panel_)"))
        application.add_handler(CallbackQueryHandler(on_button, pattern="^(join|remind|draw|cancel)$"))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_input))
        update = Update.de_json(update_data, application.bot)
        asyncio.run(application.process_update(update))
        return "OK", 200
    except Exception as e: return str(e), 500

@app.route('/cron', methods=['GET'])
def cron_job():
    try: asyncio.run(check_and_draw_cron()); return "Cron Done", 200
    except Exception as e: return str(e), 500

async def check_and_draw_cron():
    now = datetime.utcnow()
    for g in firestore_get("giveaways", {"status": "active"}):
        end_time_str = g.get('end_time')
        if not end_time_str: continue
        try: end_time = datetime.fromisoformat(end_time_str.replace('Z', '+00:00'))
        except: continue
        if end_time.replace(tzinfo=None) <= now:
            chat_id, gid = g['chat_id'], g['id']
            await bot.send_message(chat_id=chat_id, text="⏰ **انتهى الوقت! جاري السحب...**")
            class FakeMessage:
                async def send_message(self, chat_id, text, **kwargs): await bot.send_message(chat_id=chat_id, text=text, **kwargs)
            class FakeContext:
                def __init__(self, bot_instance): self.bot = bot_instance
            await do_draw(chat_id, FakeContext(bot), reply_to=FakeMessage(), gid=gid)

@app.route('/roulette.js')
def serve_roulette(): return send_from_directory('.', 'roulette.js')

@app.route('/')
def home():
    # هنا السر: بنقدم صفحة HTML صغيرة بتستدعي الجافاسكريبت
    html_content = """
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>FairDrawSa7b - الروليت</title>
        <script src="https://telegram.org/js/telegram-web-app.js"></script>
    </head>
    <body>
        <!-- الجافاسكريبت هو اللي هيبني كل حاجة جوه الـ body -->
        <script src="/roulette.js"></script>
    </body>
    </html>
    """
    return Response(html_content, mimetype='text/html')
