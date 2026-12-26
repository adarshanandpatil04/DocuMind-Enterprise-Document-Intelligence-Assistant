from documind.celery_app import celery
from documind.tasks import enqueue_ingestion
import pytest


def test_background_ingestion_reports_missing_optional_worker_stack(tmp_path):
    if celery is None:
        with pytest.raises(RuntimeError, match="Background ingestion is unavailable"):
            enqueue_ingestion(tmp_path/"file.pdf", {"username":"u","role":"member"})
    else:
        assert callable(enqueue_ingestion)
