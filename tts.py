# -*- coding: utf-8 -*-
"""تحويل نص إلى صوت (مجاني، بدون مفتاح API).
الأساسي: edge-tts (أصوات مايكروسوفت العصبية). الاحتياطي: gTTS.
المتغيرات: TTS_VOICE_AR · TTS_VOICE_EN · TTS_RATE · TTS_PITCH"""
import asyncio
import os
import re
import tempfile

VOICE_AR = os.environ.get("TTS_VOICE_AR", "ar-SA-HamedNeural")  # صوت رجالي سعودي فخم وواضح
VOICE_EN = os.environ.get("TTS_VOICE_EN", "en-US-JennyNeural")    # صوت إنجليزي طبيعي
RATE = os.environ.get("TTS_RATE", "-4%")                        # سرعة متزنة وواضحة
PITCH = os.environ.get("TTS_PITCH", "+0Hz")
_AR = re.compile(r"[؀-ۿ]")


def _clean(text):
    if not text:
        return ""
    text = str(text)
    text = re.sub(r"\[[0-9A-Fa-f]{6}\]", "", text)               # إزالة أكواد الألوان مثل [FFFFFF]
    text = re.sub(r"[^\w\s؀-ۿ،.؟!؟,:؛\-]", " ", text)           # إزالة الرموز الزخرفية مع حفظ علامات الترقيم
    text = re.sub(r"\s+([،.؟!؟,:؛])", r"\1", text)               # ضبط المسافات قبل علامات الترقيم
    text = re.sub(r"([،.؟!؟,:؛])([^\s\d])", r"\1 \2", text)      # إضافة مسافة بعد علامات الترقيم لوقفة طبيعية
    text = re.sub(r"\s+", " ", text).strip()                      # توحيد المسافات الزائدة
    return text


def _create_temp_mp3_path():
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        return tmp.name


async def synth_to_file(text):
    """يرجع مسار ملف mp3 فيه الصوت (الحذف على المستدعي). يرفع استثناء لو فشل كل شيء."""
    text = _clean(text)
    if not text:
        raise ValueError("empty text")

    is_ar = bool(_AR.search(text))
    voice = VOICE_AR if is_ar else VOICE_EN
    path = _create_temp_mp3_path()
    err = None

    # 1. المحاولة الأساسية عبر edge-tts
    try:
        import edge_tts

        com = edge_tts.Communicate(text, voice, rate=RATE, pitch=PITCH)
        await com.save(path)
        if os.path.exists(path) and os.path.getsize(path) > 0:
            return path
    except Exception as e:
        err = e

    # 2. المحاولة الاحتياطية عبر gTTS
    try:
        from gtts import gTTS

        def _g():
            gTTS(text, lang="ar" if is_ar else "en").save(path)

        await asyncio.get_running_loop().run_in_executor(None, _g)
        if os.path.exists(path) and os.path.getsize(path) > 0:
            return path
    except Exception as e:
        err = err or e

    # تنظيف الملف الفارغ إذا فشل التوليد
    if os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass

    raise RuntimeError(f"tts failed: {err}")


if __name__ == "__main__":
    async def _test():
        sample = "أهلاً بك يا صديقي، هذا اختبار لصوت واضح وطبيعي داخل البوت!"
        mp3_path = await synth_to_file(sample)
        print("Saved MP3 to:", mp3_path)

    asyncio.run(_test())
