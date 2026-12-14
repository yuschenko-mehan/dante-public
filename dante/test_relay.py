"""
test_relay.py — the train-relay logic without network or real models.
test_relay.py — логіка естафети потягів без мережі й реальних моделей.
"""
import tempfile
from pathlib import Path

from dante import relay


TRACKS = ["A", "B", "C", "D", "E", "F"]
NOW = 1000.0


def _budget_worker(per_crew=2):
    """EN: a worker whose crew can do `per_crew` steps, then its quota is gone. / UA: група робить per_crew кроків."""
    counts = {}

    def worker(step, crew):
        key = tuple(crew)
        counts[key] = counts.get(key, 0) + 1
        if counts[key] > per_crew:
            raise relay.QuotaExhausted()
        return f"{step} by {','.join(crew)}"
    return worker


def test_relay_finishes_across_legs(tmp_path):
    rp = tmp_path / "railway.json"
    steps = ["s1", "s2", "s3", "s4", "s5"]
    cp = relay.run_relay("proj", steps, _budget_worker(2), TRACKS, k=2,
                         base=tmp_path, now=NOW, railway_path=rp)
    assert cp["status"] == "done"
    assert all(s in cp["done"] for s in steps)      # EN: every step carried to the end / UA: усі кроки довезено
    assert cp["leg"] >= 3                            # EN: needed several train legs / UA: кілька етапів
    assert len(cp["exhausted"]) >= 4                 # EN: spent crews retired / UA: вичерпані групи зняті


def test_relay_parks_when_all_exhausted(tmp_path):
    rp = tmp_path / "railway.json"
    steps = ["s1", "s2", "s3"]
    # EN: every crew is dead on arrival -> after all tracks retire, project parks. / UA: усі групи мертві -> waiting.
    cp = relay.run_relay("proj2", steps, _budget_worker(0), TRACKS, k=2,
                         base=tmp_path, now=NOW, railway_path=rp)
    assert cp["status"] == "waiting"
    assert len(cp["pending"]) == 3 and not cp["done"]   # EN: nothing lost / UA: нічого не втрачено
    assert len(cp["exhausted"]) == len(TRACKS)


def test_relay_resumes_from_checkpoint(tmp_path):
    rp = tmp_path / "railway.json"
    # EN: a prior leg already did s1; the additional train must keep it and finish s2. / UA: підхопити s1, доробити s2.
    pre = relay.init_checkpoint("proj3", ["s1", "s2"])
    pre["done"]["s1"] = "old result"
    pre["pending"] = ["s2"]
    relay.save(pre, base=tmp_path)
    cp = relay.run_relay("proj3", ["s1", "s2"], _budget_worker(2), TRACKS, k=2,
                         base=tmp_path, now=NOW, railway_path=rp)
    assert cp["status"] == "done"
    assert cp["done"]["s1"] == "old result"          # EN: previous result carried forward / UA: старе збережено
    assert "s2" in cp["done"]


def test_relay_resumes_after_cooldown(tmp_path):
    # EN: all trains spent -> parked; after the cooldown the next run starts an additional train from the
    #     stopping point and finishes. / UA: усе вичерпано -> паркування; після кулдауну — новий потяг доробляє.
    rp = tmp_path / "railway.json"
    steps = ["s1", "s2"]
    cp = relay.run_relay("proj4", steps, _budget_worker(0), TRACKS, k=2,
                         base=tmp_path, now=NOW, railway_path=rp)
    assert cp["status"] == "waiting" and not cp["done"]
    cp = relay.run_relay("proj4", steps, _budget_worker(5), TRACKS, k=2,
                         base=tmp_path, now=NOW + 100000, railway_path=rp)
    assert cp["status"] == "done" and set(cp["done"]) >= {"s1", "s2"}


def test_is_quota_error():
    assert relay.is_quota_error("HTTP 429 Too Many Requests")
    assert relay.is_quota_error("402 insufficient balance")
    assert not relay.is_quota_error("ValueError: bad syntax")


if __name__ == "__main__":
    import sys
    fails = 0
    for nm, fn in sorted(globals().items()):
        if nm.startswith("test_") and callable(fn):
            d = Path(tempfile.mkdtemp())
            try:
                import inspect
                fn(d) if inspect.signature(fn).parameters else fn()
                print("PASS", nm)
            except AssertionError as e:
                fails += 1
                print("FAIL", nm, e)
    print("DONE", "all green" if not fails else f"{fails} failed")
    sys.exit(1 if fails else 0)
