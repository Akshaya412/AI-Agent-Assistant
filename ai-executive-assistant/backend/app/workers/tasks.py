"""Celery worker tasks: email poller, briefing scheduler, reminder checker."""
import asyncio
import logging
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Email Poller Task
# ---------------------------------------------------------------------------
@celery_app.task(name="app.workers.email_poller.poll_all_users", bind=True, max_retries=3)
def poll_all_users(self):
    """Poll Gmail for all active users every 2 minutes."""
    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.models.user import User
        from app.agents.orchestrator import orchestrator
        from sqlalchemy import select

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(User).where(User.is_active == True, User.google_tokens != None)
            )
            users = result.scalars().all()
            logger.info(f"Email poller: Processing {len(users)} active users")

            for user in users:
                try:
                    await orchestrator.run_workflow_1_email_processing(
                        user_id=str(user.id),
                        google_tokens=user.google_tokens,
                        whatsapp_number=user.whatsapp_number,
                    )
                except Exception as e:
                    logger.error(f"Email poll error for user {user.id}: {e}")

    try:
        asyncio.run(_run())
    except Exception as exc:
        logger.error(f"Email poller task error: {exc}")
        raise self.retry(exc=exc, countdown=60)


# ---------------------------------------------------------------------------
# Briefing Scheduler Task
# ---------------------------------------------------------------------------
@celery_app.task(name="app.workers.briefing_scheduler.send_daily_briefings")
def send_daily_briefings():
    """Send daily morning briefings to all active users at 7 AM."""
    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.models.user import User
        from app.models.email import Email
        from app.models.contact import Meeting
        from app.models.task import Task, TaskStatus
        from app.agents.orchestrator import orchestrator
        from sqlalchemy import select, desc
        from datetime import datetime, timedelta

        async with AsyncSessionLocal() as db:
            result = await db.execute(select(User).where(User.is_active == True))
            users = result.scalars().all()

            today_start = datetime.utcnow().replace(hour=0, minute=0, second=0)

            for user in users:
                try:
                    # Get today's meetings
                    meetings_result = await db.execute(
                        select(Meeting).where(
                            Meeting.user_id == user.id,
                            Meeting.start_time >= today_start,
                            Meeting.start_time < today_start + timedelta(days=1),
                        )
                    )
                    meetings = [
                        {"title": m.title, "start_time": str(m.start_time)}
                        for m in meetings_result.scalars().all()
                    ]

                    # Get important emails
                    emails_result = await db.execute(
                        select(Email).where(
                            Email.user_id == user.id,
                            Email.priority_score >= 70,
                            Email.is_read == False,
                        ).order_by(desc(Email.priority_score)).limit(5)
                    )
                    emails = [
                        {"subject": e.subject, "sender": e.sender, "priority_score": e.priority_score}
                        for e in emails_result.scalars().all()
                    ]

                    # Get pending tasks
                    tasks_result = await db.execute(
                        select(Task).where(
                            Task.user_id == user.id,
                            Task.status.in_([TaskStatus.TODO, TaskStatus.IN_PROGRESS]),
                        ).limit(10)
                    )
                    tasks = [
                        {"title": t.title, "priority": t.priority, "deadline": str(t.deadline)}
                        for t in tasks_result.scalars().all()
                    ]

                    await orchestrator.run_daily_briefing(
                        user_id=str(user.id),
                        user_name=user.name or "Executive",
                        important_emails=emails,
                        todays_meetings=meetings,
                        pending_tasks=tasks,
                    )
                except Exception as e:
                    logger.error(f"Briefing error for user {user.id}: {e}")

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# Reminder Checker Task
# ---------------------------------------------------------------------------
@celery_app.task(name="app.workers.reminder_checker.check_all_reminders")
def check_all_reminders():
    """Check for upcoming deadlines and send reminders every 15 minutes."""
    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.models.user import User
        from app.models.task import Task, Reminder
        from app.models.contact import Meeting
        from app.agents.orchestrator import orchestrator
        from app.core.websocket import ws_manager
        from sqlalchemy import select, and_
        from datetime import datetime, timedelta

        async with AsyncSessionLocal() as db:
            now = datetime.utcnow()
            soon = now + timedelta(hours=1, minutes=30)

            # Find unsent reminders due in the next 1.5 hours
            result = await db.execute(
                select(Reminder).where(
                    and_(
                        Reminder.is_sent == False,
                        Reminder.remind_at <= soon,
                        Reminder.remind_at >= now,
                    )
                )
            )
            due_reminders = result.scalars().all()

            for reminder in due_reminders:
                try:
                    await ws_manager.send_to_user(
                        str(reminder.user_id),
                        {
                            "event": "reminder",
                            "data": {
                                "title": reminder.title,
                                "message": reminder.message,
                                "remind_at": str(reminder.remind_at),
                            },
                        },
                    )
                    reminder.is_sent = True
                    from datetime import datetime
                    reminder.sent_at = datetime.utcnow()
                except Exception as e:
                    logger.error(f"Reminder send error {reminder.id}: {e}")

    asyncio.run(_run())


# Explicit __all__ so that wildcard imports in email_poller.py, briefing_scheduler.py,
# and reminder_checker.py export only the task functions — not re-exported class stubs.
__all__ = [
    "poll_all_users",
    "send_daily_briefings",
    "check_all_reminders",
]
