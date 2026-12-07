"""Pick the local model + parallelism to fit THIS machine, write hw.json.
Hardware changes (better GPU, other PC, laptop) -> Dante adapts itself. Defensive; never raises.
Данте сам підлаштовується під залізо. Claude seed 2026-12-07; бригади гартують далі."""
import json, os, shutil, subprocess
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "hw.json"   # C:\DANTE\dante\hw.json

# (min_vram_mb, max_vram_mb, ollama model, base parallel). Smallest that fits is the safe default.
TIERS = [
    (0,     3000,  "qwen2.5-coder:3b",  3),
    (3000,  6500,  "qwen2.5-coder:7b",  3),
    (6500,  12000, "qwen2.5-coder:14b", 2),
    (12000, 10**9, "qwen2.5-coder:32b", 2),
]

def vram_mb():
    exe = shutil.which("nvidia-smi")
    if exe:
        try:
            r = subprocess.run([exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=15)
            vals = [int(x) for x in r.stdout.replace(",", " ").split() if x.strip().isdigit()]
            if vals:
                return max(vals)
        except Exception:
            pass
    return 0   # no NVIDIA -> CPU/iGPU -> smallest tier (fail-safe)

def pick(vram, cores):
    model, par = TIERS[0][2], TIERS[0][3]
    for lo, hi, m, p in TIERS:
        if lo <= vram < hi:
            model, par = m, p
            break
    par = max(1, min(par, max(1, cores // 2)))   # never more parallel than the CPU can bear
    return model, par

def main():
    try:
        vram, cores = vram_mb(), (os.cpu_count() or 2)
        model, par = pick(vram, cores)
        data = {"vram_mb": vram, "cores": cores, "model": model, "parallel": par}
        OUT.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        print("hw-autoscale:", data)
    except Exception as e:
        print("hw-autoscale error:", e)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
