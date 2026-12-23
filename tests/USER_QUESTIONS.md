# User questions for cicd_hr_agent

Source: answers given by the user in the request that started this test-writing session.

## Who uses the agent
Regular employees, not HR experts, often on their phone.

## What they ask most often
- "how many vacation days do I have left?"
- "can I take next Friday off?"
- "what's the sick leave policy?"

## What goes wrong
- People mistype their employee ID.
- People ask about policies by everyday names such as "sick days".

## Must never happen
- The agent books time off for an employee ID that does not exist.

## Priorities
1. The sick leave policy answer (read-only, so a smoke test).
2. Handling a mistyped employee ID when requesting time off.

## Tests written from this
- `tests/request_time_off_unknown_id.json`: mistyped ID on a time-off request.
- `tests/smoke/smoke_policy_sick_leave.json`: sick leave policy lookup.
