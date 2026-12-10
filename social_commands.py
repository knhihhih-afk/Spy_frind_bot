# -*- coding: utf-8 -*-
"""
أوامر اجتماعية/ترفيهية لبوت الصديق — منقولة من شخصية بوت OB551.

ما انضاف من OB551 عمداً:
  - /spm /stp /ban /reject وكل دوال السبام (fast_emote_spam, Room_Spam,
    freeze_emote_spam, banecipher, GhostPakcet, msg_spam_loop ...).
  - /gali (شتائم جنسية مباشرة بلاسم لاعب).
  - /title /animation /b (تحتاج حزم بروتوكول OB551 الخام، غير مرتبطة بـ V5).

هذا الملف نصوص فقط (sync) + استدعاءين شبكة اختياريين (info/check) مطابقين
لنفس الـ endpoints العامة اللي يستخدمها OB551.

الواجهة:
    reply_sync(cmd, args) -> str | None        # رد فوري بدون شبكة
    async def reply_async(cmd, args) -> str | None   # /info و /check فقط
    ONE_NAME, TWO_NAME, NO_ARG, ASYNC_CMDS, ALL_CMDS  # أسماء الأوامر
"""
import random

try:
    import aiohttp
except ImportError:  # السيرفر ما يحتاجه إلا لو استخدمت /info أو /check فعلياً
    aiohttp = None


# ───────────────────── أوامر باسم واحد ─────────────────────

def _love(name):
    return random.choice([
        f"[B][C][FF1493]❤️ {name} أنت روحي! ❤️",
        f"[B][C][FF66CC]💕 {name} لا شيء من دونك! 💕",
        f"[B][C][FF00FF]💖 {name} أنت كل شيء بالنسبة لي! 💖",
        f"[B][C][FF69B4]💗 {name} أنت عالمي! 💗",
        f"[B][C][FF1493]💘 {name} أحبك كثيرًا! 💘",
        f"[B][C][FF66CC]💝 {name} أنت حياتي! 💝",
        f"[B][C][FF00FF]❤️‍🔥 {name} أنت نبض قلبي! ❤️‍🔥",
        f"[B][C][FF69B4]💞 {name} سأبقى لك دائمًا! 💞",
    ])


def _propose(name):
    return (f"[B][C][FF1493]💍 {name} 💍\n\nأنت حياتي، وأنت كل شيء بالنسبة لي.\n"
            f"هل تقبل أن تكون لي؟ 💕\n\n[FF69B4]❤️ طلب ارتباط ❤️")


def _flirt(name):
    return random.choice([
        f"[B][C][FF69B4]{name} غرقت في عينيك! 😍",
        f"[B][C][FF1493]{name} هل أتيت من القمر؟ 🌙",
        f"[B][C][FF66CC]{name} ابتسامتك تزيد نبضات قلبي! 💓",
        f"[B][C][FF00FF]{name} أنت أميرة أحلامي! 👑",
    ])


def _kiss(name):
    return f"[B][C][FF1493]💋 {name} قبّلتُك! 😘\n[FF69B4]❤️❤️❤️"


def _hug(name):
    return f"[B][C][FF69B4]🤗 {name} عانقتك! 💕"


def _marry(name):
    return f"[B][C][FF1493]💍 {name} هل تقبل أن تكون لي؟ 💍\n[FF69B4]❤️ سأتزوجك ❤️"


def _bf(name):
    return f"[B][C][FF69B4]💕 {name} أنت حبيبي! 💕"


def _gf(name):
    return f"[B][C][FF69B4]💕 {name} أنت حبيبتي! 💕"


def _crush(name):
    pct = random.randint(50, 100)
    return f"[B][C][FF69B4]💗 {name} أنا معجب بك بنسبة {pct}% 💗"


def _breakup(name):
    return f"[B][C][FF0000]💔 {name} انتهت علاقتنا! 😭"


def _later(name):
    return (f"[B][C][FF1493]💌 عزيزي/عزيزتي {name} 💌\n\nتمضي أيامي وأنا أتذكرك،\n"
            f"ويحزن قلبي من دونك،\nفي هذا العالم من دونك،\nلا يبدو أي شيء جميلًا.\n\n💕 لك دائمًا 💕")


def _sadlater(name):
    return (f"[B][C][808080]💔 {name} 💔\n\nاسمع حكاية القلب المكسور،\nأتذكرك كل ليلة،\n"
            f"رغم أنك بعيد،\nذكراك تجعلني أحزن في كل لحظة.\n\n💔 وحيد 💔")


def _slap(name):
    return f"[B][C][FF0000]👋 {name} صفعتُه! 💥"


def _punch(name):
    return f"[B][C][FF0000]👊 {name} لكمتُه! 💥"


def _kick(name):
    return f"[B][C][FF0000]🦵 {name} ركلته! 💥"


def _bite(name):
    return f"[B][C][FF0000]🦷 {name} عضضته! 😬"


def _lick(name):
    return f"[B][C][FF69B4]👅 {name} لعقتُه! 😋"


def _roast(name):
    return random.choice([
        f"[B][C][FF0000]{name} أنت مجرد بوت وروبوت! 🤖",
        f"[B][C][FF0000]{name} أنت دمية في ساحة التدريب! 🗿",
        f"[B][C][FF0000]{name} معدل إصاباتك بالرأس بالسالب! 📉",
        f"[B][C][FF0000]{name} تهرب كلما رأيت عدوًا! 🏃",
        f"[B][C][FF0000]{name} حتى البوتات تضحك على لعبك! 😂",
        f"[B][C][FF0000]{name} نسبة القتل/الموت لديك صفر! 0️⃣",
    ])


ONE_NAME = {
    "love": _love, "propose": _propose, "flirt": _flirt, "kiss": _kiss, "hug": _hug,
    "marry": _marry, "bf": _bf, "gf": _gf, "crush": _crush, "breakup": _breakup,
    "later": _later, "sadlater": _sadlater, "slap": _slap, "punch": _punch,
    "kick": _kick, "bite": _bite, "lick": _lick, "rt": _roast,
}

_ONE_NAME_USAGE = {
    k: f"[B][C][FFFF00]الاستخدام: /{k} الاسم" for k in ONE_NAME
}


# ───────────────────── أمر باسمين ─────────────────────

def _ship(a, b):
    pct = random.randint(1, 100)
    return f"[B][C][FF1493]💘 {a} + {b} = {pct}% 💘"


TWO_NAME = {"ship": _ship}


# ───────────────────── أوامر بدون معطيات ─────────────────────

_JOKES = [
    "المعلم: هل أنجزت الواجب؟\nالطالب: أستاذ، كان هناك انقطاع للكهرباء.\nالمعلم: لماذا لم تفعله نهارًا؟\nالطالب: أشعر بالنعاس نهارًا!\n😂😂",
    "الزوجة: حبيبي، من الأجمل أنا أم أمك؟\nالزوج: كلتاكما جميلتان.\nالزوجة: قل الحقيقة!\nالزوج: الحقيقة دائمًا مُرّة!\n🤣",
]

_MEMES = [
    "[B][C][FFFF00]😂 ميم: عندما أنجح في الامتحان، يتفاجأ الجميع! 🤯",
    "[B][C][FF69B4]😆 ميم: أذهب للنوم وأفتح عيني صباحًا! 🌅",
    "[B][C][FF0000]🤣 ميم: أفوز في فري فاير ضد أربعة لاعبين! 🏆",
    "[B][C][00FFFF]😹 ميم: حالتي عندما أرى الطعام — 🐷",
]

_QUIZ = [
    ("ما عاصمة بنغلادش؟", "دكا"), ("ما أكبر محيط في العالم؟", "المحيط الهادئ"),
    ("ما الطائر الوطني لبنغلادش؟", "طائر الدويل"), ("كم مترًا في كيلومتر واحد؟", "١٠٠٠"),
    ("من أي جهة تشرق الشمس؟", "الشرق"), ("ما الصيغة الكيميائية للماء؟", "H2O"),
    ("ما الفاكهة الوطنية لبنغلادش؟", "الجاك فروت"), ("كم عظمة في جسم الإنسان؟", "٢٠٦"),
    ("كم لاعبًا في فري فاير؟", "٥٠"), ("ما أكبر كوكب؟", "المشتري"),
]

_TRUTH = [
    "من تحب أكثر من أي شخص؟", "ما أكبر سر لديك؟", "متى بكيت آخر مرة؟",
    "من الشخص الذي يعجبك؟", "متى كذبت آخر مرة؟", "ما أكبر مخاوفك؟",
    "ما أكثر موقف محرج مررت به؟", "هل سبق أن سرقت؟", "هل لديك تطبيق مخفي في هاتفك؟",
    "من أكثر شخص تكرهه؟",
]

_DARE = [
    "🔥 أغمض عينيك لمدة 5 دقائق!", "😂 استمر في الضحك خلال الدقائق العشر القادمة!",
    "🐔 قلّد صوت الدجاجة!", "🎤 غنِّ أغنية!", "💃 ارقص لمدة 30 ثانية!",
    "🤪 قلّد صوت القرد!", "😜 أرسل رسالة للشخص الذي يعجبك!",
    "🤡 كن مهرجًا لمدة 5 دقائق!", "📱 أرِ آخر محادثة في هاتفك!", "🍋 كُل ليمونة نيئة!",
]

_WYR = [
    ("القدرة على الاختفاء", "القدرة على الطيران"), ("أكل البيتزا دائمًا", "أكل البرياني دائمًا"),
    ("العودة إلى الماضي", "الذهاب إلى المستقبل"), ("أن تصبح سوبرمان", "أن تصبح باتمان"),
    ("العيش دون إنترنت", "العيش دون هاتف"), ("100 قطة", "100 كلب"),
    ("البقاء طفلًا إلى الأبد", "البقاء مسنًا إلى الأبد"), ("معرفة كل اللغات", "تشغيل كل الآلات"),
    ("غني لكن وحيد", "فقير لكن مع الأصدقاء"), ("منزل على القمر", "منزل تحت البحر"),
]

NO_ARG = {
    "joke": lambda: f"[B][C][FFFF00]😂 JOKE 😂\n\n{random.choice(_JOKES)}",
    "meme": lambda: random.choice(_MEMES),
    "dance2": lambda: "[B][C][FF00FF]💃 أنا أرقص! 🕺🎶",   # دمج بالخطأ مع /dance الحقيقي، شوف ملاحظة أسفل
    "sing": lambda: "[B][C][00FFFF]🎤 لا لا لا... 🎶🎵",
    "cry": lambda: "[B][C][808080]😭 أنا أبكي... 😢",
    "laugh": lambda: "[B][C][FFFF00]😂 ها ها ها! 🤣",
    "scream": lambda: "[B][C][FF0000]😱 آآآآه!!! 🤯",
    "pray": lambda: "[B][C][00FF00]🤲 أدعو... 🙏",
    "shower": lambda: "[B][C][00FFFF]🚿 أستحم... 💦",
    "toilet": lambda: "[B][C][808080]🚽 ذهبت إلى الحمام... 💩",
    "quiz": lambda: (lambda q, a: f"[B][C][FF4500]🧠 QUIZ 🧠\n\n[00FFFF]❓ {q}\n\n[FF4500]────────\n[00FF00]✅ الإجابة: {a}")(*random.choice(_QUIZ)),
    "truth": lambda: f"[B][C][00FFFF]🤔 TRUTH 🤔\n\n{random.choice(_TRUTH)}",
    "dare": lambda: f"[B][C][FF4500]🎲 DARE 🎲\n\n{random.choice(_DARE)}",
    "wyr": lambda: (lambda a, b: f"[B][C][DC143C]🤔 WOULD YOU RATHER?\n\n[00FF7F]A) {a}\n\n[DC143C]───── أو ─────\n\n[00FFFF]B) {b}\n\n[FF69B4]إجابتك: A أم B؟")(*random.choice(_WYR)),
}
# ملاحظة: V5 عنده أمر /dance حقيقي (رقصة فعلية داخل اللعبة)، فما ضفناه هنا بهالاسم
# عشان ما نسوي تعارض. "dance2" موجود بس للمرجع ومو متوصل بأي أمر فعلي.
del NO_ARG["dance2"]


# ───────────────────── الآلة الحاسبة /mth ─────────────────────

def _calc(expr):
    import re
    expr = expr.strip().replace("×", "*").replace("÷", "/").replace("x", "*")
    if not re.match(r'^[\d\s\+\-\*\/\.\(\)\%]+$', expr):
        return "[B][C][FF0000]❌ تعبير غير صالح"
    try:
        return f"[B][C][00FF00]🧮 {expr} = {eval(expr, {'__builtins__': {}}, {})}"
    except Exception:
        return "[B][C][FF0000]❌ تعبير غير صالح"


# ───────────────────── /info و /check (شبكة) ─────────────────────

async def _check_banned(uid):
    url = f"https://ff.garena.com/api/antihack/check_banned?lang=en&uid={uid}"
    headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 10)", "Accept": "application/json",
               "referer": "https://ff.garena.com/en/support/"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, ssl=False, timeout=aiohttp.ClientTimeout(total=10)) as r:
                if r.status != 200:
                    return f"[B][C][FF0000]❌ فشل الطلب: {r.status}"
                data = await r.json()
    except Exception as e:
        return f"[B][C][FF0000]❌ خطأ: {e}"
    return (f"[B][C][00FFFF]🔍 التحقق من الحظر\n[FFFFFF]النوع: {data.get('ban_type', 'Unknown')}\n"
            f"[FFFFFF]المدة: {data.get('ban_duration', 'Unknown')}")


async def _player_info(uid):
    url = f"https://smt-info-api.vercel.app/info?uid={uid}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, ssl=False, timeout=aiohttp.ClientTimeout(total=10)) as r:
                if r.status != 200:
                    return f"[B][C][FF0000]❌ HTTP {r.status}"
                data = await r.json()
    except Exception as e:
        return f"[B][C][FF0000]❌ خطأ: {e}"
    if data.get("status") != "success":
        return f"[B][C][FF0000]❌ API خطأ: {data.get('message', 'Unknown')}"
    b = data.get("BasicInformation", {})
    a = data.get("ActivityInformation", {})
    g = data.get("GuildInformation", {})
    return (f"[B][C][00FFFF] ═══ معلومات اللاعب ═══\n"
            f"[FFFFFF]👤 الاسم: [00FF00]{b.get('Name', 'N/A')}\n"
            f"[FFFFFF]🆔 UID: [FFFF00]{b.get('UID', 'N/A')}\n"
            f"[FFFFFF]🌍 المنطقة: [FF69B4]{b.get('Region', 'N/A')}\n"
            f"[FFFFFF]📊 المستوى: [FFA500]{b.get('Level', 'N/A')}\n"
            f"[FFFFFF]⚔️ رتبة باتل رويال: [00FFFF]{a.get('BRRank', 'N/A')} ({a.get('BRPoints', 0)} pts)\n"
            f"[FFFFFF]🏰 Guild: [00FF7F]{g.get('GuildName', 'No Guild')}")


ASYNC_CMDS = {"info", "check", "ai"}


async def _ai_reply(text):
    try:
        import ai_reply
    except Exception:
        return "[B][C][FF0000]❌ ميزة الذكاء الاصطناعي غير مفعّلة على السيرفر"
    out = await ai_reply.reply(text)
    if not out:
        return "[B][C][FF0000]❌ الذكاء الاصطناعي ما رد الحين، جرب بعد شوي"
    return "[B][C][00FFFF]🤖 " + out


async def reply_async(cmd, args):
    if cmd == "ai":
        if not args:
            return "[B][C][FFFF00]الاستخدام: /ai كلامك"
        return await _ai_reply(" ".join(args))
    if cmd == "check":
        if not args or not args[0].isdigit():
            return "[B][C][FFFF00]الاستخدام: /check UID"
        if aiohttp is None:
            return "[B][C][FF0000]❌ aiohttp غير مثبت على السيرفر"
        return await _check_banned(args[0])
    if cmd == "info":
        if not args or not args[0].isdigit():
            return "[B][C][FFFF00]الاستخدام: /info UID"
        if aiohttp is None:
            return "[B][C][FF0000]❌ aiohttp غير مثبت على السيرفر"
        return await _player_info(args[0])
    return None


# ───────────────────── الواجهة المتزامنة (sync) ─────────────────────

ALL_CMDS = set(ONE_NAME) | set(TWO_NAME) | set(NO_ARG) | {"mth"} | ASYNC_CMDS


def reply_sync(cmd, args):
    """يرجع نص الرد، أو None لو الأمر مو اجتماعي (خليه يكمل لباقي أوامر V5)."""
    if cmd in ONE_NAME:
        name = " ".join(args).strip()
        if not name:
            return _ONE_NAME_USAGE[cmd]
        return ONE_NAME[cmd](name)
    if cmd in TWO_NAME:
        if len(args) < 2:
            return "[B][C][FFFF00]الاستخدام: /ship الاسم1 الاسم2"
        return TWO_NAME[cmd](args[0], args[1])
    if cmd in NO_ARG:
        return NO_ARG[cmd]()
    if cmd == "mth":
        if not args:
            return "[B][C][FFFF00]الاستخدام: /mth 2+2"
        return _calc(" ".join(args))
    return None
