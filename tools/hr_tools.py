"""Mock HR tools for the cicd_hr_agent. All data is in-module and deterministic."""
from datetime import date, timedelta

from ibm_watsonx_orchestrate.agent_builder.tools import tool

# employee_id -> (name, PTO days, sick days)
_EMPLOYEES = {
    "E1001": {"name": "Alex Morgan", "pto_days": 12.0, "sick_days": 5.0},
    "E1002": {"name": "Priya Shah", "pto_days": 8.5, "sick_days": 4.0},
    "E1003": {"name": "Jordan Lee", "pto_days": 1.5, "sick_days": 6.0},
    "E1004": {"name": "Sam Rivera", "pto_days": 15.0, "sick_days": 3.0},
    "E1005": {"name": "Dana Kim", "pto_days": 20.0, "sick_days": 7.0},
}

_POLICIES = {
    "holidays": (
        "The company observes 6 paid holidays in 2027: New Year's Day (January 1), "
        "Memorial Day (May 31), Independence Day (July 4), Labor Day (September 6), "
        "Thanksgiving Day (November 25) and Christmas Day (December 25)."
    ),
    "pto": (
        "Full-time employees accrue PTO in days. Requests must be submitted at least "
        "5 business days in advance and cannot exceed the employee's PTO balance. "
        "Only weekdays (Monday to Friday) count against the balance. Up to 5 unused "
        "PTO days carry over into the next year."
    ),
    "sick_leave": (
        "Employees receive up to 7 paid sick days per year. A doctor's note is required "
        "for absences of more than 3 consecutive days. Sick days do not use PTO balance."
    ),
    "remote_work": (
        "Employees may work remotely up to 3 days per week with manager approval. "
        "Core collaboration hours are 10:00 to 15:00 local time."
    ),
    "parental_leave": (
        "Primary caregivers receive 16 weeks of paid parental leave and secondary "
        "caregivers receive 6 weeks. Leave must be taken within 12 months of the "
        "birth or adoption."
    ),
}

_TOPIC_ALIASES = {
    "holiday": "holidays", "company holidays": "holidays", "company_holidays": "holidays",
    "pto policy": "pto", "pto_policy": "pto", "vacation": "pto", "time off": "pto",
    "sick": "sick_leave", "sick leave": "sick_leave", "sick days": "sick_leave",
    "remote": "remote_work", "remote work": "remote_work", "work from home": "remote_work",
    "parental": "parental_leave", "parental leave": "parental_leave",
    "maternity": "parental_leave", "paternity": "parental_leave",
}


def _pto_days(start: date, end: date, half_day: bool = False) -> float:
    """PTO days a request uses: the weekdays from start to end, inclusive, or 0.5 for a half day."""
    if half_day:
        return 0.5 if start.weekday() < 5 else 0.0
    return float(sum(1 for i in range((end - start).days + 1) if (start + timedelta(days=i)).weekday() < 5))


@tool
def cicd_get_pto_balance(employee_id: str) -> dict:
    """Get an employee's current paid time off (PTO) balance and sick-day balance.

    Args:
        employee_id: The employee ID, for example "E1001".

    Returns:
        A dictionary with employee_id, name, pto_days_remaining and sick_days_remaining.
        If the employee is unknown, a dictionary with an "error" message.
    """
    emp = _EMPLOYEES.get(employee_id.strip().upper())
    if not emp:
        return {"error": f"Employee {employee_id} was not found."}
    return {
        "employee_id": employee_id.strip().upper(),
        "name": emp["name"],
        "pto_days_remaining": emp["pto_days"],
        "sick_days_remaining": emp["sick_days"],
    }


@tool
def cicd_request_time_off(employee_id: str, start_date: str, end_date: str, half_day: bool = False) -> dict:
    """Request paid time off (PTO) for an employee. Validates the dates and the PTO balance.
    Requested days are the weekdays (Monday to Friday) between start_date and end_date, inclusive.
    A half day uses 0.5 PTO days.

    Args:
        employee_id: The employee ID, for example "E1001".
        start_date: First day off, in YYYY-MM-DD format.
        end_date: Last day off, in YYYY-MM-DD format. Use the same value as start_date for a single day.
        half_day: True only when the employee asks for a half day; start_date and end_date must then be the same day.

    Returns:
        A dictionary with status "approved" (with request_id, days_requested and
        pto_days_remaining after the request) or status "rejected" with a reason
        (and days_requested and pto_days_available when the balance is insufficient).
    """
    emp_id = employee_id.strip().upper()
    emp = _EMPLOYEES.get(emp_id)
    if not emp:
        return {"status": "rejected", "reason": f"Employee {employee_id} was not found."}
    try:
        start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    except ValueError:
        return {"status": "rejected", "reason": "Dates must be in YYYY-MM-DD format."}
    if end < start:
        return {"status": "rejected", "reason": "end_date is before start_date."}
    if half_day and start != end:
        return {"status": "rejected", "reason": "A half day must start and end on the same date."}
    days = _pto_days(start, end, half_day)
    if days == 0:
        return {"status": "rejected", "reason": "The selected dates contain no weekdays."}
    if days > emp["pto_days"]:
        return {
            "status": "rejected",
            "reason": "Insufficient PTO balance.",
            "days_requested": days,
            "pto_days_available": emp["pto_days"],
            "shortfall_days": days - emp["pto_days"],
        }
    return {
        "status": "approved",
        "request_id": f"PTO-{emp_id}-{start.strftime('%Y%m%d')}" + ("-H" if half_day else ""),
        "employee_id": emp_id,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "days_requested": days,
        "pto_days_remaining": emp["pto_days"] - days,
    }


@tool
def cicd_lookup_hr_policy(topic: str) -> dict:
    """Look up the company HR policy on a topic.

    Args:
        topic: One of "holidays", "pto", "sick_leave", "remote_work" or "parental_leave".

    Returns:
        A dictionary with the topic and the policy text. If the topic is unknown, an
        "error" message and the list of available topics.
    """
    key = topic.strip().lower()
    key = _TOPIC_ALIASES.get(key, key)
    if key not in _POLICIES:
        return {"error": f"No policy found for '{topic}'.", "available_topics": sorted(_POLICIES)}
    return {"topic": key, "policy": _POLICIES[key]}
