"""Arka plan iş (görev) yöneticisi: video oluşturma işlemleri ayrı iş parçacığında çalışır."""
from __future__ import annotations

import threading
import time
import traceback
import uuid
from typing import Any, Callable


class Job:
    def __init__(self, job_id: str):
        self.id = job_id
        self.status = "bekliyor"      # bekliyor | calisiyor | basarili | hata
        self.progress = 0
        self.step = "Kuyrukta"
        self.logs: list[str] = []
        self.result: dict[str, Any] | None = None
        self.error: str | None = None
        self.created = time.time()
        self.finished: float | None = None
        self._lock = threading.Lock()

    def set(self, progress: int, step: str) -> None:
        with self._lock:
            self.progress = max(self.progress if self.status == "calisiyor" else 0,
                                int(progress))
            self.step = step

    def log(self, msg: str) -> None:
        with self._lock:
            stamp = time.strftime("%H:%M:%S")
            self.logs.append(f"[{stamp}] {msg}")
            if len(self.logs) > 200:
                self.logs = self.logs[-200:]

    def to_dict(self) -> dict:
        with self._lock:
            return {
                "id": self.id,
                "status": self.status,
                "progress": self.progress,
                "step": self.step,
                "logs": self.logs[-40:],
                "result": self.result,
                "error": self.error,
                "created": self.created,
                "finished": self.finished,
            }


JOBS: dict[str, Job] = {}
_MAX_JOBS = 50


def start(func: Callable[[Job], None]) -> Job:
    """Yeni bir iş başlatır."""
    if len(JOBS) >= _MAX_JOBS:
        # en eski tamamlanmış işi temizle
        done = [j for j in JOBS.values() if j.status in ("basarili", "hata")]
        done.sort(key=lambda j: j.finished or j.created)
        for j in done[: len(done) // 2 + 1]:
            JOBS.pop(j.id, None)

    job = Job(uuid.uuid4().hex[:12])
    JOBS[job.id] = job

    def _run():
        job.status = "calisiyor"
        job.step = "Başlatılıyor"
        try:
            func(job)
            if job.status != "hata":
                job.status = "basarili"
                job.progress = 100
                job.step = "Tamamlandı"
        except Exception as exc:
            job.status = "hata"
            job.error = str(exc)
            job.step = "Hata"
            job.log("HATA: " + str(exc))
            job.log(traceback.format_exc(limit=3)[-600:])
        finally:
            job.finished = time.time()

    threading.Thread(target=_run, daemon=True, name=f"job-{job.id}").start()
    return job


def get(job_id: str) -> Job | None:
    return JOBS.get(job_id)


def list_jobs(limit: int = 20) -> list[Job]:
    jobs = sorted(JOBS.values(), key=lambda j: j.created, reverse=True)
    return jobs[:limit]
