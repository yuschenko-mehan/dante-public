"""
wagons.py — parallel wagons: run several queue jobs at once, each its own crew. Off by default.
wagons.py — паралельні вагони: кілька завдань черги разом, кожне власною командою. Типово вимкнено.

EN: a bounded thread pool so one slow job (e.g. a long PolyChat task) does not block the rest —
    today's queue is single-worker, which is exactly the bottleneck this fixes. Enable via a flag
    in the engine; this module is pure and safe to import.
UA: обмежений пул потоків, щоб одне повільне завдання (напр. довгий PolyChat) не блокувало решту —
    нинішня черга однокомандна, і це той самий затор, який ми усуваємо. Вмикати прапорцем у рушії;
    модуль чистий і безпечний для імпорту.
"""
from __future__ import annotations

import concurrent.futures as _cf


def run_wagons(jobs, worker, max_workers: int = 3) -> dict:
    """EN: run worker(job) for every job concurrently; return {index: result or ('ERR', message)}.
       UA: виконати worker(job) для кожного паралельно; повернути {індекс: результат або ('ERR', ...)}.

    EN: bounded by max_workers; a failing worker is captured, never crashes the batch.
    UA: обмежено max_workers; збій робітника фіксується, не валить партію.
    """
    jobs = list(jobs)
    results: dict[int, object] = {}
    if not jobs:
        return results
    workers = max(1, min(max_workers, len(jobs)))
    with _cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(worker, job): i for i, job in enumerate(jobs)}
        for fut in _cf.as_completed(futures):
            i = futures[fut]
            try:
                results[i] = fut.result()
            except Exception as e:  # EN: capture, don't propagate / UA: зловити, не кидати далі
                results[i] = ("ERR", str(e))
    return results
