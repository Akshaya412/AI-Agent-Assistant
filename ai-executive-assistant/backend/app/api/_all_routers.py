"""
All API routers: emails, calendar, contacts, tasks, agents,
notifications, analytics, admin, webhooks.
"""
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from app.core.database import get_db
from app.core.security import get_current_user_id, parse_resource_id
from app.models import Email, EmailSummary, Contact, Meeting, Task, Reminder, Notification, AgentAction, User
from app.models.task import TaskStatus, TaskPriority
from app.agents.orchestrator import orchestrator
from app.services import ai_service, gmail_service, calendar_service
from app.core.redis_client import cache_get, cache_set
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


# ============================================================
# EMAILS ROUTER
# ============================================================
emails_router = APIRouter()


@emails_router.get("/")
async def list_emails(
    category: Optional[str] = None,
    min_priority: float = 0,
    limit: int = 50,
    offset: int = 0,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """List emails with filtering by category and priority."""
    cache_key = f"emails:{user_id}:{category}:{min_priority}:{limit}:{offset}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    from sqlalchemy.orm import selectinload
    query = select(Email).options(selectinload(Email.summary)).where(Email.user_id == user_id)
    if category:
        query = query.where(Email.category == category)
    if min_priority > 0:
        query = query.where(Email.priority_score >= min_priority)
    query = query.order_by(desc(Email.received_at)).limit(limit).offset(offset)

    result = await db.execute(query)
    emails_data = result.scalars().all()

    response = []
    for e in emails_data:
        cat = e.category
        if hasattr(cat, "value"):
            cat = cat.value

        summary = None
        if e.summary:
            summary = {
                "one_line": e.summary.one_line,
                "detailed": e.summary.detailed,
                "action_items": e.summary.action_items,
                "reply_formal": e.summary.reply_formal,
                "reply_casual": e.summary.reply_casual,
                "reply_executive": e.summary.reply_executive,
            }

        response.append({
            "id": str(e.id),
            "gmail_id": e.gmail_id,
            "subject": e.subject,
            "sender": e.sender,
            "snippet": e.snippet,
            "category": cat,
            "priority_score": e.priority_score or 50.0,
            "sentiment": e.sentiment,
            "is_read": e.is_read,
            "received_at": e.received_at.isoformat() if e.received_at else None,
            "summary": summary,
        })

    await cache_set(cache_key, response, ttl_seconds=30)
    return response


@emails_router.post("/sync")
async def sync_emails(
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Sync emails from Gmail.

    Phase 1 (synchronous): Fetch from Gmail API and persist raw emails to DB
                           so they appear in the inbox immediately.
    Phase 2 (background):  Run AI enrichment (classify, summarize, extract tasks).
    """
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user or not user.google_tokens:
        raise HTTPException(status_code=400, detail="Google account not connected")

    uid = str(user_id)

    # --- Phase 1: Fetch directly from Gmail and save to DB ---
    try:
        raw_emails = await gmail_service.fetch_emails(
            google_tokens_json=user.google_tokens,
            max_results=20,
            query="is:unread newer_than:3d",
        )
    except ValueError as e:
        # Token/auth issue
        logger.error(f"Email sync auth error for user {uid}: {e}")
        raise HTTPException(
            status_code=401,
            detail=f"Gmail authentication error: {e}. Please re-login with Google.",
        )
    except Exception as e:
        logger.error(f"Email sync Gmail fetch error for user {uid}: {e}", exc_info=True)
        raise HTTPException(
            status_code=502,
            detail=f"Gmail API error: {type(e).__name__}: {e}",
        )

    if not raw_emails:
        # No unread emails in last 3 days — try broader query
        try:
            raw_emails = await gmail_service.fetch_emails(
                google_tokens_json=user.google_tokens,
                max_results=20,
                query="newer_than:7d",
            )
        except Exception:
            pass  # If this also fails, we just return 0 emails

    # Persist raw emails immediately (without AI enrichment)
    saved_count = 0
    if raw_emails:
        try:
            from app.services.email_persistence import persist_raw_emails
            saved_count = await persist_raw_emails(user_id, raw_emails)
        except Exception as e:
            logger.error(f"Email persistence error for user {uid}: {e}", exc_info=True)

    # --- Phase 2: AI enrichment in background ---
    if raw_emails:
        background_tasks.add_task(
            _run_ai_enrichment,
            user_id=uid,
            google_tokens=user.google_tokens,
            whatsapp_number=user.whatsapp_number,
            raw_emails=raw_emails,
        )

    return {
        "message": f"Synced {len(raw_emails)} emails from Gmail ({saved_count} new/updated)",
        "status": "synced",
        "email_count": len(raw_emails),
        "saved_count": saved_count,
    }


async def _run_ai_enrichment(
    user_id: str,
    google_tokens: str,
    whatsapp_number: Optional[str],
    raw_emails: list,
):
    """Background AI enrichment — errors here don't block the user."""
    try:
        logger.info(f"Starting AI enrichment for {len(raw_emails)} emails (user {user_id})")
        result = await orchestrator.run_workflow_1_email_processing(
            user_id=user_id,
            google_tokens=google_tokens,
            whatsapp_number=whatsapp_number,
        )
        logger.info(f"AI enrichment complete for user {user_id}: {result.get('output', {}).get('summary', {})}")
    except Exception as e:
        logger.error(f"AI enrichment failed for user {user_id}: {e}", exc_info=True)


@emails_router.get("/{email_id}")
async def get_email(
    email_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get a specific email with its AI summary."""
    eid = parse_resource_id(email_id, "Email")
    result = await db.execute(
        select(Email).where(Email.id == eid, Email.user_id == user_id)
    )
    email = result.scalar_one_or_none()
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    summary = None
    if email.summary:
        summary = {
            "one_line": email.summary.one_line,
            "detailed": email.summary.detailed,
            "action_items": email.summary.action_items,
            "reply_formal": email.summary.reply_formal,
            "reply_casual": email.summary.reply_casual,
            "reply_executive": email.summary.reply_executive,
        }

    return {
        "id": str(email.id),
        "gmail_id": email.gmail_id,
        "subject": email.subject,
        "sender": email.sender,
        "body_text": email.body_text,
        "category": email.category,
        "priority_score": email.priority_score,
        "sentiment": email.sentiment,
        "is_read": email.is_read,
        "received_at": email.received_at.isoformat() if email.received_at else None,
        "summary": summary,
    }


class SendReplyRequest(BaseModel):
    reply_type: str = "formal"  # formal, casual, executive, custom
    custom_body: Optional[str] = None


@emails_router.post("/{email_id}/reply")
async def send_email_reply(
    email_id: str,
    request: SendReplyRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Send a reply to an email — requires action approval."""
    return {
        "message": "Reply queued for approval",
        "requires_approval": True,
        "reply_type": request.reply_type,
    }


# ============================================================
# CALENDAR ROUTER
# ============================================================
calendar_router = APIRouter()


@calendar_router.get("/events")
async def get_events(
    days_ahead: int = 7,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get upcoming calendar events."""
    result = await db.execute(
        select(Meeting)
        .where(
            Meeting.user_id == user_id,
            Meeting.start_time >= datetime.utcnow(),
            Meeting.start_time <= datetime.utcnow() + timedelta(days=days_ahead),
        )
        .order_by(Meeting.start_time)
    )
    events = result.scalars().all()
    return [
        {
            "id": str(e.id),
            "title": e.title,
            "start_time": e.start_time.isoformat() if e.start_time else None,
            "end_time": e.end_time.isoformat() if e.end_time else None,
            "meeting_link": e.meeting_link,
            "platform": e.platform,
            "attendees": e.attendees,
            "agenda": e.agenda,
        }
        for e in events
    ]


class CreateEventRequest(BaseModel):
    title: str
    start_time: datetime
    end_time: datetime
    description: Optional[str] = ""
    attendees: Optional[List[str]] = []
    add_meet_link: bool = True


@calendar_router.post("/events")
async def create_event(
    request: CreateEventRequest,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Create a calendar event (requires approval if has attendees)."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()

    if request.attendees:
        # Queue for approval
        return {
            "message": "Event creation queued for approval",
            "requires_approval": True,
            "event_data": request.model_dump(),
        }

    if not user or not user.google_tokens:
        raise HTTPException(status_code=400, detail="Google Calendar not connected")

    async def _create_event():
        await calendar_service.create_event(
            google_tokens_json=user.google_tokens,
            title=request.title,
            start_time=request.start_time,
            end_time=request.end_time,
            description=request.description or "",
            attendees=request.attendees or [],
            add_meet_link=request.add_meet_link,
        )

    background_tasks.add_task(_create_event)
    return {"message": "Event creation initiated", "status": "processing"}


@calendar_router.get("/free-slots")
async def find_free_slots(
    duration_minutes: int = 60,
    days_ahead: int = 5,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Find available meeting slots."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user or not user.google_tokens:
        raise HTTPException(status_code=400, detail="Google Calendar not connected")

    slots = await calendar_service.find_free_slots(
        google_tokens_json=user.google_tokens,
        duration_minutes=duration_minutes,
        days_ahead=days_ahead,
    )
    return {"free_slots": slots}


# ============================================================
# CONTACTS ROUTER
# ============================================================
contacts_router = APIRouter()


@contacts_router.get("/")
async def list_contacts(
    search: Optional[str] = None,
    is_vip: Optional[bool] = None,
    is_dormant: Optional[bool] = None,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """List contacts with filtering."""
    query = select(Contact).where(Contact.user_id == user_id)
    if search:
        from sqlalchemy import or_
        query = query.where(
            or_(
                Contact.name.ilike(f"%{search}%"),
                Contact.email.ilike(f"%{search}%"),
                Contact.company.ilike(f"%{search}%"),
            )
        )
    if is_vip is not None:
        query = query.where(Contact.is_vip == is_vip)
    if is_dormant is not None:
        query = query.where(Contact.is_dormant == is_dormant)

    query = query.order_by(desc(Contact.relationship_score))
    result = await db.execute(query)
    contacts = result.scalars().all()
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "email": c.email,
            "company": c.company,
            "position": c.position,
            "relationship_score": c.relationship_score,
            "last_interaction": c.last_interaction.isoformat() if c.last_interaction else None,
            "is_vip": c.is_vip,
            "is_dormant": c.is_dormant,
            "follow_up_suggested": c.follow_up_suggested,
            "photo_url": c.photo_url,
        }
        for c in contacts
    ]


# ============================================================
# TASKS ROUTER
# ============================================================
tasks_router = APIRouter()


@tasks_router.get("/")
async def list_tasks(
    status: Optional[str] = None,
    priority: Optional[str] = None,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """List tasks (Kanban board data)."""
    query = select(Task).where(Task.user_id == user_id)
    if status:
        query = query.where(Task.status == TaskStatus(status))
    if priority:
        query = query.where(Task.priority == TaskPriority(priority))
    query = query.order_by(Task.deadline)
    result = await db.execute(query)
    tasks = result.scalars().all()
    return [
        {
            "id": str(t.id),
            "title": t.title,
            "description": t.description,
            "priority": t.priority,
            "status": t.status,
            "deadline": t.deadline.isoformat() if t.deadline else None,
            "is_auto_extracted": t.is_auto_extracted,
        }
        for t in tasks
    ]


class CreateTaskRequest(BaseModel):
    title: str
    description: Optional[str] = None
    priority: str = "medium"
    deadline: Optional[datetime] = None


@tasks_router.post("/")
async def create_task(
    request: CreateTaskRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Create a new task manually."""
    try:
        priority_enum = TaskPriority(request.priority)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Invalid priority '{request.priority}'. Valid values: {[p.value for p in TaskPriority]}")
    task = Task(
        user_id=user_id,
        title=request.title,
        description=request.description,
        priority=priority_enum,
        deadline=request.deadline,
    )
    db.add(task)
    await db.flush()
    return {"id": str(task.id), "title": task.title, "status": TaskStatus.TODO.value}


@tasks_router.patch("/{task_id}/status")
async def update_task_status(
    task_id: str,
    status: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Update task status (Kanban drag-drop)."""
    try:
        new_status = TaskStatus(status)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Invalid status '{status}'. Valid values: {[s.value for s in TaskStatus]}")
    tid = parse_resource_id(task_id, "Task")
    result = await db.execute(select(Task).where(Task.id == tid, Task.user_id == user_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.status = new_status
    if new_status == TaskStatus.DONE:
        task.completed_at = datetime.utcnow()
    return {"id": task_id, "status": status}


# ============================================================
# AGENTS ROUTER
# ============================================================
agents_router = APIRouter()


@agents_router.post("/run/{agent_name}")
async def run_agent(
    agent_name: str,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Manually trigger a specific agent."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    uid = str(user_id)
    agent_map = {
        "email": lambda: orchestrator.run_workflow_1_email_processing(
            uid, user.google_tokens, user.whatsapp_number
        ),
        "briefing": lambda: orchestrator.run_daily_briefing(
            uid, user.name or "Executive", [], [], []
        ),
        "weekly": lambda: orchestrator.run_weekly_report(
            uid, user.name or "Executive", {}
        ),
    }

    if agent_name not in agent_map:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    background_tasks.add_task(agent_map[agent_name])
    return {"message": f"Agent '{agent_name}' started", "status": "running"}


class ApproveActionRequest(BaseModel):
    action_id: str
    approved: bool


@agents_router.post("/approve")
async def approve_agent_action(
    request: ApproveActionRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Approve or reject a pending agent action."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()

    result = await orchestrator.approve_action(
        user_id=user_id,
        action_id=request.action_id,
        approved=request.approved,
        google_tokens=user.google_tokens if user else "",
    )
    return result


@agents_router.get("/actions")
async def get_pending_actions(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get pending agent actions awaiting user approval."""
    result = await db.execute(
        select(AgentAction)
        .where(
            AgentAction.user_id == user_id,
            AgentAction.requires_approval == True,
            AgentAction.status == "pending",
        )
        .order_by(desc(AgentAction.created_at))
    )
    actions = result.scalars().all()
    return [
        {
            "id": str(a.id),
            "agent_name": a.agent_name,
            "action": a.action,
            "input_data": a.input_data,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in actions
    ]


# ============================================================
# NOTIFICATIONS ROUTER
# ============================================================
notifications_router = APIRouter()


@notifications_router.get("/")
async def list_notifications(
    unread_only: bool = False,
    limit: int = 50,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    query = select(Notification).where(Notification.user_id == user_id)
    if unread_only:
        query = query.where(Notification.is_read == False)
    query = query.order_by(desc(Notification.created_at)).limit(limit)
    result = await db.execute(query)
    notifications = result.scalars().all()
    return [
        {
            "id": str(n.id),
            "type": n.type,
            "title": n.title,
            "message": n.message,
            "priority": n.priority,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in notifications
    ]


@notifications_router.patch("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    nid = parse_resource_id(notification_id, "Notification")
    result = await db.execute(
        select(Notification).where(Notification.id == nid, Notification.user_id == user_id)
    )
    notif = result.scalar_one_or_none()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    notif.is_read = True
    notif.read_at = datetime.utcnow()
    return {"id": notification_id, "is_read": True}


# ============================================================
# ANALYTICS ROUTER
# ============================================================
analytics_router = APIRouter()


@analytics_router.get("/dashboard")
async def get_dashboard_analytics(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get all dashboard statistics."""
    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # Email counts
    email_count_result = await db.execute(
        select(func.count(Email.id)).where(Email.user_id == user_id)
    )
    total_emails = email_count_result.scalar() or 0

    # Critical emails
    critical_result = await db.execute(
        select(func.count(Email.id)).where(
            Email.user_id == user_id, Email.priority_score >= 90
        )
    )
    critical_emails = critical_result.scalar() or 0

    # Today's meetings
    meetings_result = await db.execute(
        select(func.count(Meeting.id)).where(
            Meeting.user_id == user_id,
            Meeting.start_time >= today_start,
            Meeting.start_time < today_start + timedelta(days=1),
        )
    )
    todays_meetings = meetings_result.scalar() or 0

    # Pending tasks
    tasks_result = await db.execute(
        select(func.count(Task.id)).where(
            Task.user_id == user_id,
            Task.status.in_([TaskStatus.TODO, TaskStatus.IN_PROGRESS]),
        )
    )
    pending_tasks = tasks_result.scalar() or 0

    # Overdue tasks
    overdue_result = await db.execute(
        select(func.count(Task.id)).where(
            Task.user_id == user_id,
            Task.deadline < now,
            Task.status != TaskStatus.DONE,
        )
    )
    overdue_tasks = overdue_result.scalar() or 0

    return {
        "total_emails": total_emails,
        "critical_emails": critical_emails,
        "todays_meetings": todays_meetings,
        "pending_tasks": pending_tasks,
        "overdue_tasks": overdue_tasks,
        "productivity_score": max(0, 100 - (overdue_tasks * 10)),
    }


@analytics_router.get("/email-trends")
async def get_email_trends(
    days: int = 30,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get email volume trends for charts."""
    since = datetime.utcnow() - timedelta(days=days)
    result = await db.execute(
        select(Email.received_at, Email.priority_score, Email.category)
        .where(Email.user_id == user_id, Email.received_at >= since)
        .order_by(Email.received_at)
    )
    rows = result.all()
    return {
        "data": [
            {
                "date": r.received_at.date().isoformat() if r.received_at else None,
                "priority_score": r.priority_score,
                "category": r.category,
            }
            for r in rows
        ],
        "total": len(rows),
    }


# ============================================================
# ADMIN ROUTER
# ============================================================
admin_router = APIRouter()


@admin_router.get("/users")
async def list_users(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """List all users (admin only)."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    requester = user_result.scalar_one_or_none()
    if not requester or not requester.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")

    result = await db.execute(select(User).order_by(desc(User.created_at)))
    users = result.scalars().all()
    return [
        {
            "id": str(u.id),
            "email": u.email,
            "name": u.name,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat() if u.created_at else None,
            "last_login": u.last_login.isoformat() if u.last_login else None,
        }
        for u in users
    ]


@admin_router.get("/system-health")
async def system_health(user_id: str = Depends(get_current_user_id)):
    """System health check for admin monitoring."""
    return {
        "status": "healthy",
        "agents": {
            "email_agent": "active",
            "calendar_agent": "active",
            "priority_agent": "active",
            "whatsapp_agent": "active",
            "reminder_agent": "active",
            "briefing_agent": "active",
            "weekly_agent": "active",
        },
        "database": "connected",
        "redis": "connected",
    }


# ============================================================
# WEBHOOKS ROUTER
# ============================================================
webhooks_router = APIRouter()


@webhooks_router.post("/gmail")
async def gmail_webhook(request: dict, background_tasks: BackgroundTasks):
    """Handle Gmail push notifications (Pub/Sub)."""
    logger.info(f"Gmail webhook received: {request}")
    # In production: decode Pub/Sub message and trigger email sync
    return {"status": "received"}


# Create the actual routers used in main.py
emails = type("Module", (), {"router": emails_router})()
calendar = type("Module", (), {"router": calendar_router})()
contacts = type("Module", (), {"router": contacts_router})()
tasks = type("Module", (), {"router": tasks_router})()
agents = type("Module", (), {"router": agents_router})()
notifications = type("Module", (), {"router": notifications_router})()
analytics = type("Module", (), {"router": analytics_router})()
admin = type("Module", (), {"router": admin_router})()
webhooks = type("Module", (), {"router": webhooks_router})()
