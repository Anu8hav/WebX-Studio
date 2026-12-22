"""Run accepted operations and reconcile their Daytona ownership."""

from __future__ import annotations

import asyncio
import math
import threading
import time
import uuid
from contextlib import contextmanager

from app.operations import Operations
from app.sandbox import DaytonaSandbox, OperationDeadline, delete_owned_sandbox
from app.settings import Settings

CLEANUP_SECONDS = 6
SWEEP_SECONDS = 1


class Lifecycle:
    def __init__(self, settings: Settings):
        self.store = Operations(settings.state_dir)
        self.build_slots = asyncio.Semaphore(settings.max_concurrent_builds)
        self.jobs: dict[tuple[str, str], asyncio.Task] = {}
        self.interruptions: dict[tuple[str, str], threading.Event] = {}
        self.deletions: dict[tuple[str, str], asyncio.Task] = {}

    @contextmanager
    def sandbox_session(self, row, budget, ttl_seconds):
        kind, key = row["kind"], row["key"]
        budget(60)
        name = f"webx-{kind}-{uuid.uuid4().hex}"
        if not self.store.reserve_sandbox(kind, key, name):
            raise OperationDeadline("Operation is no longer active")
        runner = DaytonaSandbox(budget=budget)
        sandbox_id = runner.create(name, math.ceil(ttl_seconds / 60) + 1)
        self.store.remember_sandbox(kind, key, sandbox_id)
        budget(60)
        yield runner

    def launch(self, row, execute, preview_ttl=None):
        identity = row["kind"], row["key"]
        interrupted = threading.Event()
        task = asyncio.create_task(self._run(row, execute, preview_ttl, interrupted))
        self.jobs[identity] = task
        self.interruptions[identity] = interrupted

        def forget(_):
            self.jobs.pop(identity, None)
            self.interruptions.pop(identity, None)

        task.add_done_callback(forget)
        return task

    async def _run(self, row, execute, preview_ttl, interrupted):
        kind, key = row["kind"], row["key"]
        remaining = max(0, row["deadline"] - time.time())
        deadline = time.monotonic() + remaining

        def budget(step_seconds):
            seconds = math.floor(deadline - time.monotonic())
            if interrupted.is_set() or seconds < 1:
                raise OperationDeadline("Operation budget exhausted")
            return min(step_seconds, seconds)

        def work():
            if interrupted.is_set() or time.monotonic() >= deadline:
                raise OperationDeadline("Operation budget exhausted")
            return execute(lambda: self.sandbox_session(row, budget, remaining + (preview_ttl or 0)))

        try:
            async with asyncio.timeout(remaining):
                if kind == "build":
                    async with self.build_slots:
                        started = self.store.query("""
                            UPDATE operations SET status='running'
                            WHERE kind='build' AND key=? AND status='queued' AND deadline>?
                        """, key, time.time())
                        if not started:
                            raise OperationDeadline("Build could not start before its deadline")
                        result = await asyncio.to_thread(work)
                        cleaned = await self.cleanup(self.store.get(kind, key))
                        if time.monotonic() >= deadline:
                            raise OperationDeadline("Build deadline reached during finalization")
                        if result["passed"] and not cleaned:
                            self.store.finish(kind, key, "failed")
                        else:
                            self.store.finish(kind, key, "completed", result=result)
                else:
                    await self.clean_previous_previews(row)
                    await asyncio.to_thread(work)
                    if time.monotonic() >= deadline:
                        raise OperationDeadline("Preview startup deadline reached")
                    self.store.finish(kind, key, "running", expires_at=time.time() + preview_ttl)
        except TimeoutError:
            self.store.finish(kind, key, "timed_out" if kind == "build" else "failed")
        except asyncio.CancelledError:
            self.store.finish(kind, key, "failed")
        except Exception:
            self.store.finish(kind, key, "failed")
        finally:
            interrupted.set()
            current = self.store.get(kind, key)
            if current["status"] != "running":
                self.schedule_cleanup(current)

    async def clean_previous_previews(self, row):
        previous = [
            other for other in self.store.previews(row["run_id"])
            if other["key"] != row["key"] and other["cleanup_status"] != "complete"
        ]
        if previous:
            cleaned = await asyncio.gather(*(self.cleanup(other) for other in previous))
            if not all(cleaned):
                raise RuntimeError("Previous preview cleanup unconfirmed")

    def stop_preview(self, row):
        key = row["key"]
        self.store.finish("preview", key, "stopping")
        self.store.query("""
            UPDATE operations SET status='stopping' WHERE kind='preview' AND key=? AND status='running'
        """, key)
        self.interrupt("preview", key)
        current = self.store.get("preview", key)
        self.schedule_cleanup(current)

    def interrupt(self, kind, key):
        task = self.jobs.get((kind, key))
        if task is not None:
            self.interruptions[(kind, key)].set()
            task.cancel()

    def schedule_cleanup(self, row):
        kind, key = row["kind"], row["key"]
        identity = kind, key
        if row["cleanup_status"] == "complete" or row["sandbox_name"] is None:
            self.store.query("""
                UPDATE operations SET status='stopped'
                WHERE kind='preview' AND key=? AND status='stopping'
            """, key)
            return None
        task = self.deletions.get(identity)
        if task is None:
            task = asyncio.create_task(self._delete(row))
            self.deletions[identity] = task
            task.add_done_callback(lambda _: self.deletions.pop(identity, None))
        return task

    async def cleanup(self, row):
        task = self.schedule_cleanup(row)
        if task is None:
            return True
        try:
            return await asyncio.wait_for(asyncio.shield(task), CLEANUP_SECONDS)
        except TimeoutError:
            return False

    async def _delete(self, row):
        kind, key = row["kind"], row["key"]
        try:
            deleted = await asyncio.to_thread(
                delete_owned_sandbox, row,
                lambda sandbox_id: self.store.remember_sandbox(kind, key, sandbox_id),
                CLEANUP_SECONDS - 1,
            )
        except Exception:
            deleted = False
        self.store.query("""
            UPDATE operations SET cleanup_status=?, retry_at=?,
                status=CASE WHEN ? AND status='stopping' THEN 'stopped' ELSE status END
            WHERE kind=? AND key=?
        """, "complete" if deleted else "failed", time.time() + 60, deleted, kind, key)
        return deleted

    async def sweep(self):
        while True:
            self.store.expire_previews()
            for row in self.store.query("""
                SELECT * FROM operations
                WHERE sandbox_name IS NOT NULL AND cleanup_status!='complete' AND retry_at<=?
                    AND status NOT IN ('queued','running','starting')
            """, time.time()):
                self.schedule_cleanup(row)
            await asyncio.sleep(SWEEP_SECONDS)

    async def shutdown(self, sweeper):
        tasks = [sweeper, *self.jobs.values()]
        for interrupted in self.interruptions.values():
            interrupted.set()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.store.reconcile()
        deletions = list(self.deletions.values())
        if deletions:
            _, pending = await asyncio.wait(deletions, timeout=CLEANUP_SECONDS)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
