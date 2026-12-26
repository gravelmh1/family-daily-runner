"""Free Gemini (Google AI Studio key in the GEMINI_API_KEY secret). Same approach as the K-Beauty blog:
flash models only (the free tier has no quota for pro), best first; when one is busy, wait and try the next."""
import json
import os
import re
import time
import urllib.error
import urllib.request

API = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"


def key():
    return os.environ.get("GEMINI_API_KEY", "").strip()


def list_models(k):
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                                 headers={"x-goog-api-key": k})
    with urllib.request.urlopen(req, timeout=30) as r:
        ms = json.load(r).get("models", [])
    names = [m["name"].split("/")[-1] for m in ms if "generateContent" in m.get("supportedGenerationMethods", [])]
    names = [n for n in names if n.startswith("gemini") and "flash" in n and not any(
        x in n for x in ("image", "tts", "live", "audio", "robotics", "computer", "native", "embedding", "8b", "thinking-exp"))]

    def ver(n):
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return float(m.group(1)) if m else 0
    tier = lambda n: 2 if "lite" in n else 1
    stable = lambda n: 1 if ("preview" in n or "exp" in n) else 0
    return sorted(names, key=lambda n: (tier(n), -ver(n), stable(n), n))


def ask_json(prompt, models, max_tokens=16000, temperature=0.6, log=print):
    k = key()
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens,
                                 "responseMimeType": "application/json"}}
    last = None
    for m in models[:5]:
        for attempt in range(2):
            req = urllib.request.Request(API.format(m=m), json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "x-goog-api-key": k})
            try:
                with urllib.request.urlopen(req, timeout=240) as r:
                    resp = json.load(r)
                c0 = resp["candidates"][0]
                txt = "".join(p.get("text", "") for p in (c0.get("content") or {}).get("parts", []))
                mm = re.search(r"[\[{].*[\]}]", txt, re.S)
                if not mm:
                    raise ValueError(f"no JSON from {m} (finish {c0.get('finishReason')})")
                log(f"gemini model used: {m}")
                return json.loads(mm.group(0))
            except urllib.error.HTTPError as e:
                last = e
                log(f"gemini {m} HTTP {e.code}")
                if e.code not in (429, 500, 503):
                    break
                time.sleep(30)
            except Exception as e:
                last = e
                log(f"gemini {m} error: {str(e)[:120]}")
                break
    raise last or RuntimeError("no Gemini model answered")
