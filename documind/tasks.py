"""Background ingestion tasks. Start with: celery -A documind.celery_app.celery worker -l info"""
from pathlib import Path
from .celery_app import celery

if celery is not None:
    @celery.task(name="documind.ingest_document")
    def ingest_document(path, username, role, original_name):
        from .store import DocumentStore
        class Uploaded:
            def __init__(self, file_path):
                self.path=Path(file_path); self.name=original_name
            def getvalue(self): return self.path.read_bytes()
        from .config import settings
        from .security import init_security, get_user
        init_security()
        try:
            user=get_user(username)
            if not user:
                raise PermissionError("The account is inactive or no longer exists; ingestion was not processed.")
            result=DocumentStore(settings.data_dir).add_upload(Uploaded(path),user)
            return {"filename":original_name,"status":"indexed",**result}
        finally:
            try: Path(path).unlink(missing_ok=True)
            except OSError: pass
else:
    def ingest_document(*args, **kwargs):
        raise RuntimeError("Celery is not installed. Install requirements and configure DOCUMIND_REDIS_URL.")


def enqueue_ingestion(path, user, original_name=None):
    if celery is None:
        raise RuntimeError("Background ingestion is unavailable. Install Celery and configure Redis, or use normal upload processing.")
    return ingest_document.delay(str(path), user["username"], user["role"], original_name or Path(path).name)
