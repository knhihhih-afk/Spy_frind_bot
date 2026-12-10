# -*- coding: utf-8 -*-
"""شكل رسائل تيليجرام: بطاقات هادية بخطوط وأيقونات (HTML)"""
import html
import logging
import os
import re

BOT_NAME = os.environ.get("BOT_NAME", "Friend Bot")
BOT_EMOJI = os.environ.get("BOT_EMOJI", "🤖").strip() or "🤖"      # إيموجي البوت المميز، يظهر في كل رسالة
log = logging.getLogger("ui")


def esc(x):
    return html.escape(str(x), quote=False)


_LEAD = re.compile(r"^[^\w\u0600-\u06FF/]+")


def clean(text):
    """يشيل الإيموجي والرموز من أول نص الخطأ"""
    return _LEAD.sub("", str(text)).strip()


def card(icon, title, line=None, rows=(), note=None):
    """line: HTML جاهز (استخدم esc لأي نص من المستخدم)، rows: [(إيموجي, عنوان, قيمة)]"""
    out = [f"╭─ {icon} <b>{esc(title)}</b>  {BOT_EMOJI}"]
    if line:
        for ln in str(line).split("\n"):
            out.append(f"│ {ln}")
    if rows:
        out.append("│")
        for emo, label, val in rows:
            out.append(f"│ {emo} {esc(label)} ‹<code>{esc(val)}</code>›")
    out.append(f"╰─ <i>{esc(note)}</i>" if note else "╰─")
    return "\n".join(out)


def working(what, detail=None):
    rows = [("🎯", "الهدف", detail)] if detail else ()
    return card("⏳", "لحظة", esc(what) + " ...", rows)


def ok(title, line, rows=(), note=None):
    return card("✅", title, esc(line), rows, note)


def err(line, hint=None):
    return card("⚠️", "تنبيه", "🔸 " + esc(line), (), hint)


def usage(cmd, args, example):
    return card("📖", "طريقة الاستخدام", f"<code>{esc(cmd)} {esc(args)}</code>", [("💡", "مثال", example)])


def stopped(line):
    return card("⏹", "تم الإيقاف", esc(line))


def menu():
    return (
        f"╭─ {BOT_EMOJI} <b>{esc(BOT_NAME)}</b>\n"
        "│ موسيقى ورقص وفرق لفري فاير\n"
        "│\n"
        "├ 🎶 <b>الموسيقى</b>\n"
        "│   /music ‹كود_الفريق› [أغنية]\n"
        "│   /online  ·  /play  ·  /resume  ·  /stop\n"
        "│   /msgmusic ‹كود› ‹أغنية› | ‹رسالة›\n"
        "│   داخل اللعبة: /msg ‹كود› ‹نص›  ·  /time ← الوقت المتبقي\n"
        "│\n"
        "├ 💃 <b>الرقص</b>\n"
        "│   /em ‹كود_الفريق›\n"
        "│   /dance ‹كود› ‹uid…› ‹رقم›\n"
        "│   /evo ‹كود› ‹uid…› ‹رقم›\n"
        "│\n"
        "├ 🛠 <b>الفرق</b>\n"
        "│   /team3  ·  /team5  ·  /team6  ‹uid›\n"
        "╰─ <i>داخل اللعبة اكتب !help في شات الفريق</i>"
    )


def admin_menu():
    return (
        "╭─ 👑 <b>لوحة الأدمن</b>\n"
        "│\n"
        "├ 🎛 <b>التحكم بالبوتات</b>\n"
        "│   /panel  ·  /bots  ·  /log ‹رقم›\n"
        "│   /addbot uid:pass [friend|group]\n"
        "│   /stopbot  ·  /startbot  ·  /restartbot  ·  /delbot ‹رقم›\n"
        "│   /mode ‹رقم› friend|group\n"
        "│   /stopall  ·  /startall\n"
        "│\n"
        "├ 🎮 <b>اللاعبين والأوامر</b>\n"
        "│   /ban  ·  /unban  ·  /banned\n"
        "│   /gcmd on|off ‹أمر›  ·  /gadmin add|del ‹uid›\n"
        "│   /maint on|off [رسالة]  ·  /cooldown ‹ثواني›\n"
        "│   /edmsg ‹عدد› ← عدد رسائل /msg في الفريق\n"
        "│   /time ‹مدة› ← مدة بقاء بوت المجموعة (مثال /time 2m)\n"
        "│\n"
        "├ 📊 <b>المتابعة</b>\n"
        "│   /stats  ·  /status  ·  /alerts on|off\n"
        "│\n"
        "├ 💬 <b>رسائل اللعبة</b>\n"
        "│   /messeg  ·  /change ‹رقم› ‹نص›\n"
        "│\n"
        "├ 📢 <b>الاشتراك الإجباري</b>\n"
        "│   /addchannel  ·  /delchannel  ·  /channels\n"
        "│\n"
        "├ 🛡 <b>الأدمنية</b>\n"
        "│   /admins  ·  /addadmin  ·  /deladmin  ·  /on  ·  /off\n"
        "╰─ <i>/panel لوحة بأزرار</i>"
    )


async def reply(message, text):
    return await message.reply_text(text, parse_mode="HTML", disable_web_page_preview=True)


async def edit(msg, text):
    try:
        return await msg.edit_text(text, parse_mode="HTML", disable_web_page_preview=True)
    except Exception as e:                       # مثل: الرسالة ما تغيرت
        log.debug("edit skipped: %s", e)
        return None
