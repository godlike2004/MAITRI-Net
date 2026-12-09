"""PipelineManager: one MaitriPipeline per signed-in user, created lazily, evicted when idle."""
import threading
import time

from backend.config import settings
from backend.core.pipeline import MaitriPipeline


class PipelineManager:
    def __init__(self, repo, hub):
        self.repo, self.hub = repo, hub
        self._pipes: dict[int, MaitriPipeline] = {}
        self._lock = threading.Lock()

    def get(self, user_id) -> MaitriPipeline:
        with self._lock:
            p = self._pipes.get(user_id)
            if p is None:
                p = MaitriPipeline(user_id, self.repo.for_user(user_id), self.hub, self.repo.get_thresholds(user_id))
                self._pipes[user_id] = p
            p.last_access = time.time()
            return p

    def peek(self, user_id):
        return self._pipes.get(user_id)

    def active(self):
        """Pipelines with a running session (these are ticked every second)."""
        with self._lock:
            return [(uid, p) for uid, p in self._pipes.items() if p.mode != "idle"]

    def evict_idle(self, minutes=None):
        cutoff = time.time() - (minutes or settings.pipeline_idle_minutes) * 60
        with self._lock:
            for uid in [u for u, p in self._pipes.items() if p.mode == "idle" and p.last_access < cutoff]:
                del self._pipes[uid]

    def drop(self, user_id):
        with self._lock:
            p = self._pipes.pop(user_id, None)
        if p:
            p.stop_session()

    def stop_all(self):
        for uid, p in list(self._pipes.items()):
            p.stop_session()
