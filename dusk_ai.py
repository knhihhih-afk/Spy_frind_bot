# -*- coding: utf-8 -*-
"""مزود Dusk AI (متوافق مع OpenAI). الإعدادات في الملف dusk_ai_config.json:
   url · model · api_key
ممكن تتجاوزها بمتغيرات بيئة: DUSK_AI_URL / DUSK_AI_MODEL / DUSK_AI_API_KEY
هذا المزود أول واحد يجربه ai_reply.py، ولو فشل ينتقل للمزودين الثانيين."""
import json
import os

import requests

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.environ.get("DUSK_AI_CONFIG", os.path.join(BASE, "dusk_ai_config.json"))


def load_config():
    cfg = {}
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8-sig") as f:
            cfg = json.load(f)
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"[DUSK] config error: {e}", flush=True)
    return {
        "url": (os.environ.get("DUSK_AI_URL") or cfg.get("url") or "").rstrip("/"),
        "model": os.environ.get("DUSK_AI_MODEL") or cfg.get("model") or "",
        "api_key": os.environ.get("DUSK_AI_API_KEY") or cfg.get("api_key") or "",
    }


def enabled():
    c = load_config()
    return bool(c["url"] and c["model"] and c["api_key"])


def ask(text, system, timeout=8.0, max_tokens=100):
    """يرجع نص الرد، أو يرمي استثناء عند الفشل"""
    c = load_config()
    if not (c["url"] and c["model"] and c["api_key"]):
        raise RuntimeError("dusk: config incomplete")
    r = requests.post(
        c["url"] + "/chat/completions", timeout=timeout,
        headers={"Authorization": "Bearer " + c["api_key"]},
        json={"model": c["model"], "max_tokens": max_tokens, "temperature": 0.8,
              "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]
