"""Фоновое выполнение генерации меню без ожидания в HTTP-запросе.

Небольшой встроенный пул подходит для учебного развёртывания без Redis и
отдельного worker-процесса. Состояние всегда сохраняется в PostgreSQL/SQLite.
После перезапуска процесса потерянные pending-задания завершаются ошибкой по TTL.
"""

import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.db import close_old_connections
from django.utils import timezone

from studio.models import MenuGeneration
from studio.services.common import Problem, event
from studio.services.menu_generation import generate

logger = logging.getLogger(__name__)


def _env_int(name, default, low, high):
    try:
        value = int(os.getenv(name, "") or default)
    except ValueError:
        return default
    return value if low <= value <= high else default


WORKERS = _env_int("MENU_WORKERS", 2, 1, 8)
QUEUE_LIMIT = _env_int("MENU_QUEUE_LIMIT", 8, 1, 256)
STALE_SECONDS = _env_int("MENU_STALE_SECONDS", 300, 60, 86400)

_executor = ThreadPoolExecutor(
    max_workers=WORKERS,
    thread_name_prefix="nutrio-menu",
)
_slots = threading.BoundedSemaphore(QUEUE_LIMIT)


class MenuQueueFull(Exception):
    pass


def _release_slot(_future):
    _slots.release()


def enqueue_menu(generation_id):
    """Ставит задание в ограниченную очередь текущего web-процесса."""
    if not _slots.acquire(blocking=False):
        raise MenuQueueFull
    try:
        future = _executor.submit(run_menu_generation, generation_id)
    except Exception:
        _slots.release()
        raise
    future.add_done_callback(_release_slot)


def _mark_failed(generation, message):
    now = timezone.now()
    updated = MenuGeneration.objects.filter(
        pk=generation.pk,
        status=MenuGeneration.Status.PENDING,
    ).update(
        status=MenuGeneration.Status.FAILED,
        error=message[:500],
        updated=now,
        completed=now,
    )
    if updated:
        event(generation.user, "menu_generation_failed")
    return updated


def run_menu_generation(generation_id):
    """Выполняет одно задание и атомарно фиксирует его конечное состояние."""
    close_old_connections()
    started = time.monotonic()
    generation = None
    try:
        generation = MenuGeneration.objects.select_related("user").filter(
            pk=generation_id,
            status=MenuGeneration.Status.PENDING,
        ).first()
        if generation is None:
            return
        try:
            result = generate(generation.user, generation.request_payload)
        except Problem as exc:
            _mark_failed(generation, exc.message)
            logger.warning(
                "Menu generation failed: id=%s request_id=%s elapsed_ms=%s status=%s error=%s",
                generation.pk,
                generation.request_id,
                round((time.monotonic() - started) * 1000),
                exc.status,
                exc.message,
            )
            return
        except Exception:
            _mark_failed(
                generation,
                "Не удалось сформировать меню. Повторите запрос немного позже.",
            )
            logger.exception(
                "Unexpected menu generation error: id=%s request_id=%s",
                generation.pk,
                generation.request_id,
            )
            return

        now = timezone.now()
        updated = MenuGeneration.objects.filter(
            pk=generation.pk,
            status=MenuGeneration.Status.PENDING,
        ).update(
            status=MenuGeneration.Status.COMPLETED,
            targets=result["targets"],
            menu=result["menu"],
            totals=result["totals"],
            within_target=result["within_target"],
            error="",
            updated=now,
            completed=now,
        )
        if updated:
            event(generation.user, "menu_generation_completed")
        logger.info(
            "Menu generation finished: id=%s request_id=%s elapsed_ms=%s saved=%s",
            generation.pk,
            generation.request_id,
            round((time.monotonic() - started) * 1000),
            bool(updated),
        )
    except Exception:
        # Ошибка самой БД не должна завершать поток пула. Запись останется
        # pending и будет переведена в failed механизмом TTL.
        logger.exception("Menu worker infrastructure error: id=%s", generation_id)
    finally:
        close_old_connections()


def fail_if_stale(generation):
    """Не даёт заданию после остановки процесса навсегда остаться pending."""
    if generation.status != MenuGeneration.Status.PENDING:
        return generation
    now = timezone.now()
    if generation.updated > now - timedelta(seconds=STALE_SECONDS):
        return generation
    if _mark_failed(
        generation,
        "Генерация была прервана. Сформируйте новое меню.",
    ):
        generation.refresh_from_db()
    return generation
