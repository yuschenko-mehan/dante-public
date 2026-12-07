"""Runnable test for hw-autoscale (plain asserts, no pytest needed)."""
from dante.hw_autoscale import pick
def run():
    assert pick(0, 8)[0]      == "qwen2.5-coder:3b",  "CPU/iGPU -> 3b"
    assert pick(2048, 8)[0]   == "qwen2.5-coder:3b",  "2GB -> 3b"
    assert pick(4000, 8)[0]   == "qwen2.5-coder:7b",  "4GB -> 7b"
    assert pick(8000, 16)[0]  == "qwen2.5-coder:14b", "8GB -> 14b"
    assert pick(24000, 32)[0] == "qwen2.5-coder:32b", "24GB -> 32b"
    assert pick(8000, 2)[1]   == 1,                    "2 cores -> parallel 1"
    assert pick(24000, 64)[1] <= 2,                    "cap base parallel"
    print("TEST OK: hw-autoscale 7/7")
if __name__ == "__main__":
    run()
