"""
probe_ping.py — tiny 'OK' ping to confirm fixed model names answer. Free/local only.
probe_ping.py — крихітний пінг, щоб підтвердити, що виправлені назви відповідають. Лише безкоштовні/локальні.
"""
import dataclasses
from dante.config import load_settings
from dante.llm import OpenAICompatibleLLM

s = load_settings()
by = {p.name: p for p in s.providers}


def ping(p, label):
    try:
        r = OpenAICompatibleLLM(p, s).complete(
            "Answer briefly.", "Reply with the single word OK.",
            max_tokens=64, timeout_s=60, retries=1)
        print(f"OK   {label:16} {p.model:32} -> {r.content.strip()[:30]!r}")
    except Exception as e:
        print(f"ERR  {label:16} {p.model:32} -> {str(e)[:150]}")


for n in ("glm", "deepseek", "local-7b"):
    ping(by[n], n)
# EN: ernie — test ONLY the free variant (no paid call without the author's say-so). / UA: лише :free.
ping(by["ernie"], "ernie(:free)")
