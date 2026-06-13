"""
Meta WhatsApp Cloud API Service
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Replaces Twilio sandbox with the official Meta Cloud API.

✅ No "join code" required for receivers
✅ 1,000 free conversations/month
✅ Uses your own WhatsApp Business number in production
✅ Simple HTTP REST API (no extra SDK needed)

Setup:
  1. Go to https://developers.facebook.com → Create App → Business
  2. Add WhatsApp product → note your Phone Number ID
  3. Generate a permanent access token (System User in Business Manager)
  4. Set META_WA_PHONE_NUMBER_ID and META_WA_ACCESS_TOKEN in .env

Test Mode (no verification needed):
  - In Meta Developer Console → WhatsApp → API Setup
  - Add your phone number as a test recipient
  - Messages go through immediately with no join code
"""

import httpx
import logging
from typing import Optional, Dict, Any
from app.core.config import settings

logger = logging.getLogger(__name__)

# Meta Graph API base URL
META_API_VERSION = "v22.0"
META_API_BASE = f"https://graph.facebook.com/{META_API_VERSION}"


def _get_headers() -> Dict[str, str]:
    """Return authorization headers for Meta API."""
    return {
        "Authorization": f"Bearer {settings.META_WA_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }


def _is_configured() -> bool:
    """Check if Meta WhatsApp credentials are configured."""
    has_token = bool(getattr(settings, "META_WA_ACCESS_TOKEN", None))
    has_phone_id = bool(getattr(settings, "META_WA_PHONE_NUMBER_ID", None))
    if not has_token or not has_phone_id:
        logger.warning(
            "Meta WhatsApp not configured — set META_WA_ACCESS_TOKEN and "
            "META_WA_PHONE_NUMBER_ID in your .env"
        )
        return False
    return True


def _normalize_phone(number: str) -> str:
    """
    Normalize phone number to E.164 format (e.g., +919963178252).
    Strips 'whatsapp:' prefix if present.
    """
    number = number.strip()
    if number.startswith("whatsapp:"):
        number = number[len("whatsapp:"):]
    # Ensure + prefix
    if not number.startswith("+"):
        number = f"+{number}"
    return number


async def send_whatsapp_message(
    to_number: str,
    message: str,
    trigger_reason: str = "",
) -> Dict[str, Any]:
    """
    Send a WhatsApp message via Meta Cloud API.

    Args:
        to_number:       Recipient phone number (any format, e.g. +91..., whatsapp:+91...)
        message:         The text message body
        trigger_reason:  Optional label for logging

    Returns:
        Dict with status, message_id, and error (if any)
    """
    if not _is_configured():
        return {"status": "skipped", "reason": "meta_whatsapp_not_configured"}

    to_number = _normalize_phone(to_number)
    phone_number_id = settings.META_WA_PHONE_NUMBER_ID
    url = f"{META_API_BASE}/{phone_number_id}/messages"

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_number,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": message,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(url, headers=_get_headers(), json=payload)
            data = response.json()

            if response.status_code == 200 and "messages" in data:
                msg_id = data["messages"][0].get("id", "unknown")
                logger.info(
                    f"✅ WhatsApp sent to {to_number}: ID={msg_id}, Reason={trigger_reason}"
                )
                return {"status": "sent", "message_id": msg_id, "to": to_number}
            else:
                error_msg = data.get("error", {}).get("message", str(data))
                logger.error(f"❌ WhatsApp API error for {to_number}: {error_msg}")
                return {"status": "failed", "error": error_msg, "to": to_number}

    except httpx.TimeoutException:
        logger.error(f"WhatsApp send timeout for {to_number}")
        return {"status": "failed", "error": "Request timed out", "to": to_number}
    except Exception as e:
        logger.error(f"WhatsApp send error for {to_number}: {e}")
        return {"status": "failed", "error": str(e), "to": to_number}


async def send_template_message(
    to_number: str,
    template_name: str,
    language_code: str = "en_US",
    components: Optional[list] = None,
) -> Dict[str, Any]:
    """
    Send a pre-approved template message via Meta Cloud API.

    Use this when:
    - Initiating a conversation (user hasn't messaged in 24h)
    - Sending marketing/transactional notifications

    Args:
        to_number:      Recipient phone number
        template_name:  Name of your approved template in Meta Business Manager
        language_code:  Template language (default: en_US)
        components:     Optional template variable components

    Returns:
        Dict with status and message_id
    """
    if not _is_configured():
        return {"status": "skipped", "reason": "meta_whatsapp_not_configured"}

    to_number = _normalize_phone(to_number)
    phone_number_id = settings.META_WA_PHONE_NUMBER_ID
    url = f"{META_API_BASE}/{phone_number_id}/messages"

    template_payload: Dict[str, Any] = {
        "name": template_name,
        "language": {"code": language_code},
    }
    if components:
        template_payload["components"] = components

    payload = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "template",
        "template": template_payload,
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(url, headers=_get_headers(), json=payload)
            data = response.json()

            if response.status_code == 200 and "messages" in data:
                msg_id = data["messages"][0].get("id", "unknown")
                logger.info(f"✅ WhatsApp template '{template_name}' sent to {to_number}")
                return {"status": "sent", "message_id": msg_id, "to": to_number}
            else:
                error_msg = data.get("error", {}).get("message", str(data))
                logger.error(f"❌ Template send error: {error_msg}")
                return {"status": "failed", "error": error_msg}

    except Exception as e:
        logger.error(f"Template send error: {e}")
        return {"status": "failed", "error": str(e)}


# ---------------------------------------------------------------------------
# Message Formatters (same interface as the old twilio_service.py)
# ---------------------------------------------------------------------------

def format_critical_email_alert(
    subject: str,
    sender: str,
    priority_score: float,
    summary: str,
) -> str:
    """Format a WhatsApp alert message for a critical email."""
    return (
        f"🚨 *URGENT Email Alert*\n\n"
        f"*From:* {sender}\n"
        f"*Subject:* {subject}\n"
        f"*Priority:* {priority_score:.0f}/100\n\n"
        f"*Summary:* {summary}\n\n"
        f"_Open your AI Assistant dashboard to respond._"
    )


def format_meeting_reminder_alert(
    meeting_title: str,
    start_time: str,
    meeting_link: str = "",
    minutes_until: int = 60,
) -> str:
    """Format a WhatsApp meeting reminder."""
    link_text = f"\n*Join:* {meeting_link}" if meeting_link else ""
    return (
        f"📅 *Meeting Reminder*\n\n"
        f"*{meeting_title}*\n"
        f"Starting in {minutes_until} minutes ({start_time})"
        f"{link_text}\n\n"
        f"_Check your agenda in the AI Assistant._"
    )


def format_deadline_alert(task_title: str, deadline: str, priority: str) -> str:
    """Format a deadline approaching WhatsApp alert."""
    priority_emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}.get(
        priority, "⚪"
    )
    return (
        f"{priority_emoji} *Deadline Alert*\n\n"
        f"*Task:* {task_title}\n"
        f"*Due:* {deadline}\n"
        f"*Priority:* {priority.capitalize()}\n\n"
        f"_Mark complete in your AI Assistant._"
    )
