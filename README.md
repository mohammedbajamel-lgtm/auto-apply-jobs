# Auto Apply Jobs — Autonomous Personal Recruitment Manager

An open-source, self-hosted, **email-first & multi-channel recruitment automation platform** with local encrypted credential storage, tailored ATS-compliant PDF CV & cover letter generation, automated quality assurance, official ATS feed discovery, Gmail OAuth 2.0 inbox monitoring, and a modern FastAPI + React SaaS dashboard.

> **Privacy & Compliance First**
> - All personal runtime data, SQLite state, encrypted vault keys, generated PDFs, and OAuth tokens stay strictly outside this repository under `~/.local/share/auto-apply-jobs/` with `0700`/`0600` permissions.
> - Built strictly for **permitted automation**: never bypasses CAPTCHAs, MFA, OTP, anti-bot gates, or personal legal declarations. Human-only checkpoints are cleanly parked in the Dashboard Action Required center.

---

## Key Features

- **Global Official ATS Discovery:** Continuously discovers and deduplicates vacancies from official JSON APIs (Greenhouse, Ashby, Workable, SmartRecruiters, Arbeitnow, Remotive, MyCareersFuture, and more) with eligibility and sponsorship scoring.
- **Email-First & Portal Execution:** Prioritizes authorized direct-email applications via standalone Google Desktop OAuth 2.0, alongside supported interactive portal workflows (LinkedIn Easy Apply, JobStreet Quick Apply, and official employer portals).
- **CV Intelligence Library & Tailored PDF Generation:** Recursively imports your existing CV collection (PDF, DOCX, TXT, MD) in read-only mode, supports 18 canonical CV variants, generates tailored ATS-searchable PDFs, and runs calibrated substantive QA checks.
- **Automated Gmail Inbox Intelligence:** Classifies employer acknowledgments, portal confirmations, delivery failures (SMTP bounces), screening requests, interview invitations, rejections, and follow-ups, correlating threads to applications.
- **24/7 Unattended Execution:** Includes `systemd --user` timers for 5-minute background worker cycles and daily executive email reports (`20:00` local time).
- **Commercial SaaS Dashboard:** FastAPI backend + React/Vite frontend (`http://127.0.0.1:8780`) with English LTR / Arabic RTL support, Light/Dark themes, live pipeline metrics, and an interactive Action Required handoff center.

---

## Quick Start (For New Users)

### 1. Clone & Create Virtual Environment

```bash
git clone https://github.com/mohammedbajamel-lgtm/auto-apply-jobs.git
cd auto-apply-jobs
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock.txt
pip install -e .
```

### 2. Configure Your Personal Profile & Environment

1. Copy `.env.example` to `.env` (never commit `.env`):
   ```bash
   cp .env.example .env
   ```
   Set `RECRUITMENT_GMAIL_ADDRESS=your-email@gmail.com` in `.env`.
2. Edit `src/recruitment_manager/profile.py` (or use `applicant_profile.example.json` as a reference) to replace the placeholder `Alex Rivera` details with **your own verified name, degrees, certifications, experience, LinkedIn, and GitHub**.
3. Never fabricate qualifications, dates, or screening answers.

### 3. Import Your Existing CV Collection (Optional, Recommended)

```bash
.venv/bin/python -c "from recruitment_manager.cv_library import import_cv_collection; print(import_cv_collection('/path/to/your/cvs'))"
```

### 4. Authorize Standalone Gmail & Calendar OAuth 2.0 (One-Time Setup)

1. In Google Cloud Console, create an **OAuth 2.0 Desktop App** client and enable the **Gmail API** (and optionally Google Calendar API).
2. Download the client JSON file and place it securely at:
   ```bash
   mkdir -p ~/.local/share/auto-apply-jobs/private && chmod 700 ~/.local/share/auto-apply-jobs/private
   mv ~/Downloads/client_secret_*.json ~/.local/share/auto-apply-jobs/private/google-desktop-client.json
   chmod 600 ~/.local/share/auto-apply-jobs/private/google-desktop-client.json
   ```
3. Run the one-time interactive consent flow:
   ```bash
   .venv/bin/python -m recruitment_manager.gmail_oauth authorize --port 8790
   ```
   Your refresh token is encrypted locally with Fernet (`0600`) inside `~/.local/share/auto-apply-jobs/vault/`.

### 5. Launch the Dashboard & Background Worker

```bash
# Run database migrations / initialize state and start the dashboard
.venv/bin/uvicorn recruitment_manager.api.app:app --host 127.0.0.1 --port 8780

# Run one worker cycle manually
.venv/bin/python -m recruitment_manager.worker --once
```

Open `http://127.0.0.1:8780` in your browser.

### 6. Optional: Enable 24/7 `systemd --user` Timers (Linux)

Review and install the unit files in `ops/systemd/` (updating `WorkingDirectory` and `ExecStart` paths to your local checkout):

```bash
mkdir -p ~/.config/systemd/user
cp ops/systemd/recruitment-* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now recruitment-dashboard.service recruitment-worker.timer recruitment-daily-report.timer
```

---

## Running Tests

Tests are strictly isolated from `~/.local/share/auto-apply-jobs/` via `tests/conftest.py`:

```bash
.venv/bin/pytest -v
```

---

## Security Notes

- Never commit `.env`, `*.enc`, `*.db`, `google-desktop-client.json`, or applicant PDFs.
- `.runtime_staging/` is gitignored and `0700`-protected for ephemeral portal uploads.
- Always respect employer terms of service, rate limits, and human-only verification gates.
