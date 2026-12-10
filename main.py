# -*- coding: utf-8 -*-
# تحميل ملف .env (اختياري) قبل أي استيراد
import os as _os
_env_path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".env")
if _os.path.exists(_env_path):
    with open(_env_path, "r", encoding="utf-8") as _f:
        for _line in _f:
            _line = _line.strip()
            if not _line or _line.startswith("#") or "=" not in _line:
                continue
            _k, _v = _line.split("=", 1)
            _k, _v = _k.strip(), _v.strip().strip('"').strip("'")
            if _k and _v:
                _os.environ.setdefault(_k, _v)

"""
Friend Bot V5
- بوتات صديقة (friend) وبوتات مجموعة (group) داخل اللعبة بنفس الأوامر
- لوحة تحكم تيليجرام: إضافة / إيقاف / تشغيل / حذف / تغيير النوع / سجل / إحصائيات / حظر / صيانة
"""
import asyncio
import html
import logging
import os
import time

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import (ApplicationBuilder, CallbackQueryHandler, CommandHandler, ContextTypes)

import admin
import messages
import ui
from fleet import MAX_MESSEG, MODES, SESSION_MAX_SECONDS, SESSION_MIN_SECONDS, fmt_duration, parse_duration, TOGGLEABLE, fleet, mask

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
log = logging.getLogger("main")

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
if not TELEGRAM_BOT_TOKEN:
    raise SystemExit("حط TELEGRAM_BOT_TOKEN في المتغيرات (توكن البوت من @BotFather)")

MODE_AR = {"friend": "صديق", "group": "مجموعة"}
STATE_AR = {"online": "أونلاين", "logging_in": "جاري الدخول", "error": "خطأ", "stopped": "متوقف", "offline": "غير متصل"}
_APP = {"app": None}


# ═══════════════════════════ أدوات العرض ═══════════════════════════
def _uptime(sec):
    sec = int(sec)
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m, _ = divmod(r, 60)
    return (f"{d}ي " if d else "") + (f"{h}س " if h or d else "") + f"{m}د"


def _kb(rows):
    return InlineKeyboardMarkup([[InlineKeyboardButton(t, callback_data=d) for t, d in row] for row in rows])


async def _edit(q, text, kb=None):
    try:
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit failed: %s", e)


def home_view():
    c = fleet.counts()
    s = fleet.settings
    text = ui.card("🎛", "لوحة التحكم", None, [
        ("🟢", "أونلاين", f"{c['online']}/{c['total']}"),
        ("🟠", "مشغولين", c["busy"]),
        ("👥", "صديق · مجموعة", f"{c['friend']} · {c['group']}"),
        ("💬", "أوامر اليوم", fleet.today_commands()),
        ("🚫", "محظورين", len(s["banned"])),
        ("🛠", "الصيانة", "شغالة" if s["maintenance"] else "مطفية"),
    ], "اختر من الأزرار")
    kb = _kb([
        [("📋 البوتات", "p:list"), ("📊 الإحصائيات", "p:stats")],
        [("➕ إضافة بوت", "p:add"), ("🛠 الصيانة: " + ("إيقاف" if s["maintenance"] else "تشغيل"), "p:maint")],
        [("▶ تشغيل الكل", "p:sall"), ("⏹ إيقاف الكل", "p:xall")],
        [("🔄 تحديث", "p:home")],
    ])
    return text, kb


def list_view():
    recs = sorted(fleet.recs.values(), key=lambda r: r.id)
    if not recs:
        return ui.card("📋", "البوتات", "ما في بوتات بعد", (), "أضف بوت بـ /addbot uid:pass"), _kb([[("➕ إضافة", "p:add"), ("⬅ رجوع", "p:home")]])
    rows = []
    for r in recs:
        label = f"{fleet.emoji(r)} #{r.id} · {MODE_AR[r.mode]} · {r.name or mask(r.uid)}"
        rows.append([(label, f"b:{r.id}")])
    rows.append([("🔄 تحديث", "p:list"), ("⬅ رجوع", "p:home")])
    return ui.card("📋", "البوتات", f"العدد: {len(recs)}  ·  🟢 متاح  🟠 مشغول  🟡 يدخل  🔴 خطأ  ⚫ متوقف"), _kb(rows)


def bot_view(r):
    i = fleet.info(r)
    rows = [("🔹", "الحالة", STATE_AR.get(r.state, r.state) + (" (مشغول)" if i["busy"] else "")),
            ("🎮", "الاسم", r.name or "—"), ("🆔", "الحساب", i["uid"]), ("🔀", "النوع", MODE_AR[r.mode]),
            ("⏱", "المدة", _uptime(i["uptime"]) if i["uptime"] else "—"), ("💬", "أوامر", r.commands),
            ("🔁", "دخولات", r.logins), ("⚠️", "أخطاء", r.errors)]
    if i["session"]:
        rows.append(("🎵", "جلسة", i["session"]))
    if r.last_error:
        rows.append(("❗", "آخر خطأ", r.last_error[:60]))
    text = ui.card("🤖", f"بوت #{r.id}", None, rows, "الأزرار تحت")
    other = "group" if r.mode == "friend" else "friend"
    kb = _kb([
        [("⏹ إيقاف" if r.enabled else "▶ تشغيل", f"bt:{r.id}"), ("🔁 إعادة تشغيل", f"br:{r.id}")],
        [(f"🔀 حوّل إلى {MODE_AR[other]}", f"bm:{r.id}"), ("📜 السجل", f"bl:{r.id}")],
        [("🗑 حذف", f"bd:{r.id}"), ("⬅ رجوع", "p:list")],
    ])
    return text, kb


def stats_view():
    cmds = ", ".join(f"/{k} {v}" for k, v in fleet.top("commands", 6)) or "—"
    users = "\n".join(f"│ 👤 <code>{html.escape(mask(u))}</code> ‹{n}›" for u, n in fleet.top("users", 5)) or "│ —"
    per = "\n".join(f"│ #{r.id} {html.escape(r.name or mask(r.uid))} ‹{r.commands}›" for r in sorted(fleet.recs.values(), key=lambda x: -x.commands)[:6]) or "│ —"
    text = (f"╭─ 📊 <b>الإحصائيات</b>  {ui.BOT_EMOJI}\n│ 💬 اليوم ‹<code>{fleet.today_commands()}</code>›\n"
            f"│ 🔥 أكثر الأوامر: {html.escape(cmds)}\n│\n│ <b>أكثر اللاعبين:</b>\n{users}\n│\n│ <b>حسب البوت:</b>\n{per}\n╰─")
    return text, _kb([[("🔄 تحديث", "p:stats"), ("⬅ رجوع", "p:home")]])


async def notify_admins(text):
    app = _APP["app"]
    if not app:
        return
    ids = {admin.OWNER_ID} | {int(x) for x in admin.cfg().get("admins", [])}
    for uid in ids:
        try:
            await app.bot.send_message(uid, text)
        except Exception:
            pass


# ═══════════════════════════ /start (للجميع) ═══════════════════════════
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    friends = [r for r in fleet.recs.values() if r.state == "online" and r.mode == "friend" and r.bot]
    groups = [r for r in fleet.recs.values() if r.state == "online" and r.mode == "group" and r.bot]
    rows = [("🤝", r.bot.name or "بوت", r.bot.uid) for r in friends[:8]]
    text = ui.card("🤖", ui.BOT_NAME, "أضف أحد البوتات صديق في اللعبة، وأرسل له /help في الخاص", rows,
                   "أوامر: /5 /3 /6 · /em · /evo · /music · /admin")
    if groups:
        text += "\n\n" + ui.card("👥", "بوتات المجموعة", "ادعُها لفريقك وتقبل الدعوة، واكتب /help أو !help",
                                  [("🛡", r.bot.name or "بوت", r.bot.uid) for r in groups[:8]])
    await ui.reply(update.message, text)


# ═══════════════════════════ لوحة التحكم ═══════════════════════════
@admin._admin_only
async def panel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text, kb = home_view()
    await update.message.reply_text(text, parse_mode="HTML", reply_markup=kb)


async def panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not admin.is_admin(q.from_user.id):
        await q.answer("للأدمن فقط", show_alert=True)
        return
    kind, _, arg = q.data.partition(":")
    await q.answer()
    if kind == "p":
        if arg == "home":
            await _edit(q, *home_view())
        elif arg == "list":
            await _edit(q, *list_view())
        elif arg == "stats":
            await _edit(q, *stats_view())
        elif arg == "add":
            await _edit(q, ui.card("➕", "إضافة بوت", "أرسل الأمر:\n<code>/addbot uid:pass</code>\n<code>/addbot uid:pass group</code>",
                                   [("💡", "النوع", "friend = صديق · group = مجموعة")],
                                   "الرسالة اللي فيها كلمة السر تنحذف تلقائياً"),
                        _kb([[("⬅ رجوع", "p:home")]]))
        elif arg == "maint":
            fleet.settings["maintenance"] = not fleet.settings["maintenance"]
            fleet.save()
            await _edit(q, *home_view())
        elif arg == "sall":
            await fleet.start_all()
            await _edit(q, *home_view())
        elif arg == "xall":
            await fleet.stop_all()
            await _edit(q, *home_view())
        return
    r = fleet.get(arg)
    if not r:
        await _edit(q, ui.err("البوت غير موجود"), _kb([[("⬅ رجوع", "p:list")]]))
        return
    if kind == "b":
        await _edit(q, *bot_view(r))
    elif kind == "bt":
        if r.enabled:
            await fleet.stop_bot(r)
        else:
            await fleet.start_bot(r)
        await _edit(q, *bot_view(r))
    elif kind == "br":
        await fleet.restart_bot(r)
        await _edit(q, *bot_view(r))
    elif kind == "bm":
        fleet.set_mode(r, "group" if r.mode == "friend" else "friend")
        await _edit(q, *bot_view(r))
    elif kind == "bl":
        lines = "\n".join(r.log) or "السجل فاضي"
        await _edit(q, f"╭─ 📜 <b>سجل بوت #{r.id}</b>\n<pre>{html.escape(lines[-3000:])}</pre>\n╰─",
                    _kb([[("🔄 تحديث", f"bl:{r.id}"), ("⬅ رجوع", f"b:{r.id}")]]))
    elif kind == "bd":
        await _edit(q, ui.card("🗑", "تأكيد الحذف", f"تحذف البوت #{r.id} نهائياً؟", [("🆔", "الحساب", mask(r.uid))]),
                    _kb([[("✅ نعم احذف", f"bdc:{r.id}"), ("❌ إلغاء", f"b:{r.id}")]]))
    elif kind == "bdc":
        await fleet.delete_bot(r)
        await _edit(q, *list_view())


# ═══════════════════════════ أوامر إدارة البوتات ═══════════════════════════
def _need_bot(args):
    if not args:
        return None
    return fleet.get(args[0])


@admin._admin_only
async def bots_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(*list_view()[:1], parse_mode="HTML", reply_markup=list_view()[1])


@admin._admin_only
async def addbot_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/addbot uid:pass [friend|group] [region]"""
    msg = update.message
    usage = ui.usage("/addbot", "uid:pass [friend|group] [region]", "/addbot 123456789:pass group")
    args = context.args
    try:
        await msg.delete()                    # نحذف رسالة كلمة السر
    except Exception:
        pass
    if not args or ":" not in args[0]:
        await context.bot.send_message(msg.chat_id, usage, parse_mode="HTML")
        return
    uid, pw = args[0].split(":", 1)
    uid, pw = uid.strip(), pw.strip()
    mode = next((a for a in args[1:] if a in MODES), "friend")
    region = next((a.upper() for a in args[1:] if a not in MODES and a.isalpha() and len(a) <= 4), "ME")
    if not uid.isdigit() or not pw:
        await context.bot.send_message(msg.chat_id, ui.err("الصيغة غلط", "uid لازم أرقام"), parse_mode="HTML")
        return
    r = fleet.add_bot(uid, pw, region, mode)
    if not r:
        await context.bot.send_message(msg.chat_id, ui.err("الحساب مضاف من قبل", mask(uid)), parse_mode="HTML")
        return
    fleet._launch(r)
    await context.bot.send_message(msg.chat_id, ui.ok("تمت إضافة البوت", "جاري تسجيل الدخول",
                                                      [("🔢", "الرقم", f"#{r.id}"), ("🔀", "النوع", MODE_AR[mode]),
                                                       ("🆔", "الحساب", mask(uid))],
                                                      "تابعه من /panel"), parse_mode="HTML")


def _bot_cmd(action):
    @admin._admin_only
    async def _cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        r = _need_bot(context.args)
        if not r:
            await ui.reply(update.message, ui.usage(f"/{action}", "‹رقم_البوت›", f"/{action} 1") + "\n\n<i>الأرقام: /bots</i>")
            return
        if action == "stopbot":
            await fleet.stop_bot(r)
            await ui.reply(update.message, ui.stopped(f"بوت #{r.id} توقف"))
        elif action == "startbot":
            await fleet.start_bot(r)
            await ui.reply(update.message, ui.ok("تم التشغيل", f"بوت #{r.id} يشتغل الحين"))
        elif action == "restartbot":
            await fleet.restart_bot(r)
            await ui.reply(update.message, ui.ok("إعادة تشغيل", f"بوت #{r.id} يسجل دخول من جديد"))
        elif action == "delbot":
            rid = r.id
            await fleet.delete_bot(r)
            await ui.reply(update.message, ui.ok("تم الحذف", f"بوت #{rid} انحذف"))
    return _cmd


@admin._admin_only
async def mode_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    r = _need_bot(context.args)
    if not r or len(context.args) < 2 or context.args[1] not in MODES:
        await ui.reply(update.message, ui.usage("/mode", "‹رقم_البوت› friend|group", "/mode 2 group"))
        return
    fleet.set_mode(r, context.args[1])
    await ui.reply(update.message, ui.ok("تم تغيير النوع", f"بوت #{r.id}", [("🔀", "النوع", MODE_AR[r.mode])]))


@admin._admin_only
async def stopall_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    n = sum(1 for r in fleet.recs.values() if r.state != "stopped")
    await fleet.stop_all()
    await ui.reply(update.message, ui.ok("تم إيقاف كل البوتات", "ما في بوت شغال", [("⏹", "أوقفت", n)], "للتشغيل: /startall"))


@admin._admin_only
async def startall_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await fleet.start_all()
    await ui.reply(update.message, ui.ok("تم تشغيل كل البوتات", "جاري تسجيل الدخول", [("▶", "العدد", len(fleet.recs))]))


@admin._admin_only
async def log_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    r = _need_bot(context.args)
    if not r:
        await ui.reply(update.message, ui.usage("/log", "‹رقم_البوت›", "/log 1"))
        return
    lines = "\n".join(r.log) or "السجل فاضي"
    await ui.reply(update.message, f"╭─ 📜 <b>سجل بوت #{r.id}</b>\n<pre>{html.escape(lines[-3500:])}</pre>\n╰─")


# ═══════════════════════════ اللاعبين والأوامر داخل اللعبة ═══════════════════════════
@admin._admin_only
async def maint_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/maint on [رسالة] | /maint off"""
    a = context.args
    if not a or a[0] not in ("on", "off"):
        await ui.reply(update.message, ui.usage("/maint", "on|off [رسالة]", "/maint on البوت تحت التحديث"))
        return
    on = a[0] == "on"
    fleet.settings["maintenance"] = on
    fleet.settings["maint_msg"] = (("[FFD700]🛠 " + " ".join(a[1:])) if on and len(a) > 1 else "")
    fleet.save()
    await ui.reply(update.message, ui.ok("الصيانة " + ("شغالة" if on else "مطفية"),
                                         "اللاعبين يشوفون رسالة الصيانة" if on else "رجع كل شي طبيعي"))


@admin._admin_only
async def ban_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or not context.args[0].isdigit():
        await ui.reply(update.message, ui.usage("/ban", "‹uid_اللاعب›", "/ban 1234567890"))
        return
    u = context.args[0]
    if u not in fleet.settings["banned"]:
        fleet.settings["banned"].append(u)
        fleet.save()
    await ui.reply(update.message, ui.ok("تم الحظر", "البوتات تتجاهل هذا اللاعب", [("🚫", "اللاعب", u)]))


@admin._admin_only
async def unban_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or context.args[0] not in fleet.settings["banned"]:
        await ui.reply(update.message, ui.err("اللاعب مو في قائمة الحظر", "القائمة: /banned"))
        return
    fleet.settings["banned"].remove(context.args[0])
    fleet.save()
    await ui.reply(update.message, ui.ok("تم فك الحظر", context.args[0]))


@admin._admin_only
async def banned_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    b = fleet.settings["banned"]
    await ui.reply(update.message, ui.card("🚫", "المحظورين", f"العدد: {len(b)}" if b else "ما في محظورين",
                                           [("🚫", "لاعب", u) for u in b[:30]], "/ban ‹uid› · /unban ‹uid›"))


@admin._admin_only
async def gcmd_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/gcmd ← الحالة  |  /gcmd off music  |  /gcmd on music"""
    a = context.args
    dis = fleet.settings["disabled_cmds"]
    if len(a) == 2 and a[0] in ("on", "off") and a[1] in TOGGLEABLE:
        if a[0] == "off" and a[1] not in dis:
            dis.append(a[1])
        if a[0] == "on" and a[1] in dis:
            dis.remove(a[1])
        fleet.save()
    rows = [("🔴" if t in dis else "🟢", "/" + t, "متوقف" if t in dis else "شغال") for t in TOGGLEABLE]
    await ui.reply(update.message, ui.card("⚙️", "أوامر اللعبة", "المدراء يستخدمونها دايماً", rows, "/gcmd off ‹أمر› · /gcmd on ‹أمر›"))


@admin._admin_only
async def gadmin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/gadmin add|del <uid> | /gadmin ← القائمة (مدراء اللعبة: /evos بدون تبريد أو حظر)"""
    a = context.args
    lst = fleet.settings["game_admins"]
    if len(a) == 2 and a[0] in ("add", "del") and a[1].isdigit():
        if a[0] == "add" and a[1] not in lst:
            lst.append(a[1])
        if a[0] == "del" and a[1] in lst:
            lst.remove(a[1])
        fleet.save()
    await ui.reply(update.message, ui.card("👑", "مدراء اللعبة", f"العدد: {len(lst)}" if lst else "ما في مدراء",
                                           [("👑", "لاعب", u) for u in lst[:30]], "/gadmin add|del ‹uid›"))


@admin._admin_only
async def time_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cur = int(fleet.settings.get("session_seconds", 0))
    cur_txt = fmt_duration(cur) if cur > 0 else "بدون حد"
    if not context.args:
        await ui.reply(update.message, ui.card("⏱", "مدة جلسة بوت المجموعة", f"الحالي: {cur_txt}", (), "/time 2m  ·  /time 90s  ·  /time off"))
        return
    v = parse_duration(context.args[0])
    if v is None or (v != 0 and not SESSION_MIN_SECONDS <= v <= SESSION_MAX_SECONDS):
        await ui.reply(update.message, ui.usage("/time", "‹مدة›", "/time 2m  (من 30s إلى 60m، أو off)"))
        return
    fleet.settings["session_seconds"] = v
    fleet.save()
    await ui.reply(update.message, ui.ok("تم", f"بوت المجموعة يبقى معك {fmt_duration(v)}" if v else "تم إلغاء حد الوقت", (), "يسري على الجلسات الجديدة"))


@admin._admin_only
async def edmsg_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cur = fleet.settings.get("max_msgs")
    if not context.args:
        await ui.reply(update.message, ui.card("✉️", "عدد رسائل /msg", f"الحالي: {cur} (الحد الأقصى {MAX_MESSEG})", (), "/edmsg ‹عدد›"))
        return
    try:
        v = int(context.args[0])
    except ValueError:
        await ui.reply(update.message, ui.usage("/edmsg", "‹عدد›", f"/edmsg {MAX_MESSEG}"))
        return
    if not 1 <= v <= MAX_MESSEG:
        await ui.reply(update.message, ui.usage("/edmsg", "‹عدد›", f"من 1 إلى {MAX_MESSEG}"))
        return
    fleet.settings["max_msgs"] = v
    fleet.save()
    await ui.reply(update.message, ui.ok("تم", f"البوت يرسل {v} رسالة في /msg"))


@admin._admin_only
async def cooldown_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await ui.reply(update.message, ui.card("⏳", "التبريد", f"الحالي: {fleet.settings['cooldown']} ثانية", (), "/cooldown ‹ثواني›"))
        return
    try:
        v = max(0.0, min(60.0, float(context.args[0])))
    except ValueError:
        await ui.reply(update.message, ui.usage("/cooldown", "‹ثواني›", "/cooldown 3"))
        return
    fleet.settings["cooldown"] = v
    fleet.save()
    await ui.reply(update.message, ui.ok("تم", f"بين كل أمرين {v:g} ثانية"))


@admin._admin_only
async def alerts_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or context.args[0] not in ("on", "off"):
        await ui.reply(update.message, ui.card("🔔", "التنبيهات", "شغالة" if fleet.settings["alerts"] else "مطفية", (), "/alerts on|off"))
        return
    fleet.settings["alerts"] = context.args[0] == "on"
    fleet.save()
    await ui.reply(update.message, ui.ok("التنبيهات " + ("شغالة" if fleet.settings["alerts"] else "مطفية"), "إشعارات انقطاع البوتات للأدمن"))


@admin._admin_only
async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text, kb = stats_view()
    await update.message.reply_text(text, parse_mode="HTML", reply_markup=kb)


@admin._admin_only
async def co_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await ui.reply(update.message, ui.admin_menu())


# ═══════════════════════════ رسائل اللعبة: /messeg و /change ═══════════════════════════
def _msg_preview(text, n=70):
    one = text.replace("\n", " ⏎ ")
    return one if len(one) <= n else one[:n] + "…"


async def _send_chunks(message, header, lines, limit=3500):
    """يرسل قائمة طويلة على دفعات (حد تيليجرام 4096 حرف)"""
    chunk = header
    for ln in lines:
        if len(chunk) + len(ln) + 1 > limit:
            await ui.reply(message, chunk)
            chunk = ""
        chunk += ("\n" if chunk else "") + ln
    if chunk:
        await ui.reply(message, chunk)


def _msg_detail(num):
    key, label, default, allowed = messages.info(num)
    cur = messages.text(key)
    vars_line = "  ".join("{" + a + "}" for a in allowed) or "ما فيها متغيرات"
    out = (f"╭─ ✏️ <b>رسالة رقم {num}</b>\n"
           f"│ {ui.esc(label)}\n│\n"
           f"│ <b>الحالي:</b>\n<pre>{ui.esc(cur)}</pre>")
    if messages.is_modified(key):
        out += f"\n│ <b>الأصلي:</b>\n<pre>{ui.esc(default)}</pre>"
    out += (f"\n│ 🔣 المتغيرات: <code>{ui.esc(vars_line)}</code>\n"
            f"╰─ <i>/change {num} ‹النص الجديد›  ·  /change {num} reset</i>")
    return out


@admin._admin_only
async def messeg_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/messeg ← كل رسائل اللعبة بأرقامها، و /messeg 5 ← تفاصيل رسالة"""
    if context.args and context.args[0].isdigit():
        num = int(context.args[0])
        if not messages.info(num):
            await ui.reply(update.message, ui.err("رقم غير موجود", f"الأرقام من 1 إلى {messages.count()}"))
            return
        await ui.reply(update.message, _msg_detail(num))
        return
    header = (f"╭─ 💬 <b>رسائل اللعبة</b>  ({messages.count()})\n"
              "│ ✏️ = معدّلة\n"
              "╰─ <i>/change ‹رقم› ‹نص›  ·  /messeg ‹رقم› للتفاصيل</i>\n")
    lines = []
    for i, (key, label, default, allowed) in enumerate(messages.CATALOG, 1):
        mark = "✏️" if messages.is_modified(key) else "▫️"
        lines.append(f"{mark} <b>{i}</b> · {ui.esc(label)}\n      <code>{ui.esc(_msg_preview(messages.text(key)))}</code>")
    await _send_chunks(update.message, header, lines)


@admin._admin_only
async def change_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/change <رقم> <النص الجديد> ← يعدل رسالة داخل اللعبة. /change <رقم> reset ← يرجعها للأصل"""
    parts = (update.message.text or "").split(None, 2)
    usage = ui.usage("/change", "‹رقم› ‹النص الجديد›", "/change 4 [FF0000]ما لقيت الأغنية!")
    if len(parts) < 2 or not parts[1].isdigit():
        await ui.reply(update.message, usage + "\n\n<i>الأرقام والرسائل: /messeg</i>")
        return
    num = int(parts[1])
    if not messages.info(num):
        await ui.reply(update.message, ui.err("رقم غير موجود", f"الأرقام من 1 إلى {messages.count()}"))
        return
    if len(parts) < 3 or not parts[2].strip():
        await ui.reply(update.message, _msg_detail(num))
        return
    new_text = parts[2].strip()
    if new_text.lower() in ("reset", "default", "افتراضي", "الأصل"):
        messages.reset(num)
        await ui.reply(update.message, ui.ok("رجعت الرسالة للأصل", messages.info(num)[1], [("🔢", "الرقم", num)]))
        return
    new_text = new_text.replace("\\n", "\n")                  # \n المكتوبة تصير سطر جديد
    if len(new_text) > 400:
        await ui.reply(update.message, ui.err("الرسالة طويلة", "الحد 400 حرف"))
        return
    problem = messages.validate(num, new_text)
    if problem:
        await ui.reply(update.message, ui.err(problem.split("\n")[0], problem.split("\n", 1)[1] if "\n" in problem else None))
        return
    saved = messages.set_text(num, new_text)
    await ui.reply(update.message, ui.ok("تم تعديل الرسالة", messages.info(num)[1],
                                         [("🔢", "الرقم", num), ("📝", "الجديد", _msg_preview(new_text, 90))],
                                         "تظهر الحين داخل اللعبة" + ("" if saved else "  (تعذر حفظها للملف)")))


# ═══════════════════════════ التشغيل ═══════════════════════════
async def _post_init(application):
    _APP["app"] = application
    fleet.notify = notify_admins
    admin.hooks["close_all"] = fleet.stop_all
    admin.hooks["open_all"] = fleet.start_all
    admin.hooks["active"] = lambda: (fleet.counts()["online"], fleet.counts()["busy"])
    admin.hooks["capacity"] = lambda: max(1, len(fleet.recs))
    await admin.start_web()
    await fleet.start()
    log.info("الأسطول: %d بوت", len(fleet.recs))


async def _post_shutdown(application):
    await fleet.stop()
    await admin.stop_web()


if __name__ == "__main__":
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).post_init(_post_init).post_shutdown(_post_shutdown).build()
    admin.register(app)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("panel", panel_command))
    app.add_handler(CommandHandler("bots", bots_command))
    app.add_handler(CommandHandler("addbot", addbot_command))
    for _name in ("stopbot", "startbot", "restartbot", "delbot"):
        app.add_handler(CommandHandler(_name, _bot_cmd(_name)))
    app.add_handler(CommandHandler("mode", mode_command))
    app.add_handler(CommandHandler("stopall", stopall_command))
    app.add_handler(CommandHandler("startall", startall_command))
    app.add_handler(CommandHandler("log", log_command))
    app.add_handler(CommandHandler("maint", maint_command))
    app.add_handler(CommandHandler("ban", ban_command))
    app.add_handler(CommandHandler("unban", unban_command))
    app.add_handler(CommandHandler("banned", banned_command))
    app.add_handler(CommandHandler("gcmd", gcmd_command))
    app.add_handler(CommandHandler("gadmin", gadmin_command))
    app.add_handler(CommandHandler("cooldown", cooldown_command))
    app.add_handler(CommandHandler("edmsg", edmsg_command))
    app.add_handler(CommandHandler("time", time_command))
    app.add_handler(CommandHandler("alerts", alerts_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("co", co_command))
    app.add_handler(CommandHandler("messeg", messeg_command))
    app.add_handler(CommandHandler("change", change_command))
    app.add_handler(CallbackQueryHandler(panel_callback, pattern=r"^(p|b|bt|br|bm|bl|bd|bdc):"))
    print("🚀 البوت يعمل الآن...")
    app.run_polling()
