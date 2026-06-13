try:
    from google import genai as _genai_new
    _USE_NEW_SDK = True
except ImportError:
    import google.generativeai as _genai_old  # type: ignore
    _USE_NEW_SDK = False

from openai import AsyncOpenAI
from app.core.config import settings
from typing import Optional, List, Dict, Any
import logging
import json

logger = logging.getLogger(__name__)

# Configure AI clients
if _USE_NEW_SDK:
    _genai_client = _genai_new.Client(api_key=settings.GEMINI_API_KEY) if settings.GEMINI_API_KEY else None
else:
    import google.generativeai as genai  # type: ignore
    if settings.GEMINI_API_KEY:
        genai.configure(api_key=settings.GEMINI_API_KEY)
    _genai_client = None

openai_client: Optional[AsyncOpenAI] = None
if settings.OPENAI_API_KEY:
    openai_client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


async def call_gemini(
    prompt: str,
    model: Optional[str] = None,
    json_response: bool = False,
    temperature: float = 0.3,
    system_instruction: Optional[str] = None,
) -> str:
    """Call Gemini API with automatic fallback between new and old SDK."""
    target_model = model or settings.PRIMARY_AI_MODEL

    if not settings.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY not configured")

    try:
        if _USE_NEW_SDK and _genai_client:
            config_kwargs: Dict[str, Any] = {"temperature": temperature}
            if json_response:
                config_kwargs["response_mime_type"] = "application/json"
            if system_instruction:
                config_kwargs["system_instruction"] = system_instruction
            from google.genai import types as _gtypes
            response = _genai_client.models.generate_content(
                model=target_model,
                contents=prompt,
                config=_gtypes.GenerateContentConfig(**config_kwargs),
            )
            return response.text or ""
        else:
            model_instance = genai.GenerativeModel(  # type: ignore
                target_model,
                system_instruction=system_instruction or "You are an intelligent executive assistant AI.",
            )
            generation_config = genai.GenerationConfig(  # type: ignore
                temperature=temperature,
                response_mime_type="application/json" if json_response else "text/plain",
            )
            response = model_instance.generate_content(prompt, generation_config=generation_config)
            return response.text
    except Exception as e:
        logger.error(f"Gemini {target_model} error: {e}, trying fallback model")
        try:
            if _USE_NEW_SDK and _genai_client:
                from google.genai import types as _gtypes
                response = _genai_client.models.generate_content(
                    model=settings.FALLBACK_AI_MODEL,
                    contents=prompt,
                )
                return response.text or ""
            else:
                fallback = genai.GenerativeModel(settings.FALLBACK_AI_MODEL)  # type: ignore
                response = fallback.generate_content(prompt)
                return response.text
        except Exception as e2:
            logger.error(f"Gemini fallback error: {e2}")
            raise


async def call_openai(prompt: str, model: Optional[str] = None, json_response: bool = False) -> str:
    """Call OpenAI API as alternative to Gemini."""
    if not openai_client:
        raise ValueError("OpenAI API key not configured")
    target_model = model or settings.OPENAI_MODEL
    messages = [
        {"role": "system", "content": "You are an intelligent executive assistant AI."},
        {"role": "user", "content": prompt},
    ]
    response_format = {"type": "json_object"} if json_response else {"type": "text"}
    response = await openai_client.chat.completions.create(
        model=target_model,
        messages=messages,
        temperature=0.3,
        response_format=response_format,
    )
    return response.choices[0].message.content


async def summarize_email(subject: str, body: str, sender: str) -> Dict[str, Any]:
    """Generate one-line, detailed summary, and action items for an email."""
    prompt = f"""Analyze this email and return a JSON response.

From: {sender}
Subject: {subject}
Body: {body[:3000]}

Return JSON with:
{{
  "one_line": "One sentence summary",
  "detailed": "2-3 paragraph detailed summary",
  "action_items": ["action 1", "action 2"],
  "extracted_deadlines": ["deadline 1"],
  "meeting_request_detected": true/false,
  "sentiment": "positive|negative|neutral|urgent|frustrated"
}}"""
    try:
        result = await call_gemini(prompt, json_response=True)
        return json.loads(result)
    except Exception as e:
        logger.error(f"Email summarization error: {e}")
        return {
            "one_line": f"Email from {sender}: {subject}",
            "detailed": body[:200],
            "action_items": [],
            "extracted_deadlines": [],
            "meeting_request_detected": False,
            "sentiment": "neutral",
        }


async def calculate_priority_score(
    subject: str,
    sender: str,
    body_snippet: str,
    sender_interaction_count: int = 0,
    keywords: Optional[List[str]] = None,
) -> float:
    """Calculate email priority score 0-100."""
    prompt = f"""You are a priority scoring system for an executive's email.
    
Score this email from 0-100 based on:
- Sender importance (CEO/client/manager = high, newsletter = low)
- Urgency keywords (urgent, ASAP, deadline, critical, important = high)
- Meeting requests (check calendar, meet = high)  
- Response expected (question marks, "please reply" = higher)
- Interaction history: {sender_interaction_count} previous emails with sender

Email:
From: {sender}
Subject: {subject}
Snippet: {body_snippet[:500]}

Return JSON: {{"score": 85, "reason": "CEO email with deadline"}}"""
    
    try:
        result = await call_gemini(prompt, json_response=True)
        data = json.loads(result)
        score = float(data.get("score", 50))
        return max(0.0, min(100.0, score))
    except Exception as e:
        logger.error(f"Priority scoring error: {e}")
        return 50.0


async def generate_reply_suggestions(subject: str, body: str, sender: str) -> Dict[str, str]:
    """Generate formal, casual, and executive reply suggestions."""
    prompt = f"""Generate three reply options for this email.

From: {sender}
Subject: {subject}
Body: {body[:2000]}

Return JSON:
{{
  "formal": "Professional, formal reply...",
  "casual": "Friendly, casual reply...",
  "executive": "Brief, decisive executive reply (2-3 sentences max)"
}}"""
    try:
        result = await call_gemini(prompt, json_response=True)
        return json.loads(result)
    except Exception as e:
        logger.error(f"Reply generation error: {e}")
        return {"formal": "", "casual": "", "executive": ""}


async def extract_tasks_from_email(subject: str, body: str, sender: str) -> List[Dict]:
    """Extract actionable tasks from an email."""
    prompt = f"""Extract all actionable tasks from this email.

From: {sender}
Subject: {subject}
Body: {body[:2000]}

Return JSON array:
[
  {{
    "title": "Send the quarterly report",
    "deadline": "2024-01-15T17:00:00" or null,
    "priority": "high|medium|low",
    "description": "Additional context"
  }}
]
Return empty array [] if no tasks found."""
    try:
        result = await call_gemini(prompt, json_response=True)
        tasks = json.loads(result)
        return tasks if isinstance(tasks, list) else []
    except Exception as e:
        logger.error(f"Task extraction error: {e}")
        return []


async def generate_daily_briefing(
    emails: List[Dict],
    meetings: List[Dict],
    tasks: List[Dict],
    user_name: str,
) -> str:
    """Generate a morning daily briefing."""
    prompt = f"""Generate a professional morning briefing for {user_name}.

Today's Data:
Important Emails ({len(emails)}): {json.dumps(emails[:5], default=str)}
Today's Meetings ({len(meetings)}): {json.dumps(meetings, default=str)}
Pending Tasks ({len(tasks)}): {json.dumps(tasks[:10], default=str)}

Create a concise, actionable morning briefing in markdown format covering:
1. 📧 Key emails needing attention
2. 📅 Today's schedule  
3. ✅ Priority tasks
4. 💡 AI suggestions for the day

Keep it focused and executive-friendly."""
    return await call_gemini(prompt, temperature=0.4)


async def generate_weekly_report(
    meetings_attended: int,
    emails_received: int,
    emails_sent: int,
    tasks_completed: int,
    tasks_pending: int,
    avg_response_time_hours: float,
    top_contacts: List[str],
    user_name: str,
) -> str:
    """Generate a weekly intelligence report."""
    prompt = f"""Generate a comprehensive weekly intelligence report for {user_name}.

Week Summary:
- Meetings attended: {meetings_attended}
- Emails received: {emails_received}
- Emails sent: {emails_sent}
- Tasks completed: {tasks_completed}
- Tasks pending: {tasks_pending}
- Average email response time: {avg_response_time_hours:.1f} hours
- Top contacts this week: {', '.join(top_contacts[:5])}

Generate a detailed report in markdown with:
1. 📊 Productivity Score (0-100 with explanation)
2. 📈 Week Highlights
3. ⚠️ Missed Opportunities
4. 🎯 Next Week Recommendations
5. 📉 Areas for Improvement"""
    return await call_gemini(prompt, temperature=0.5)


async def classify_email_category(subject: str, body_snippet: str, sender: str) -> str:
    """Classify email into category."""
    prompt = f"""Classify this email into exactly one category.

From: {sender}
Subject: {subject}
Snippet: {body_snippet[:300]}

Categories:
- critical: Requires immediate action, urgent, emergency
- high_priority: Important, needs response today
- medium_priority: Needs response within 2-3 days
- low_priority: Informational, FYI emails
- promotions: Marketing, offers, newsletters
- spam: Unsolicited, irrelevant

Return JSON: {{"category": "high_priority", "confidence": 0.9}}"""
    try:
        result = await call_gemini(prompt, json_response=True)
        data = json.loads(result)
        return data.get("category", "medium_priority")
    except Exception as e:
        logger.error(f"Classification error: {e}")
        return "medium_priority"


async def detect_meeting_request(subject: str, body: str) -> Dict[str, Any]:
    """Detect if email contains a meeting request."""
    prompt = f"""Analyze if this email contains a meeting request.

Subject: {subject}
Body: {body[:1500]}

Return JSON:
{{
  "is_meeting_request": true/false,
  "proposed_times": ["tomorrow at 3 PM", "next Monday at 10 AM"],
  "duration_minutes": 60,
  "meeting_topic": "Q4 Planning Discussion",
  "attendees_mentioned": ["john@example.com"]
}}"""
    try:
        result = await call_gemini(prompt, json_response=True)
        return json.loads(result)
    except Exception:
        return {"is_meeting_request": False, "proposed_times": []}
