# ClaimGuard Insurance
### AI Claim Insurance Processing & Fraud Detection (Django)

## How to run

```bash
pip install -r requirements.txt
python manage.py migrate        # creates DB + sample plans + adjuster account
python manage.py runserver
```
Open http://127.0.0.1:8000/

## Logins

| Role | URL | Username | Password |
|---|---|---|---|
| Customer | /login/ | create via **/register/** | your own |
| Claims Adjuster (staff) | /adjuster/login/ | `adjuster` | `adjuster123` |
| Django Admin | /admin/ | `adjuster` | `adjuster123` |

To add more adjusters: Django Admin → Users → add user → then Profiles → set role = *Claims Adjuster*.

## Groq API key (AI fraud check)

Open `claimguard/settings.py` and replace:

```python
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "PASTE_YOUR_GROQ_API_KEY_HERE")
```

Without a key the project still works. The AI check then uses only the built-in rule engine.

## Flow

**Customer**
1. Register → Login
2. Buy Insurance → choose plan (Health / Motor / Life / Home / Travel)
3. Fill proposal form + plan-specific details + upload documents (Aadhaar, PAN, RC, etc.)
4. Wait for approval → policy certificate is issued
5. File a Claim on an active policy → reason (depends on policy type) + extra details + claim documents
6. Track claim status

**Claims Adjuster**
1. Policy Applications → review details & documents → Approve (issues policy no.) / Reject
2. Claims Register → open claim → **Run AI Fraud Check**
3. AI report: risk score (0-100), risk level, recommendation, red flags, document observations,
   questions for customer, suggested payout + 10+ automatic rule checks
4. Approve (with settlement amount) or Reject (with remarks)

## Fraud checks done by the rule engine
- Incident outside policy period
- Early claim (within 30 days of policy start)
- Claim amount vs sum insured
- Late intimation (> 30 days)
- Frequent / previously rejected claims
- Missing mandatory documents
- Same document re-used in another claim
- Vague description, round-figure amount
- Category checks: hospital dates (health), vehicle number mismatch / theft without FIR (motor),
  travel dates (travel), maturity / early death claim (life), FIR for burglary/fire (home)

All of the above + claim, policy, customer history and text from PDF/TXT documents is sent to the Groq LLM
(`llama-3.3-70b-versatile`), which returns the final JSON verdict.

## Project structure
```
claimguard/        settings, urls
core/
  config.py        plan-wise application & claim fields, reasons, documents
  models.py        Profile, InsurancePlan, PolicyApplication, Claim, documents
  ai.py            rule engine + Groq AI fraud detection
  views.py         customer + adjuster views
  tests.py         full end-to-end flow test (python manage.py test core)
templates/         HTML pages
static/            css/style.css, js/main.js
```
