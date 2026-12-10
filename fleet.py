# -*- coding: utf-8 -*-
"""
أسطول البوتات: سجل البوتات (صديق / مجموعة)، تشغيل كل بوت بحلقة لا تنتهي،
أوامر اللعبة (/help /5 /3 /6 /em /evo /music /evos /stop /admin)، الحظر والصيانة
والتبريد، الإحصائيات، والتنبيهات.
"""
import asyncio
import collections
import json
import logging
import os
import re
import random
import time
import uuid
from datetime import date

import login_engine
import messages
import social_commands
from squad_bot import SquadBot

log = logging.getLogger("fleet")

BASE = os.path.dirname(os.path.abspath(__file__))
_cfg_path = os.environ.get("CONFIG_PATH", os.path.join(BASE, "bot_config.json"))
FLEET_PATH = os.environ.get("FLEET_PATH") or os.path.join(os.path.dirname(_cfg_path), "fleet.json")
SEED_FILE = os.environ.get("ACCOUNTS_FILE", os.path.join(BASE, "accounts.txt"))


def _f(name, default):
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return float(default)


LOGIN_GAP = _f("LOGIN_GAP_SECONDS", 3)
RESTART_MIN_H = _f("RESTART_MIN_HOURS", 5)
RESTART_MAX_H = max(RESTART_MIN_H, _f("RESTART_MAX_HOURS", 7))
RESTART_WAIT_BUSY = 30 * 60
EMOTE_DELAY = _f("EMOTE_DELAY", 4.0)
MAX_MESSEG = max(1, int(_f("MAX_MESSEG", 12)))         # الحد الأقصى لعدد رسائل /msg (وأعلى قيمة يقبلها /edmsg)
DEFAULT_MSGS = min(10, MAX_MESSEG)
MSG_DELAY = _f("MSG_DELAY_SECONDS", 1.0)               # فاصل بين الرسائل
SESSION_MINUTES = _f("SESSION_MINUTES", 3)             # مدة جلسة /music لبوت المجموعة الافتراضية (0 = بدون حد)
SESSION_MIN_SECONDS, SESSION_MAX_SECONDS = 30, 60 * 60  # حدود /time من تيليجرام


def parse_duration(text):
    """'2m' '90s' '1h' '2' (دقايق) ← ثواني، أو 0 لـ off، أو None لو الصيغة غلط"""
    t = (text or "").strip().lower()
    if t in ("off", "0", "no"):
        return 0
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([smh]?)", t)
    if not m:
        return None
    n = float(m.group(1)) * {"s": 1, "": 60, "m": 60, "h": 3600}[m.group(2)]
    return int(n)


def fmt_duration(secs):
    secs = int(secs)
    if secs < 60 or secs % 60:
        return f"{secs // 60}:{secs % 60:02d} دقيقة" if secs >= 60 else f"{secs} ثانية"
    m = secs // 60
    return "دقيقة" if m == 1 else "دقيقتين" if m == 2 else f"{m} دقائق" if m <= 10 else f"{m} دقيقة"
DEFAULT_COOLDOWN = _f("CMD_COOLDOWN_SECONDS", 3)
ALERT_AFTER_FAILS = int(_f("ALERT_AFTER_FAILS", 3))
DEFAULT_MODE = os.environ.get("DEFAULT_MODE", "friend")
ENV_GAME_ADMINS = {x.strip() for x in os.environ.get("GAME_ADMINS", "").replace(";", ",").split(",") if x.strip()}

# أوامر اللعبة المدعومة (الاسم الموحد للإيقاف /gcmd)
CMD_GROUP = {"3": "team", "5": "team", "6": "team", "em": "dance", "dance": "dance",
             "evo": "evo", "evos": "evos", "music": "music", "msg": "msg"}
FRIEND_CMDS = {"help", "start", "bot", "h", "3", "5", "6", "em", "dance", "evo", "evos", "music", "msg", "ai", "stop", "admin", "time"}
TOGGLEABLE = ("team", "dance", "evo", "evos", "music", "msg")
MODES = ("friend", "group")


def mask(uid):
    uid = str(uid)
    return uid[:3] + "…" + uid[-3:] if len(uid) > 6 else "…" + uid[-2:]


def _now_hms():
    return time.strftime("%H:%M:%S")


class Rec:
    """بوت واحد في السجل + حالته أثناء التشغيل"""

    def __init__(self, d):
        self.id = int(d["id"])
        self.uid = str(d["uid"])
        self.password = str(d["password"])
        self.region = d.get("region") or "ME"
        self.mode = d.get("mode") if d.get("mode") in MODES else "friend"
        self.enabled = bool(d.get("enabled", True))
        self.note = d.get("note", "")
        # حالة التشغيل
        self.state = "stopped"           # stopped / logging_in / online / error
        self.bot = None
        self.task = None
        self.name = None
        self.online_since = None
        self.logins = 0
        self.errors = 0
        self.commands = 0
        self.last_error = None
        self.last_cmd_at = None
        self.fails = 0
        self.lock = asyncio.Lock()
        self.session = None              # {"kind","owner","since","task"} جلسة طويلة (موسيقى / evos)
        self.log = collections.deque(maxlen=40)

    def to_dict(self):
        return {"id": self.id, "uid": self.uid, "password": self.password, "region": self.region,
                "mode": self.mode, "enabled": self.enabled, "note": self.note}

    def note_log(self, text):
        self.log.append(f"{_now_hms()} {text}")


class Fleet:
    def __init__(self):
        self.recs = {}
        self.next_id = 1
        self.settings = {"maintenance": False, "maint_msg": "", "banned": [], "disabled_cmds": [],
                         "cooldown": DEFAULT_COOLDOWN, "game_admins": [], "alerts": True, "max_msgs": DEFAULT_MSGS,
                         "session_seconds": int(SESSION_MINUTES * 60)}
        self.stats = {"commands": {}, "users": {}, "daily": {}}
        self.notify = None               # async fn(text) يضبطها main.py
        self._login_gate = None
        self._last_login = 0.0
        self._cool = {}                  # sender -> آخر أمر
        self._cool_warn = {}
        self._ban_warn = {}
        self._alerted = {}               # rec.id -> وقت آخر تنبيه
        self._save_lock = None
        self.start_time = time.time()

    # ───────────── التخزين ─────────────
    def load(self):
        try:
            with open(FLEET_PATH, "r", encoding="utf-8") as f:
                d = json.load(f)
        except FileNotFoundError:
            d = {}
        except Exception as e:
            log.warning("fleet load failed: %s", e)
            d = {}
        self.next_id = int(d.get("next_id", 1))
        for b in d.get("bots", []):
            try:
                r = Rec(b)
                self.recs[r.id] = r
                self.next_id = max(self.next_id, r.id + 1)
            except Exception:
                continue
        self.settings.update({k: v for k, v in d.get("settings", {}).items() if k in self.settings})
        self.stats.update(d.get("stats", {}))
        self._seed()

    def _seed(self):
        """يضيف حسابات من ACCOUNTS / accounts.txt (uid:pass[:region[:mode]]) إذا ما هي موجودة"""
        lines = []
        try:
            with open(SEED_FILE, "r", encoding="utf-8") as f:
                lines += f.read().splitlines()
        except FileNotFoundError:
            pass
        lines += os.environ.get("ACCOUNTS", "").replace(",", "\n").replace(";", "\n").splitlines()
        have = {r.uid for r in self.recs.values()}
        added = 0
        for line in lines:
            line = line.strip().lstrip("\ufeff")
            if not line or line.startswith("#") or ":" not in line:
                continue
            parts = [p.strip() for p in line.split(":")]
            uid, pw = parts[0], parts[1] if len(parts) > 1 else ""
            region = parts[2] if len(parts) > 2 and parts[2] else os.environ.get("FF_REGION", "ME")
            mode = parts[3] if len(parts) > 3 and parts[3] in MODES else DEFAULT_MODE
            if uid.isdigit() and pw and uid not in have and not uid.startswith("PUT_"):
                self.add_bot(uid, pw, region, mode, save=False)
                have.add(uid)
                added += 1
        if added:
            log.info("seeded %d bots from env/file", added)
            self.save()

    def save(self):
        d = {"next_id": self.next_id, "bots": [r.to_dict() for r in self.recs.values()],
             "settings": self.settings, "stats": self.stats}
        try:
            os.makedirs(os.path.dirname(FLEET_PATH) or ".", exist_ok=True)
            tmp = FLEET_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
            os.replace(tmp, FLEET_PATH)
        except Exception as e:
            log.warning("fleet save failed: %s", e)

    # ───────────── التشغيل ─────────────
    async def start(self):
        self.load()
        for r in self.recs.values():
            if r.enabled:
                self._launch(r)
        self._bg = [asyncio.create_task(self._watchdog())]

    async def stop(self):
        for t in getattr(self, "_bg", []):
            t.cancel()
        await self.stop_all(persist=False)

    def _launch(self, r):
        if r.task and not r.task.done():
            return
        r.enabled = True
        r.task = asyncio.create_task(self._run(r))

    @staticmethod
    def _cancel_session(r):
        s = r.session
        if s:
            for k in ("task", "timer"):
                t = s.get(k)
                if t and not t.done():
                    t.cancel()
        r.session = None

    async def _halt(self, r):
        self._cancel_session(r)
        t = r.task
        if t and not t.done():
            t.cancel()
            try:
                await t
            except BaseException:
                pass
        b = r.bot
        r.bot = None
        if b and not b.closed:
            try:
                await b.close()
            except Exception:
                pass
        r.state = "stopped" if not r.enabled else "offline"
        r.online_since = None

    async def _paced_login(self, r):
        if self._login_gate is None:
            self._login_gate = asyncio.Lock()
        async with self._login_gate:
            wait = LOGIN_GAP - (time.time() - self._last_login)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_login = time.time()
        return await login_engine.do_login(r.uid, r.password, r.region)

    async def _alert(self, r, text, key):
        if not self.settings.get("alerts") or not self.notify:
            return
        now = time.time()
        if now - self._alerted.get((r.id, key), 0) < 1800:       # تنبيه كل نص ساعة كحد أقصى لنفس النوع
            return
        self._alerted[(r.id, key)] = now
        try:
            await self.notify(text)
        except Exception as e:
            log.warning("alert failed: %s", e)

    async def _run(self, r):
        """حلقة البوت: تسجيل دخول ← اتصال ← انتظار ← إعادة. ما تنتهي إلا بالإيقاف"""
        try:
            while r.enabled:
                r.state = "logging_in"
                login = None
                try:
                    login = await self._paced_login(r)
                except asyncio.CancelledError:
                    raise
                except Exception as ex:
                    log.warning("[#%s] login exception: %s", r.id, ex)
                if not login:
                    r.fails += 1
                    r.errors += 1
                    r.state = "error"
                    r.last_error = login_engine.LAST_ERROR.get(r.uid, "تعذر تسجيل الدخول")
                    r.note_log(f"فشل الدخول ({r.fails}): {r.last_error}")
                    if r.fails == ALERT_AFTER_FAILS:
                        await self._alert(r, f"⚠️ البوت #{r.id} ({mask(r.uid)}) فشل الدخول {r.fails} مرات.\nالسبب: {r.last_error}", "login")
                    await asyncio.sleep(min(15 * r.fails, 180))
                    continue
                closed = asyncio.Event()
                bot = SquadBot(login, on_close=lambda b: closed.set())
                bot.command_hook = lambda b, cmd, args, sender, private, chat_id=None, _r=r: self._hook(_r, b, cmd, args, sender, private, chat_id)
                bot.persistent = True                      # leave() يطلع من الفريق بدون ما يقفل البوت
                bot.accept_invites = (r.mode == "group")
                bot.quiet = False
                try:
                    await bot.connect()
                except asyncio.CancelledError:
                    await bot.close()
                    raise
                except Exception as ex:
                    r.fails += 1
                    r.errors += 1
                    r.state = "error"
                    r.last_error = f"اتصال: {type(ex).__name__}"
                    r.note_log(f"فشل الاتصال: {ex}")
                    await bot.close()
                    await asyncio.sleep(min(15 * r.fails, 180))
                    continue
                r.bot, r.name = bot, bot.name
                r.state, r.online_since, r.last_error = "online", time.time(), None
                r.logins += 1
                r.note_log(f"أونلاين: {bot.name}")
                log.info("[#%s] online: %s (%s)", r.id, bot.name, mask(bot.uid))
                if r.fails >= ALERT_AFTER_FAILS:
                    await self._alert(r, f"🟢 البوت #{r.id} رجع أونلاين ({bot.name})", "recover")
                r.fails = 0
                restart_after = random.uniform(RESTART_MIN_H, RESTART_MAX_H) * 3600
                dropped = False
                try:
                    await asyncio.wait_for(closed.wait(), timeout=restart_after)
                    dropped = True
                except asyncio.TimeoutError:
                    waited = 0
                    while waited < RESTART_WAIT_BUSY and self._busy(r):     # ننتظر لو فيه مهمة شغالة
                        await asyncio.sleep(30)
                        waited += 30
                    r.note_log("رستارت دوري")
                finally:
                    r.bot, r.state, r.online_since = None, "offline", None
                    r.session = None
                    try:
                        await bot.close()
                    except Exception:
                        pass
                if dropped:
                    r.errors += 1
                    r.note_log("انقطع الاتصال")
                    await self._alert(r, f"🔴 البوت #{r.id} ({r.name or mask(r.uid)}) انقطع، جاري إعادة الاتصال", "drop")
                await asyncio.sleep(5)
        except asyncio.CancelledError:
            pass
        finally:
            if r.state != "stopped":
                r.state = "stopped" if not r.enabled else "offline"

    async def _watchdog(self):
        """تقرير يومي للمالك (اختياري): DAILY_REPORT_HOUR بالساعة 0-23"""
        hour = os.environ.get("DAILY_REPORT_HOUR", "")
        sent = None
        while True:
            try:
                await asyncio.sleep(300)
                if hour.isdigit() and self.notify and time.localtime().tm_hour == int(hour) and sent != date.today():
                    sent = date.today()
                    await self.notify(self.report_text())
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("watchdog: %s", e)

    # ───────────── إدارة السجل ─────────────
    def add_bot(self, uid, pw, region="ME", mode="friend", save=True):
        uid = str(uid)
        for r in self.recs.values():
            if r.uid == uid:
                return None
        r = Rec({"id": self.next_id, "uid": uid, "password": pw, "region": region, "mode": mode, "enabled": True})
        self.next_id += 1
        self.recs[r.id] = r
        if save:
            self.save()
        return r

    def get(self, ident):
        """يقبل رقم البوت (#1 أو 1) أو ايدي الحساب"""
        s = str(ident).lstrip("#")
        if s.isdigit() and int(s) in self.recs:
            return self.recs[int(s)]
        for r in self.recs.values():
            if r.uid == s:
                return r
        return None

    async def start_bot(self, r):
        r.enabled = True
        r.fails = 0
        self.save()
        self._launch(r)

    async def stop_bot(self, r):
        r.enabled = False
        self.save()
        await self._halt(r)

    async def restart_bot(self, r):
        was = r.enabled
        r.enabled = False
        await self._halt(r)
        r.enabled = True
        r.fails = 0
        self.save()
        if was or True:
            self._launch(r)

    async def delete_bot(self, r):
        r.enabled = False
        await self._halt(r)
        self.recs.pop(r.id, None)
        self.save()

    def set_mode(self, r, mode):
        r.mode = mode
        if r.bot and not r.bot.closed:
            r.bot.accept_invites = (mode == "group")
        self.save()

    async def stop_all(self, persist=True):
        for r in list(self.recs.values()):
            r.enabled = False
            await self._halt(r)
        if persist:
            self.save()

    async def start_all(self):
        for r in self.recs.values():
            r.enabled = True
            r.fails = 0
            self._launch(r)
        self.save()

    # ───────────── العرض ─────────────
    def _busy(self, r):
        if r.lock.locked():
            return True
        s = r.session
        if s and r.bot and not r.bot.closed and r.bot.in_team:
            return True
        if s and not (r.bot and r.bot.in_team):
            self._cancel_session(r)
        return False

    @staticmethod
    def _fmt_left(seconds):
        seconds = max(0, int(seconds))
        return f"{seconds // 60}:{seconds % 60:02d}"

    async def _session_timer(self, r, bot, sess, seconds, owner):
        """ينهي جلسة الموسيقى بعد الوقت المحدد ويطلع من الفريق"""
        try:
            await asyncio.sleep(seconds)
            if r.session is not sess:
                return
            r.session = None
            if not bot.closed and bot.in_team:
                await bot.leave()
            try:
                await bot._private_reply(owner, "[B][C]" + messages.t("session_expired"))
            except Exception:
                pass
        except asyncio.CancelledError:
            pass

    def emoji(self, r):
        if r.state == "online":
            return "🟠" if self._busy(r) else "🟢"
        return {"logging_in": "🟡", "error": "🔴", "stopped": "⚫"}.get(r.state, "⚪")

    def info(self, r):
        up = int(time.time() - r.online_since) if r.online_since else 0
        return {"id": r.id, "uid": mask(r.uid), "mode": r.mode, "state": r.state, "busy": self._busy(r),
                "name": r.name, "uptime": up, "commands": r.commands, "logins": r.logins, "errors": r.errors,
                "last_error": r.last_error, "session": (r.session or {}).get("kind")}

    def counts(self):
        online = sum(1 for r in self.recs.values() if r.state == "online")
        return {"total": len(self.recs), "online": online,
                "friend": sum(1 for r in self.recs.values() if r.mode == "friend"),
                "group": sum(1 for r in self.recs.values() if r.mode == "group"),
                "busy": sum(1 for r in self.recs.values() if r.state == "online" and self._busy(r))}

    def today_commands(self):
        return int(self.stats["daily"].get(date.today().isoformat(), 0))

    def top(self, key, n=5):
        items = sorted(self.stats.get(key, {}).items(), key=lambda kv: -kv[1])
        return items[:n]

    def report_text(self):
        c = self.counts()
        return (f"📊 تقرير البوتات\n🟢 أونلاين: {c['online']}/{c['total']}  (صديق {c['friend']} · مجموعة {c['group']})\n"
                f"💬 أوامر اليوم: {self.today_commands()}\n"
                f"🚫 محظورين: {len(self.settings['banned'])}  ·  🛠 الصيانة: {'شغالة' if self.settings['maintenance'] else 'مطفية'}")

    # ───────────── الحظر والإعدادات ─────────────
    def is_game_admin(self, uid):
        return str(uid) in ENV_GAME_ADMINS or str(uid) in self.settings["game_admins"]

    def _count(self, cmd, sender, r):
        r.commands += 1
        r.last_cmd_at = time.time()
        d = self.stats
        d["commands"][cmd] = d["commands"].get(cmd, 0) + 1
        d["users"][sender] = d["users"].get(sender, 0) + 1
        day = date.today().isoformat()
        d["daily"][day] = d["daily"].get(day, 0) + 1
        for k in list(d["daily"]):                       # نحتفظ بآخر 30 يوم
            if len(d["daily"]) > 30:
                d["daily"].pop(sorted(d["daily"])[0])
            else:
                break
        if r.commands % 10 == 0:
            self.save()

    # ───────────── أوامر اللعبة ─────────────
    async def _hook(self, r, bot, cmd, args, sender_uid, private, chat_id=None):
        """يرجع True إذا عالج الأمر (وإلا يكمل البوت للأوامر العادية !play ...)"""
        is_clan = (private == "clan")
        sender = str(sender_uid) if sender_uid else None
        cmd = (cmd or "").lower().lstrip("/!")
        # أوامر OB551 الاجتماعية/الترفيهية: لكل البوتات (صديق أو group)، خاص أو شات الفريق
        social = cmd in social_commands.ALL_CMDS
        if not sender or not sender.isdigit() or (cmd not in FRIEND_CMDS and not social):
            return False

        async def to_sender(text):
            colored = "\n".join("[B][C]" + ln for ln in str(text).split("\n"))
            if is_clan and chat_id:
                await bot._clan_reply(chat_id, colored)
            else:
                await bot._private_reply(sender, colored)

        async def ack(text):
            if is_clan or private:
                await to_sender(text)
            else:
                await bot.say(text)

        # في شات الفريق: help و dance/em (بغير صيغة STRAVEX) و stop تبقى للموسيقى
        strav = len(args) >= 3 and args[0].isdigit() and args[-1].isdigit()
        if not private:
            if cmd in ("help", "start", "bot", "h", "admin"):
                return False
            if cmd in ("dance", "em") and not strav:
                return False

        # حظر / صيانة / تبريد / أوامر موقوفة (المدراء مستثنون)
        admin = self.is_game_admin(sender)
        if sender in self.settings["banned"]:
            if time.time() - self._ban_warn.get(sender, 0) > 60:
                self._ban_warn[sender] = time.time()
                await to_sender(messages.t("banned_user"))
            return True
        if cmd != "stop" and not admin:
            if self.settings["maintenance"]:
                await to_sender(self.settings.get("maint_msg") or messages.t("maintenance"))
                return True
            group = CMD_GROUP.get(cmd)
            if group and group in self.settings["disabled_cmds"]:
                await to_sender(messages.t("cmd_disabled"))
                return True
            cool = float(self.settings.get("cooldown", DEFAULT_COOLDOWN))
            now = time.time()
            last = self._cool.get(sender, 0)
            if cool > 0 and now - last < cool:
                if now - self._cool_warn.get(sender, 0) > 10:
                    self._cool_warn[sender] = now
                    await to_sender(messages.t("cooldown", seconds=int(cool)))
                return True
            self._cool[sender] = now
        self._count(cmd, sender, r)

        # ── المساعدة والمعلومات ──
        if cmd in ("help", "start", "bot", "h"):
            await to_sender(messages.t("friend_help"))
            if r.mode == "friend":
                for key in ("friend_help2", "friend_help3", "friend_help4"):
                    await asyncio.sleep(2.0)
                    await to_sender(messages.t(key))
            return True
        if cmd == "admin":
            await to_sender(messages.t("admin_info"))
            return True

        # ── /time : كم باقي من وقتك مع البوت ──
        if cmd == "time":
            s = r.session or {}
            if not s or not (bot.in_team or r.lock.locked()):
                await ack(messages.t("time_none"))
            elif not s.get("expires"):
                await ack(messages.t("time_unlimited"))
            else:
                left = self._fmt_left(s["expires"] - time.time())
                key = "time_left" if s.get("owner") == sender else "music_busy_timed"
                await ack(messages.t(key, remaining=left))
            return True

        # ── /stop ──
        if cmd == "stop":
            s = r.session
            if s and (s.get("owner") == sender or admin):
                if s.get("kind") == "music" and bot.in_team:
                    await bot.leave()
                self._cancel_session(r)
                await to_sender(messages.t("friend_ok", text="تم الإيقاف"))
                return True
            if private:
                await to_sender(messages.t("nothing_playing"))
                return True
            return False

        # ── أوامر المهام: ما تتداخل (بس الأوامر اللي فعلاً تدخل فريق بكود) ──
        TEAM_CMDS = ("3", "5", "6", "em", "dance", "evo", "music", "evos", "ai", "msg")
        if cmd in TEAM_CMDS and self._busy(r):
            s = r.session or {}
            if s.get("expires"):
                await to_sender(messages.t("music_busy_timed", remaining=self._fmt_left(s["expires"] - time.time())))
            else:
                await to_sender(messages.t("friend_busy"))
            return True

        # /msg كود النص  — يدخل الفريق ويرسل النص عدد مرات (يتحكم فيها /edmsg، حد أقصى MAX_MESSEG) ثم يطلع
        if cmd == "msg":
            if not private:
                return False
            text0 = " ".join(args[1:]).strip()
            if not args or not args[0].isdigit() or len(args[0]) < 3 or not text0:
                await to_sender(messages.t("msg_usage"))
                return True
            code = args[0]
            count = max(1, min(int(self.settings.get("max_msgs", DEFAULT_MSGS)), MAX_MESSEG))
            sent = 0
            async with r.lock:
                await ack(messages.t("friend_working", text=f"جاري الدخول للفريق {code}..."))
                if bot.in_team:
                    await bot.leave()
                    await asyncio.sleep(1.0)
                bot.silent_join = True
                try:
                    ok = await bot.join(code)
                    if ok:
                        await asyncio.sleep(1.5)
                        await to_sender(messages.t("msg_started", code=code, count=count))
                        for _ in range(count):
                            if bot.closed or not bot.in_team:
                                break
                            await bot.say("[B][C]" + text0[:100])
                            sent += 1
                            await asyncio.sleep(MSG_DELAY)
                        await asyncio.sleep(0.5)
                        await bot.leave()
                finally:
                    bot.silent_join = False
            if not ok:
                await to_sender(messages.t("friend_fail", text="ما قدرت أنضم للفريق، تأكد من الكود وإن الفريق مفتوح"))
            else:
                await to_sender(messages.t("msg_done", count=sent, code=code))
            return True

        # /3 /5 /6
        if cmd in ("3", "5", "6"):
            size = int(cmd)
            async with r.lock:
                await ack(messages.t("friend_working", text=f"جاري إنشاء فريق {size} لاعبين..."))
                if bot.in_team:
                    await bot.leave()
                    await asyncio.sleep(1.0)
                ok, text = await bot.make_team(size, int(sender))
            await to_sender(messages.t("friend_ok" if ok else "friend_fail", text=text))
            return True

        # /em /dance /evo
        if cmd in ("em", "dance", "evo"):
            if not strav:
                await to_sender(messages.t("friend_usage_dance", name=cmd))
                return True
            uids = [a for a in args[1:-1] if a.isdigit()]
            if not uids:
                await to_sender(messages.t("friend_usage_dance", name=cmd))
                return True
            async with r.lock:
                await ack(messages.t("friend_working", text="جاري التنفيذ..."))
                if bot.in_team:
                    await bot.leave()
                    await asyncio.sleep(1.0)
                ok, text = await bot.dance_uids(args[0], uids, args[-1], evo=(cmd == "evo"))
            await to_sender(messages.t("friend_ok" if ok else "friend_fail", text=text))
            return True

        # /music كود [أغنية]
        if cmd == "music":
            if not private:
                song = " ".join(args).strip()
                if song:
                    await bot.handle_command("!play " + song)
                else:
                    await bot.say(messages.t("play_usage"))
                return True
            if not args or not args[0].isdigit() or len(args[0]) < 3:
                await to_sender(messages.t("music_usage"))
                return True
            code, song = args[0], " ".join(args[1:]).strip()
            await ack(messages.t("friend_working", text=f"جاري الدخول للفريق {code}..."))
            async with r.lock:
                if bot.in_team:
                    await bot.leave()
                    await asyncio.sleep(1.0)
                bot.quiet = False
                ok = await bot.join(code)
            if not ok:
                await to_sender(messages.t("friend_fail", text="ما قدرت أنضم للفريق، تأكد من الكود وإن الفريق مفتوح"))
                return True
            r.session = {"kind": "music", "owner": sender, "since": time.time(), "task": None}
            secs = int(self.settings.get("session_seconds", SESSION_MINUTES * 60))
            if r.mode == "group" and secs > 0:
                r.session["expires"] = time.time() + secs
                r.session["timer"] = asyncio.create_task(self._session_timer(r, bot, r.session, secs, sender))
                await to_sender(messages.t("music_started_timed", duration=fmt_duration(secs), minutes=f"{secs / 60:g}", code=code))
            else:
                await to_sender(messages.t("music_started", code=code))
            if song:
                async def _later():
                    await asyncio.sleep(3)
                    if not bot.closed and bot.in_team:
                        await bot.handle_command("!play " + song)
                r.session["task"] = asyncio.create_task(_later())
            return True

        # /ai كود [نص] — يدخل الفريق، وبعدها أي حد يكتب "& كلام" بشات الفريق يرد عليه البوت بصوت فقط
        if cmd == "ai":
            if not private:
                return False
            if not args or not args[0].isdigit() or len(args[0]) < 3:
                await to_sender(messages.t("ai_usage"))
                return True
            code, text0 = args[0], " ".join(args[1:]).strip()
            await ack(messages.t("friend_working", text=f"جاري الدخول للفريق {code}..."))
            async with r.lock:
                if bot.in_team:
                    await bot.leave()
                    await asyncio.sleep(1.0)
                bot.quiet = False
                ok = await bot.join(code)
            if not ok:
                await to_sender(messages.t("friend_fail", text="ما قدرت أنضم للفريق، تأكد من الكود وإن الفريق مفتوح"))
                return True
            r.session = {"kind": "ai", "owner": sender, "since": time.time(), "task": None}
            await to_sender(messages.t("ai_started", code=code))
            if text0:
                async def _later():
                    await asyncio.sleep(3)
                    if not bot.closed and bot.in_team:
                        await bot._tts_say(text0)
                r.session["task"] = asyncio.create_task(_later())
            return True

        # /evos كود uid  (للمدراء فقط)
        if cmd == "evos":
            if not admin:
                await to_sender(messages.t("friend_no_admin"))
                return True
            if len(args) < 2 or not args[0].isdigit() or not args[1].isdigit():
                await to_sender(messages.t("friend_usage_evos"))
                return True
            code, uid = args[0], args[1]
            await ack(messages.t("friend_working", text=f"/evos بدأ على {uid} في الفريق {code} (للإيقاف: /stop)"))

            async def _run_evos():
                try:
                    async with r.lock:
                        if bot.in_team:
                            await bot.leave()
                            await asyncio.sleep(1.0)
                        bot.quiet = True
                        ok, text = await bot.evos_loop(code, uid, EMOTE_DELAY, None)
                        if not ok:
                            await to_sender(messages.t("friend_fail", text=text))
                except asyncio.CancelledError:
                    await to_sender(messages.t("friend_ok", text="تم إيقاف /evos"))
                finally:
                    bot.quiet = False
                    r.session = None

            r.session = {"kind": "evos", "owner": sender, "since": time.time(), "task": None}
            r.session["task"] = asyncio.create_task(_run_evos())
            return True

        # أوامر OB551 الاجتماعية/الترفيهية (بدون أي سبام) — خاص أو شات الفريق
        if social:
            if cmd in social_commands.ASYNC_CMDS:
                text = await social_commands.reply_async(cmd, args)
            else:
                text = social_commands.reply_sync(cmd, args)
            if text:
                await ack(text)
            return True

        return False


fleet = Fleet()
