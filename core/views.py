from datetime import datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .ai import ai_is_configured, run_ai_check
from .config import ALLOWED_EXTENSIONS, MAX_FILE_MB, apply_config, claim_config
from .forms import ApplicationForm, ClaimForm, CustomerRegisterForm
from .models import (ApplicationDocument, Claim, ClaimDocument, InsurancePlan,
                     PolicyApplication, Profile)


# ---------------------------------------------------------------------
# Role helpers
# ---------------------------------------------------------------------
def get_role(user):
    if not user.is_authenticated:
        return None
    profile = getattr(user, "profile", None)
    if profile:
        return profile.role
    return Profile.ROLE_ADJUSTER if user.is_superuser else Profile.ROLE_CUSTOMER


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                messages.info(request, "Please login to continue.")
                return redirect("adjuster_login" if role == Profile.ROLE_ADJUSTER else "customer_login")
            if get_role(request.user) != role:
                messages.error(request, "You are not authorised to view that page.")
                return redirect("home")
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


customer_required = role_required(Profile.ROLE_CUSTOMER)
adjuster_required = role_required(Profile.ROLE_ADJUSTER)


# ---------------------------------------------------------------------
# Dynamic field / file helpers
# ---------------------------------------------------------------------
def bind_fields(fields, data=None):
    bound = []
    for f in fields:
        item = dict(f)
        item["value"] = data.get("d_" + f["name"], "") if data else ""
        bound.append(item)
    return bound


def collect_fields(fields, data):
    values, errors = {}, []
    for f in fields:
        v = data.get("d_" + f["name"], "").strip()
        if f["required"] and not v:
            errors.append(f"'{f['label']}' is required.")
        if v and f["type"] == "select" and v not in f["options"]:
            errors.append(f"Invalid choice for '{f['label']}'.")
        if v and f["type"] == "date":
            try:
                datetime.strptime(v, "%Y-%m-%d")
            except ValueError:
                errors.append(f"'{f['label']}' must be a valid date.")
        if v and f["type"] == "number":
            try:
                Decimal(v)
            except InvalidOperation:
                errors.append(f"'{f['label']}' must be a number.")
        values[f["name"]] = v
    return values, errors


def collect_files(docs, files):
    out, errors = [], []
    slots = [(f"doc_{i}", d["label"], d["required"]) for i, d in enumerate(docs)]
    slots.append(("doc_other", "Other Supporting Document", False))
    for key, label, required in slots:
        flist = files.getlist(key)
        if required and not flist:
            errors.append(f"Please upload: {label}")
        for f in flist:
            ext = f.name.rsplit(".", 1)[-1].lower() if "." in f.name else ""
            if ext not in ALLOWED_EXTENSIONS:
                errors.append(f"{f.name}: file type .{ext} is not allowed.")
            elif f.size > MAX_FILE_MB * 1024 * 1024:
                errors.append(f"{f.name}: file is larger than {MAX_FILE_MB} MB.")
            else:
                out.append((label, f))
    return out, errors


# ---------------------------------------------------------------------
# Public pages & authentication
# ---------------------------------------------------------------------
def home(request):
    plans = InsurancePlan.objects.filter(is_active=True)
    return render(request, "home.html", {"plans": plans})


def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = CustomerRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f"Welcome {user.first_name}! Your account has been created successfully.")
        return redirect("customer_dashboard")
    return render(request, "auth/register.html", {"form": form})


def _login(request, role, template, dashboard):
    if request.user.is_authenticated and get_role(request.user) == role:
        return redirect(dashboard)
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        if get_role(user) != role:
            other = "Claims Adjuster" if role == Profile.ROLE_CUSTOMER else "Customer"
            messages.error(request, f"This is a {other} account. Please use the correct login page.")
        else:
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_full_name() or user.username}.")
            return redirect(request.GET.get("next") or dashboard)
    return render(request, template, {"form": form})


def customer_login(request):
    return _login(request, Profile.ROLE_CUSTOMER, "auth/customer_login.html", "customer_dashboard")


def adjuster_login(request):
    return _login(request, Profile.ROLE_ADJUSTER, "auth/adjuster_login.html", "adjuster_dashboard")


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out successfully.")
    return redirect("home")


# ---------------------------------------------------------------------
# Customer
# ---------------------------------------------------------------------
@customer_required
def customer_dashboard(request):
    apps = request.user.applications.select_related("plan")
    policies = [a for a in apps if a.status == "approved"]
    return render(request, "customer/dashboard.html", {
        "policies": policies,
        "applications": apps,
        "claims": request.user.claims.select_related("policy__plan"),
    })


@customer_required
def plans(request):
    qs = InsurancePlan.objects.filter(is_active=True)
    cat = request.GET.get("category", "")
    if cat:
        qs = qs.filter(category=cat)
    return render(request, "customer/plans.html", {
        "plans": qs, "categories": InsurancePlan.CATEGORY_CHOICES, "current": cat,
    })


@customer_required
def plan_apply(request, plan_id):
    plan = get_object_or_404(InsurancePlan, pk=plan_id, is_active=True)
    existing = PolicyApplication.objects.filter(customer=request.user, plan=plan,
                                                status__in=["pending", "approved"]).first()
    if existing and (existing.status == "pending" or existing.is_active):
        messages.info(request, "You already have an application / active policy for this plan.")
        return redirect("application_detail", existing.pk)

    cfg = apply_config(plan.category)
    profile = getattr(request.user, "profile", None)
    errors = []
    if request.method == "POST":
        form = ApplicationForm(request.POST)
        details, errors = collect_fields(cfg["fields"], request.POST)
        files, file_errors = collect_files(cfg["documents"], request.FILES)
        errors += file_errors
        if form.is_valid() and not errors:
            app = form.save(commit=False)
            app.customer = request.user
            app.plan = plan
            app.details = details
            app.save()
            for label, f in files:
                ApplicationDocument.objects.create(application=app, doc_type=label, file=f,
                                                   original_name=f.name, size=f.size)
            messages.success(request, f"Application {app.ref_no} submitted. Our underwriting team will review it shortly.")
            return redirect("application_detail", app.pk)
        if errors:
            errors.append("Note: please select the documents again before re-submitting.")
    else:
        form = ApplicationForm(initial={
            "full_name": request.user.get_full_name(),
            "phone": profile.phone if profile else "",
            "dob": profile.dob if profile else None,
        })
    return render(request, "customer/apply.html", {
        "plan": plan, "form": form, "errors": errors,
        "fields": bind_fields(cfg["fields"], request.POST if request.method == "POST" else None),
        "docs": cfg["documents"],
        "allowed": ", ".join(ALLOWED_EXTENSIONS), "max_mb": MAX_FILE_MB,
    })


@customer_required
def application_detail(request, pk):
    app = get_object_or_404(PolicyApplication.objects.select_related("plan"), pk=pk, customer=request.user)
    return render(request, "customer/application_detail.html", {"app": app})


@customer_required
def claim_new(request, policy_id):
    policy = get_object_or_404(PolicyApplication.objects.select_related("plan"),
                               pk=policy_id, customer=request.user, status="approved")
    if not policy.is_active:
        messages.error(request, "This policy is not active. Claims can be filed only on active policies.")
        return redirect("application_detail", policy.pk)

    cfg = claim_config(policy.plan.category)
    errors = []
    form = ClaimForm(request.POST or None, reasons=cfg["reasons"], sum_insured=policy.plan.sum_insured)
    if request.method == "POST":
        details, errors = collect_fields(cfg["fields"], request.POST)
        files, file_errors = collect_files(cfg["documents"], request.FILES)
        errors += file_errors
        if form.is_valid() and not errors:
            claim = form.save(commit=False)
            claim.policy = policy
            claim.customer = request.user
            claim.details = details
            claim.save()
            for label, f in files:
                ClaimDocument.objects.create(claim=claim, doc_type=label, file=f,
                                             original_name=f.name, size=f.size)
            messages.success(request, f"Claim {claim.claim_number} registered successfully. "
                                      "A Claims Adjuster will review it.")
            return redirect("claim_detail", claim.pk)
        if errors:
            errors.append("Note: please select the documents again before re-submitting.")
    return render(request, "customer/claim_new.html", {
        "policy": policy, "form": form, "errors": errors,
        "fields": bind_fields(cfg["fields"], request.POST if request.method == "POST" else None),
        "docs": cfg["documents"],
        "allowed": ", ".join(ALLOWED_EXTENSIONS), "max_mb": MAX_FILE_MB,
    })


@customer_required
def claim_detail(request, pk):
    claim = get_object_or_404(Claim.objects.select_related("policy__plan"), pk=pk, customer=request.user)
    return render(request, "customer/claim_detail.html", {"claim": claim})


# ---------------------------------------------------------------------
# Claims Adjuster
# ---------------------------------------------------------------------
@adjuster_required
def adjuster_dashboard(request):
    apps = PolicyApplication.objects.all()
    claims = Claim.objects.all()
    stats = {
        "pending_apps": apps.filter(status="pending").count(),
        "active_policies": apps.filter(status="approved").count(),
        "open_claims": claims.filter(status__in=["submitted", "under_review"]).count(),
        "high_risk": claims.filter(ai_risk_score__gte=65).count(),
        "approved_claims": claims.filter(status="approved").count(),
        "rejected_claims": claims.filter(status="rejected").count(),
        "paid": claims.filter(status="approved").aggregate(s=Sum("approved_amount"))["s"] or 0,
    }
    return render(request, "adjuster/dashboard.html", {
        "stats": stats,
        "pending_apps": apps.filter(status="pending").select_related("plan", "customer")[:8],
        "open_claims": claims.filter(status__in=["submitted", "under_review"]).select_related(
            "policy__plan", "customer")[:8],
        "ai_ready": ai_is_configured(),
    })


@adjuster_required
def adjuster_applications(request):
    status = request.GET.get("status", "pending")
    qs = PolicyApplication.objects.select_related("plan", "customer")
    if status != "all":
        qs = qs.filter(status=status)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(policy_number__icontains=q) | Q(plan__name__icontains=q))
    counts = dict(PolicyApplication.objects.order_by().values_list("status").annotate(c=Count("id")))
    return render(request, "adjuster/applications.html", {
        "applications": qs, "status": status, "q": q, "counts": counts,
    })


@adjuster_required
def adjuster_application_detail(request, pk):
    app = get_object_or_404(PolicyApplication.objects.select_related("plan", "customer"), pk=pk)
    if request.method == "POST" and app.status == "pending":
        action = request.POST.get("action")
        remarks = request.POST.get("remarks", "").strip()
        if action == "approve":
            start = None
            try:
                start = datetime.strptime(request.POST.get("start_date", ""), "%Y-%m-%d").date()
            except ValueError:
                pass
            app.approve(request.user, remarks, start)
            messages.success(request, f"Application approved. Policy No. {app.policy_number} issued.")
        elif action == "reject":
            if not remarks:
                messages.error(request, "Please mention the reason for rejection in remarks.")
                return redirect("adjuster_application_detail", pk)
            app.reject(request.user, remarks)
            messages.warning(request, f"Application {app.ref_no} rejected.")
        return redirect("adjuster_application_detail", pk)
    return render(request, "adjuster/application_detail.html", {
        "app": app, "today": timezone.localdate(),
        "other_apps": PolicyApplication.objects.filter(customer=app.customer).exclude(pk=app.pk).select_related("plan"),
    })


@adjuster_required
def adjuster_claims(request):
    status = request.GET.get("status", "open")
    qs = Claim.objects.select_related("policy__plan", "customer")
    if status == "open":
        qs = qs.filter(status__in=["submitted", "under_review"])
    elif status == "high":
        qs = qs.filter(ai_risk_score__gte=65)
    elif status != "all":
        qs = qs.filter(status=status)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(claim_number__icontains=q) | Q(policy__policy_number__icontains=q)
                       | Q(policy__full_name__icontains=q))
    return render(request, "adjuster/claims.html", {"claims": qs, "status": status, "q": q})


@adjuster_required
def adjuster_claim_detail(request, pk):
    claim = get_object_or_404(Claim.objects.select_related("policy__plan", "customer"), pk=pk)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "ai_check":
            report = run_ai_check(claim)
            if report.get("error"):
                messages.warning(request, report["error"])
            else:
                messages.success(request, f"AI fraud check completed using {report['model']}.")
            return redirect("adjuster_claim_detail", pk)

        if claim.is_closed:
            messages.error(request, "This claim is already closed.")
            return redirect("adjuster_claim_detail", pk)

        remarks = request.POST.get("remarks", "").strip()
        if action == "approve":
            try:
                amount = Decimal(request.POST.get("approved_amount", ""))
            except InvalidOperation:
                amount = None
            if amount is None or amount <= 0 or amount > claim.policy.plan.sum_insured:
                messages.error(request, "Enter a valid approved amount (not more than the Sum Insured).")
                return redirect("adjuster_claim_detail", pk)
            claim.status, claim.approved_amount = "approved", amount
        elif action == "reject":
            if not remarks:
                messages.error(request, "Please mention the reason for rejection in remarks.")
                return redirect("adjuster_claim_detail", pk)
            claim.status, claim.approved_amount = "rejected", None
        else:
            return redirect("adjuster_claim_detail", pk)
        claim.adjuster_remarks = remarks
        claim.reviewed_by = request.user
        claim.reviewed_at = timezone.now()
        claim.save()
        messages.success(request, f"Claim {claim.claim_number} marked as {claim.get_status_display()}.")
        return redirect("adjuster_claim_detail", pk)

    return render(request, "adjuster/claim_detail.html", {
        "claim": claim,
        "report": claim.ai_report,
        "ai_ready": ai_is_configured(),
        "history": Claim.objects.filter(customer=claim.customer).exclude(pk=claim.pk).select_related("policy__plan"),
    })
