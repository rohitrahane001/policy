"""
AI Fraud Detection for claims.

Step 1 : Rule engine runs standard insurance fraud checks (always works, no key needed).
Step 2 : All claim data + policy data + documents + rule results are sent to Groq LLM,
         which returns a JSON verdict (risk score, red flags, recommendation ...).

If the Groq API key is not configured (or the call fails) the rule engine result is used.
"""
import json
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

from django.conf import settings
from django.utils import timezone

from .config import claim_config


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def ai_is_configured():
    key = (settings.GROQ_API_KEY or "").strip()
    return bool(key) and not key.startswith("PASTE_")


def _parse_date(value):
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _norm(s):
    return "".join(ch for ch in str(s or "").upper() if ch.isalnum())


def _extract_text(doc):
    """Read text from .txt / .pdf uploads so the AI can look inside them."""
    name = doc.file.name.lower()
    try:
        if name.endswith(".txt"):
            with doc.file.open("rb") as fh:
                return fh.read(3000).decode("utf-8", "ignore")
        if name.endswith(".pdf"):
            try:
                from pypdf import PdfReader
            except ImportError:
                return ""
            with doc.file.open("rb") as fh:
                reader = PdfReader(fh)
                text = "\n".join((p.extract_text() or "") for p in reader.pages[:3])
                return text[:3000]
    except Exception:
        return ""
    return ""


# ---------------------------------------------------------------------
# Step 1 : Rule engine
# ---------------------------------------------------------------------
def rule_checks(claim):
    from .models import Claim, ClaimDocument

    checks = []

    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})

    policy = claim.policy
    plan = policy.plan
    cat = plan.category
    filed_on = timezone.localdate(claim.created_at) if claim.created_at else timezone.localdate()
    d = claim.details or {}
    reason = claim.reason.lower()

    # 1. Incident inside policy period
    if policy.start_date and policy.end_date and policy.start_date <= claim.incident_date <= policy.end_date:
        add("Incident within policy period", "pass",
            f"Policy valid {policy.start_date:%d-%m-%Y} to {policy.end_date:%d-%m-%Y}.")
    else:
        add("Incident within policy period", "fail",
            "Incident date is OUTSIDE the policy cover period (possible pre-existing loss).")

    # 2. Early claim / waiting period
    if policy.start_date:
        days = (claim.incident_date - policy.start_date).days
        if 0 <= days < 30:
            add("Early claim (waiting period)", "warn",
                f"Incident happened only {days} day(s) after the policy started.")
        elif days >= 30:
            add("Early claim (waiting period)", "pass", f"Incident {days} days after policy start.")

    # 3. Claim amount vs sum insured
    ratio = float(claim.claim_amount) / float(plan.sum_insured) * 100 if plan.sum_insured else 0
    if ratio > 100:
        add("Claim amount vs Sum Insured", "fail", f"Claim is {ratio:.0f}% of sum insured.")
    elif ratio >= 75:
        add("Claim amount vs Sum Insured", "warn", f"Claim is {ratio:.0f}% of sum insured (very high).")
    else:
        add("Claim amount vs Sum Insured", "pass", f"Claim is {ratio:.0f}% of sum insured.")

    # 4. Late reporting
    delay = (filed_on - claim.incident_date).days
    if delay > 30:
        add("Delay in intimation", "warn", f"Claim reported {delay} days after the incident.")
    else:
        add("Delay in intimation", "pass", f"Claim reported {delay} day(s) after the incident.")

    # 5. Claim frequency of customer
    one_year_ago = timezone.now() - timedelta(days=365)
    previous = Claim.objects.filter(customer=claim.customer, created_at__gte=one_year_ago).exclude(pk=claim.pk)
    rejected = previous.filter(status="rejected").count()
    if previous.count() >= 2 or rejected:
        add("Customer claim history", "warn",
            f"{previous.count()} other claim(s) in last 12 months, {rejected} rejected earlier.")
    else:
        add("Customer claim history", "pass", f"{previous.count()} other claim(s) in last 12 months.")

    # 6. Mandatory documents
    uploaded = set(claim.documents.values_list("doc_type", flat=True))
    missing = [doc["label"] for doc in claim_config(cat)["documents"]
               if doc["required"] and doc["label"] not in uploaded]
    if missing:
        add("Mandatory documents", "fail", "Missing: " + ", ".join(missing))
    else:
        add("Mandatory documents", "pass", f"{claim.documents.count()} document(s) uploaded.")

    # 7. Same document re-used in another claim (same name + same size)
    dup = 0
    for doc in claim.documents.all():
        if ClaimDocument.objects.exclude(claim=claim).filter(original_name=doc.original_name, size=doc.size).exists():
            dup += 1
    if dup:
        add("Duplicate documents", "fail", f"{dup} document(s) identical to files used in other claims.")
    else:
        add("Duplicate documents", "pass", "No re-used documents found.")

    # 8. Description quality
    if len(claim.description.strip()) < 40:
        add("Incident description", "warn", "Description is very short / vague.")
    else:
        add("Incident description", "pass", "Description is reasonably detailed.")

    # 9. Round figure amount
    if claim.claim_amount >= 50000 and claim.claim_amount % 10000 == 0:
        add("Round figure amount", "warn", "Claimed amount is an exact round figure (not bill based).")

    # 10. Category specific checks
    if cat == "health":
        adm, dis = _parse_date(d.get("admission_date")), _parse_date(d.get("discharge_date"))
        if adm and dis and dis < adm:
            add("Hospital dates", "fail", "Discharge date is before admission date.")
        elif adm and abs((adm - claim.incident_date).days) > 7:
            add("Hospital dates", "warn", "Admission date does not match the incident date.")
        elif adm and dis:
            add("Hospital dates", "pass", f"Hospital stay of {(dis - adm).days} day(s).")
    elif cat == "motor":
        applied_no = _norm(policy.details.get("vehicle_number"))
        claimed_no = _norm(d.get("vehicle_number"))
        if applied_no and claimed_no and applied_no != claimed_no:
            add("Vehicle number match", "fail",
                f"Vehicle in claim ({d.get('vehicle_number')}) is not the insured vehicle "
                f"({policy.details.get('vehicle_number')}).")
        elif applied_no:
            add("Vehicle number match", "pass", "Vehicle number matches the policy.")
        if "theft" in reason and not d.get("fir_number"):
            add("FIR for theft", "fail", "Vehicle theft claimed without FIR number.")
    elif cat == "home":
        if ("burglary" in reason or "fire" in reason) and not d.get("fir_number"):
            add("Police / Fire report", "warn", "No FIR / Fire Brigade report number given.")
    elif cat == "travel":
        ts, te = _parse_date(policy.details.get("travel_start")), _parse_date(policy.details.get("travel_end"))
        if ts and te and not (ts <= claim.incident_date <= te) and "cancellation" not in reason:
            add("Within travel dates", "fail", "Incident date is outside the declared travel dates.")
        elif ts and te:
            add("Within travel dates", "pass", "Incident is within declared travel dates.")
    elif cat == "life":
        if "maturity" in reason and policy.end_date and policy.end_date > timezone.localdate():
            add("Maturity date", "fail", f"Policy matures only on {policy.end_date:%d-%m-%Y}.")
        if "death" in reason and policy.start_date and (claim.incident_date - policy.start_date).days < 365:
            add("Early death claim", "warn", "Death within first year of policy - needs investigation.")

    return checks


def rule_score(checks):
    score = 5
    for c in checks:
        if c["status"] == "fail":
            score += 25
        elif c["status"] == "warn":
            score += 10
    return min(score, 100)


def level_for(score):
    if score >= 65:
        return "High"
    if score >= 35:
        return "Medium"
    return "Low"


def recommendation_for(score):
    if score >= 65:
        return "Reject"
    if score >= 35:
        return "Investigate"
    return "Approve"


# ---------------------------------------------------------------------
# Step 2 : Groq LLM
# ---------------------------------------------------------------------
SYSTEM_PROMPT = (
    "You are a senior insurance claims fraud investigator at an Indian insurance company. "
    "You carefully examine claim details, policy details, customer history and uploaded documents, "
    "then give an honest, evidence based fraud assessment. Respond ONLY with a valid JSON object."
)


def build_case_file(claim, checks):
    policy, plan, user = claim.policy, claim.policy.plan, claim.customer
    history = [
        {"claim_no": c.claim_number, "reason": c.reason, "amount": float(c.claim_amount),
         "status": c.status, "filed_on": str(timezone.localdate(c.created_at))}
        for c in user.claims.exclude(pk=claim.pk)[:10]
    ]
    docs = []
    for doc in claim.documents.all():
        item = {"document_type": doc.doc_type, "file_name": doc.original_name,
                "size_kb": round(doc.size / 1024, 1)}
        text = _extract_text(doc)
        if text.strip():
            item["text_inside_document"] = text.strip()
        docs.append(item)

    return {
        "today": str(timezone.localdate()),
        "policy": {
            "policy_number": policy.policy_number,
            "plan": plan.name,
            "category": plan.get_category_display(),
            "sum_insured": float(plan.sum_insured),
            "premium": float(plan.premium),
            "start_date": str(policy.start_date),
            "end_date": str(policy.end_date),
            "details_declared_at_application": policy.details,
        },
        "policy_holder": {
            "name": policy.full_name,
            "date_of_birth": str(policy.dob),
            "gender": policy.gender,
            "occupation": policy.occupation,
            "annual_income": float(policy.annual_income),
            "nominee": f"{policy.nominee_name} ({policy.nominee_relation})",
        },
        "claim": {
            "claim_number": claim.claim_number,
            "reason": claim.reason,
            "incident_date": str(claim.incident_date),
            "incident_place": claim.incident_place,
            "claim_amount": float(claim.claim_amount),
            "description": claim.description,
            "filed_on": str(timezone.localdate(claim.created_at)),
            "extra_details": claim.details,
        },
        "uploaded_documents": docs,
        "previous_claims_of_customer": history,
        "automatic_rule_checks": checks,
    }


def call_groq(case_file):
    user_prompt = (
        "Analyse this insurance claim for fraud. Case file (JSON):\n"
        + json.dumps(case_file, indent=2, default=str)
        + "\n\nReturn ONLY a JSON object with exactly these keys:\n"
        '{\n'
        '  "risk_score": integer 0-100 (0 = clearly genuine, 100 = clearly fraudulent),\n'
        '  "risk_level": "Low" | "Medium" | "High",\n'
        '  "recommendation": "Approve" | "Investigate" | "Reject",\n'
        '  "summary": "4-6 sentence professional assessment",\n'
        '  "red_flags": ["..."],\n'
        '  "positive_points": ["..."],\n'
        '  "document_observations": ["..."],\n'
        '  "questions_for_customer": ["..."],\n'
        '  "suggested_payout": number in INR that looks justified (0 if reject)\n'
        '}'
    )
    models = [settings.GROQ_MODEL] + [m for m in getattr(settings, "GROQ_FALLBACK_MODELS", [])
                                      if m != settings.GROQ_MODEL]
    last_error = None
    for model in models:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        req = urllib.request.Request(
            settings.GROQ_API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {settings.GROQ_API_KEY.strip()}",
                "Content-Type": "application/json",
                "User-Agent": "ClaimGuard/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return json.loads(data["choices"][0]["message"]["content"]), model
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):  # model retired / not available -> try next one
                last_error = e
                continue
            raise
    raise last_error


def _as_list(v):
    if isinstance(v, list):
        return [str(x) for x in v if str(x).strip()]
    if v:
        return [str(v)]
    return []


# ---------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------
def run_ai_check(claim):
    checks = rule_checks(claim)
    base = rule_score(checks)
    flags = [f"{c['check']}: {c['detail']}" for c in checks if c["status"] != "pass"]

    report = {
        "source": "Rule Engine",
        "model": "",
        "risk_score": base,
        "risk_level": level_for(base),
        "recommendation": recommendation_for(base),
        "summary": "Automatic rule based screening of the claim. "
                   + (f"{len(flags)} issue(s) found that need attention." if flags else "No major issues found."),
        "red_flags": flags,
        "positive_points": [f"{c['check']}: {c['detail']}" for c in checks if c["status"] == "pass"][:5],
        "document_observations": [],
        "questions_for_customer": [],
        "suggested_payout": float(claim.claim_amount) if base < 35 else 0,
        "rule_checks": checks,
        "rule_score": base,
        "error": "",
    }

    if not ai_is_configured():
        report["error"] = "Groq API key not configured - showing rule engine result only. " \
                          "Add your key in claimguard/settings.py (GROQ_API_KEY)."
    else:
        try:
            ai, used_model = call_groq(build_case_file(claim, checks))
            score = int(float(ai.get("risk_score", base)))
            score = max(0, min(100, score))
            report.update({
                "source": "Groq AI",
                "model": used_model,
                "risk_score": score,
                "risk_level": ai.get("risk_level") if ai.get("risk_level") in ("Low", "Medium", "High") else level_for(score),
                "recommendation": ai.get("recommendation") if ai.get("recommendation") in ("Approve", "Investigate", "Reject") else recommendation_for(score),
                "summary": str(ai.get("summary") or report["summary"]),
                "red_flags": _as_list(ai.get("red_flags")),
                "positive_points": _as_list(ai.get("positive_points")),
                "document_observations": _as_list(ai.get("document_observations")),
                "questions_for_customer": _as_list(ai.get("questions_for_customer")),
            })
            try:
                report["suggested_payout"] = float(ai.get("suggested_payout", report["suggested_payout"]))
            except (TypeError, ValueError):
                pass
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:300]
            report["error"] = f"Groq API error {e.code}: {body} - showing rule engine result."
        except Exception as e:  # network / JSON issues
            report["error"] = f"Could not reach Groq AI ({e.__class__.__name__}: {e}) - showing rule engine result."

    claim.ai_report = report
    claim.ai_risk_score = report["risk_score"]
    claim.ai_recommendation = report["recommendation"]
    claim.ai_checked_at = timezone.now()
    if claim.status == "submitted":
        claim.status = "under_review"
    claim.save()
    return report
