"""Thread-safe progress for a download waiting for its APK response headers."""
import threading
import time
import uuid

MESSAGES = {
    "received": "다운로드 요청을 받았어요. 앱 파일을 준비할게요.",
    "queued": "다른 앱 파일을 준비 중이에요. 순서가 되면 진행할게요.",
    "checking": "앱 파일과 설치 정보를 확인하고 있어요.",
    "lint": "앱 화면과 설정을 확인하고 있어요.",
    "startup": "앱이 정상적으로 열리는지 확인하고 있어요.",
    "build": "설치할 앱 파일을 만들고 있어요.",
    "ready": "앱 파일이 준비됐어요. 다운로드를 시작할게요.",
    "failed": "앱 파일을 준비하지 못했어요. 다시 시도해 주세요.",
    "unknown": "서버의 응답을 기다리고 있어요.",
}


class ApkPreparationProgress:
    def __init__(self, *, clock=time.monotonic, retention_seconds=3600):
        self._clock = clock
        self._retention = retention_seconds
        self._lock = threading.Lock()
        self._requests = {}

    def _prune(self):
        cutoff = self._clock()-self._retention
        for key in list(self._requests):
            row = self._requests[key]
            if row["stage"] in ("ready", "failed") and row["updated"] < cutoff:
                del self._requests[key]

    def begin(self, task_id, request_id):
        with self._lock:
            self._prune()
            token = uuid.uuid4().hex
            self._requests[(task_id, request_id)] = {
                "token": token, "stage": "received", "started": self._clock(), "updated": self._clock()}
            return (task_id, request_id, token)

    def advance(self, lease, stage):
        if stage not in MESSAGES or stage == "unknown":
            raise ValueError("Invalid APK preparation stage")
        with self._lock:
            row = self._requests.get(lease[:2])
            if row is None or row["token"] != lease[2] or row["stage"] in ("ready", "failed"):
                return False
            if row["stage"] == stage:
                return False
            row.update(stage=stage, updated=self._clock())
            return True

    def snapshot(self, task_id, request_id):
        with self._lock:
            self._prune()
            row = self._requests.get((task_id, request_id))
            stage = row["stage"] if row else "unknown"
            return {"task_id": task_id, "request_id": request_id, "stage": stage,
                    "state": stage if stage in ("unknown", "ready", "failed") else "preparing",
                    "message": MESSAGES[stage],
                    "elapsed_seconds": max(0.0, self._clock()-row["started"]) if row else 0.0}
