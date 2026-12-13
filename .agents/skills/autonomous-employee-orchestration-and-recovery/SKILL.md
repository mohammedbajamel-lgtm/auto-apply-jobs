---
name: autonomous-employee-orchestration-and-recovery
description: Operate the persistent Recruitment Manager daemon with priority queues, quota-aware scheduling, structured local memory, crash recovery, blocker classification, and systemd unattended execution.
---

# autonomous-employee-orchestration-and-recovery

## Covered Mandatory Capabilities
- 36. Persistent task planning
- 37. Priority-based scheduling
- 40. Intelligent blocker classification
- 42. Provider quota management
- 43. Context and token optimization
- 44. Crash recovery
- 47. Autonomous background execution
- 48. Operational performance auditing

## Purpose
Keep genuine recruitment work moving continuously across desktop closures and restarts while minimizing token/RAM usage and escalating only true applicant-only blockers.

## Input Requirements
- `employee_tasks`, `employee_state`, `recovery_knowledge`, systemd user timer/service

## Execution Instructions
1. On startup, recover any stale `in_progress` tasks from crashed PIDs back to `queued` and record a crash-recovery event.
2. Allocate top priority to ready applications, followed by document preparation/QA, Gmail monitoring, and new job discovery when queue < target.
3. Update `employee_state` heartbeat, real state, employer, job title, and `productive_work_active` flag from actual DB transactions.
4. Classify every error into `technical_transient`, `technical_permanent`, `quota_limit`, or `applicant_only_gate`; auto-heal technical errors and isolate blocked jobs.
5. Use structured SQLAlchemy queries rather than reloading raw chat histories.

## Available Tools
`recruitment_manager.worker`, `recruitment_manager.recovery`, `systemd --user`, `psutil`

## Expected Output
Continuous healthy worker heartbeats, completed priority tasks, real `employee_activity_log` entries, and `system_health_snapshots`.

## Security Boundaries
Operate exclusively on Antigravity Account 2; zero unauthorized external API spend.

## Failure Handling
Bounded retry limit (`max_retries=3`) with exponential backoff; never loop infinitely on a broken task.

## Recovery Procedures
Systemd `Restart=on-failure` + startup lease recovery + `recovery_knowledge` lookup.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_worker_crash_recovery_and_blocker_classification` verifies stale lease recovery and error classification.

## Production Evidence Requirements
Active `systemctl --user` worker timer/service logs and real timestamped heartbeats in `employee_state`.
