# تشغيل:  python test_dusk.py     (يختبر Dusk AI ويطبع الرد)
import time
import dusk_ai
import ai_reply

print("enabled:", dusk_ai.enabled(), dusk_ai.load_config()["url"], dusk_ai.load_config()["model"])
t = time.time()
try:
    print("raw :", dusk_ai.ask("هلا، كيفك؟", ai_reply.SYSTEM))
except Exception as e:
    print("FAILED:", type(e).__name__, e)
print("bot :", ai_reply.asyncio.run(ai_reply.reply("هلا، كيفك؟")), f"({time.time() - t:.1f}s)")
