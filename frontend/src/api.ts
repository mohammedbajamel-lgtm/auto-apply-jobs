export async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`HTTP ${res.status} loading ${url}`);
  }
  return res.json() as Promise<T>;
}

export async function postJson<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export interface EmployeeActivityItem {
  id: number;
  state: string;
  action: string;
  employer: string | null;
  job_title: string | null;
  outcome: string;
  productive_work: boolean;
  evidence: Record<string, unknown> | null;
  timestamp: string | null;
}

export interface EmployeeLiveData {
  employee_name: string;
  status: string;
  current_task: string;
  current_employer: string | null;
  current_job_title: string | null;
  current_stage: string | null;
  last_successful_action: string | null;
  last_successful_at: string | null;
  last_verified_submission: string | null;
  last_verified_submission_at: string | null;
  todays_completed_applications: number;
  staged_ready_applications: number;
  daily_target: number;
  queue_size: number;
  current_blocker: string | null;
  next_scheduled_action: string | null;
  next_scheduled_at: string | null;
  last_heartbeat_at: string | null;
  worker_pid: number | null;
  timer_active: boolean;
  productive_work_active: boolean;
  ai_quota_status: string;
  ai_quota_remaining_pct: number;
  background_healthy: boolean;
  paused: boolean;
  activity_history: EmployeeActivityItem[];
  tasks: Array<{
    id: number;
    task_type: string;
    title: string;
    priority: number;
    status: string;
    retry_count: number;
    error_category: string | null;
    created_at: string | null;
  }>;
}
