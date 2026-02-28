from __future__ import annotations

import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from .douyin_downloader import process_share_text

DOWNLOAD_DIR = Path(os.getenv("DOWNLOAD_DIR", "/douyin_video"))
USER_DATA_DIR = Path(os.getenv("USER_DATA_DIR", "/chrome_user_data"))
MAX_WORKERS = int(os.getenv("MAX_WORKERS", "2"))
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "*")


class CreateTaskRequest(BaseModel):
    share_text: str = Field(min_length=8, description="Full Douyin share text")


class CreateTaskResponse(BaseModel):
    task_id: str


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    message: Optional[str] = None
    created_at: str
    updated_at: str
    file_name: Optional[str] = None
    video_id: Optional[str] = None
    download_url: Optional[str] = None


@dataclass
class DownloadTask:
    task_id: str
    share_text: str
    status: str = "queued"  # queued, running, ready, downloading, deleted, failed
    message: Optional[str] = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    file_path: Optional[Path] = None
    file_name: Optional[str] = None
    video_id: Optional[str] = None
    download_token: str = field(default_factory=lambda: uuid.uuid4().hex)

    def touch(self) -> None:
        self.updated_at = datetime.now(timezone.utc)


app = FastAPI(title="Douyin Downloader API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN] if FRONTEND_ORIGIN != "*" else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

executor = ThreadPoolExecutor(max_workers=MAX_WORKERS)
tasks: dict[str, DownloadTask] = {}
lock = threading.Lock()


def _run_task(task_id: str) -> None:
    with lock:
        task = tasks.get(task_id)
        if not task:
            return
        task.status = "running"
        task.touch()

    try:
        file_path, video_id, file_name = process_share_text(
            share_text=task.share_text,
            output_dir=DOWNLOAD_DIR,
            user_data_dir=USER_DATA_DIR,
        )
        with lock:
            task = tasks[task_id]
            task.file_path = file_path
            task.video_id = video_id
            task.file_name = file_name
            task.status = "ready"
            task.message = "Download completed"
            task.touch()
    except Exception as exc:  # noqa: BLE001
        with lock:
            task = tasks[task_id]
            task.status = "failed"
            task.message = str(exc)
            task.touch()


def _task_to_response(task: DownloadTask) -> TaskStatusResponse:
    download_url = None
    if task.status in {"ready", "downloading"}:
        download_url = f"/api/tasks/{task.task_id}/download?token={task.download_token}"

    return TaskStatusResponse(
        task_id=task.task_id,
        status=task.status,
        message=task.message,
        created_at=task.created_at.isoformat(),
        updated_at=task.updated_at.isoformat(),
        file_name=task.file_name,
        video_id=task.video_id,
        download_url=download_url,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/tasks", response_model=CreateTaskResponse)
def create_task(payload: CreateTaskRequest) -> CreateTaskResponse:
    task_id = uuid.uuid4().hex
    task = DownloadTask(task_id=task_id, share_text=payload.share_text.strip())

    with lock:
        tasks[task_id] = task

    executor.submit(_run_task, task_id)
    return CreateTaskResponse(task_id=task_id)


@app.get("/api/tasks/{task_id}", response_model=TaskStatusResponse)
def get_task(task_id: str) -> TaskStatusResponse:
    with lock:
        task = tasks.get(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        return _task_to_response(task)


@app.get("/api/tasks/{task_id}/download", response_model=None)
def download_task_file(task_id: str, token: str = Query(...)) -> Response:
    with lock:
        task = tasks.get(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        if task.status not in {"ready", "downloading"}:
            raise HTTPException(status_code=409, detail="Task is not ready")
        if token != task.download_token:
            raise HTTPException(status_code=403, detail="Invalid token")
        if not task.file_path or not task.file_path.exists():
            raise HTTPException(status_code=410, detail="File already removed")
        task.status = "downloading"
        task.touch()
        path = task.file_path
        filename = path.name

    def _cleanup() -> None:
        with lock:
            t = tasks.get(task_id)
            if not t or not t.file_path:
                return
            target = t.file_path
        try:
            if target.exists():
                target.unlink()
            with lock:
                t = tasks.get(task_id)
                if t:
                    t.status = "deleted"
                    t.message = "File delivered and deleted"
                    t.file_path = None
                    t.touch()
        except Exception as exc:  # noqa: BLE001
            with lock:
                t = tasks.get(task_id)
                if t:
                    t.status = "failed"
                    t.message = f"Cleanup failed: {exc}"
                    t.touch()

    return FileResponse(
        path=path,
        filename=filename,
        media_type="video/mp4",
        background=BackgroundTask(_cleanup),
    )
