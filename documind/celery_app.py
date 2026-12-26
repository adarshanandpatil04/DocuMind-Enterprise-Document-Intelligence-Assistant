"""Optional Celery application for Redis-backed background processing."""
import os

try:
    from celery import Celery
except ImportError:  # Web app remains usable without the optional worker stack.
    celery = None
else:
    celery = Celery("documind", broker=os.getenv("DOCUMIND_REDIS_URL", "redis://localhost:6379/0"),
                    backend=os.getenv("DOCUMIND_REDIS_URL", "redis://localhost:6379/1"))
    celery.conf.update(task_serializer="json", result_serializer="json", accept_content=["json"],
                       task_track_started=True, timezone="UTC", enable_utc=True,
                       task_acks_late=True, worker_prefetch_multiplier=1)
