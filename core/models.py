import calendar
import os
import uuid
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone

from .config import apply_config, claim_config


def add_months(d, months):
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return d.replace(year=y, month=m, day=day)


class Profile(models.Model):
    ROLE_CUSTOMER = "customer"
    ROLE_ADJUSTER = "adjuster"
    ROLE_CHOICES = [(ROLE_CUSTOMER, "Customer"), (ROLE_ADJUSTER, "Claims Adjuster")]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_CUSTOMER)
    phone = models.CharField(max_length=15, blank=True)
    dob = models.DateField("Date of Birth", null=True, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=60, blank=True)
    employee_id = models.CharField("Employee ID (staff only)", max_length=20, blank=True)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"


class InsurancePlan(models.Model):
    CATEGORY_CHOICES = [
        ("health", "Health Insurance"),
        ("motor", "Motor Insurance"),
        ("life", "Life Insurance"),
        ("home", "Home Insurance"),
        ("travel", "Travel Insurance"),
    ]
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    tagline = models.CharField(max_length=200, blank=True)
    description = models.TextField()
    features = models.TextField(help_text="One feature per line", blank=True)
    premium = models.DecimalField(max_digits=12, decimal_places=2)
    sum_insured = models.DecimalField(max_digits=14, decimal_places=2)
    duration_months = models.PositiveIntegerField(default=12)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "premium"]

    def __str__(self):
        return self.name

    def feature_list(self):
        return [f.strip() for f in self.features.splitlines() if f.strip()]

    def required_documents(self):
        return apply_config(self.category)["documents"]


class PolicyApplication(models.Model):
    """An application for a plan. Once approved it becomes the customer's policy."""
    STATUS_CHOICES = [("pending", "Pending Review"), ("approved", "Approved"), ("rejected", "Rejected")]
    GENDER_CHOICES = [("Male", "Male"), ("Female", "Female"), ("Other", "Other")]

    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="applications")
    plan = models.ForeignKey(InsurancePlan, on_delete=models.PROTECT, related_name="applications")

    full_name = models.CharField(max_length=120)
    dob = models.DateField("Date of Birth")
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES)
    phone = models.CharField(max_length=15)
    occupation = models.CharField(max_length=80)
    annual_income = models.DecimalField(max_digits=12, decimal_places=2)
    nominee_name = models.CharField(max_length=120)
    nominee_relation = models.CharField(max_length=50)
    details = models.JSONField(default=dict, blank=True)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    policy_number = models.CharField(max_length=40, unique=True, null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    remarks = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="reviewed_applications")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    applied_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-applied_at"]

    def __str__(self):
        return self.policy_number or f"Application #{self.pk}"

    @property
    def ref_no(self):
        return f"APP-{self.pk:05d}"

    @property
    def age(self):
        t = timezone.localdate()
        return t.year - self.dob.year - ((t.month, t.day) < (self.dob.month, self.dob.day))

    @property
    def is_active(self):
        today = timezone.localdate()
        return (self.status == "approved" and self.start_date and self.end_date
                and self.start_date <= today <= self.end_date)

    def details_display(self):
        labels = {f["name"]: f["label"] for f in apply_config(self.plan.category)["fields"]}
        return [(labels.get(k, k), v) for k, v in self.details.items() if v]

    def approve(self, officer, remarks="", start_date=None):
        start = start_date or timezone.localdate()
        self.status = "approved"
        self.start_date = start
        self.end_date = add_months(start, self.plan.duration_months) - timedelta(days=1)
        self.policy_number = f"CG/{self.plan.category[:3].upper()}/{start:%Y}/{self.pk:05d}"
        self.remarks = remarks
        self.reviewed_by = officer
        self.reviewed_at = timezone.now()
        self.save()

    def reject(self, officer, remarks):
        self.status = "rejected"
        self.remarks = remarks
        self.reviewed_by = officer
        self.reviewed_at = timezone.now()
        self.save()


def app_doc_path(instance, filename):
    return f"applications/{instance.application_id}/{filename}"


class ApplicationDocument(models.Model):
    application = models.ForeignKey(PolicyApplication, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=120)
    file = models.FileField(upload_to=app_doc_path)
    original_name = models.CharField(max_length=255, blank=True)
    size = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.doc_type} - {self.original_name}"


def gen_claim_no():
    return "CLM" + timezone.now().strftime("%y%m") + uuid.uuid4().hex[:5].upper()


class Claim(models.Model):
    STATUS_CHOICES = [
        ("submitted", "Submitted"),
        ("under_review", "Under Review"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]
    claim_number = models.CharField(max_length=20, unique=True, default=gen_claim_no)
    policy = models.ForeignKey(PolicyApplication, on_delete=models.CASCADE, related_name="claims")
    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="claims")

    reason = models.CharField("Reason for Claim", max_length=120)
    incident_date = models.DateField("Date of Incident")
    incident_place = models.CharField("Place of Incident", max_length=150)
    claim_amount = models.DecimalField("Claim Amount (Rs.)", max_digits=12, decimal_places=2)
    description = models.TextField("Describe what happened")
    details = models.JSONField(default=dict, blank=True)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="submitted")

    # AI fraud check
    ai_report = models.JSONField(null=True, blank=True)
    ai_risk_score = models.PositiveIntegerField(null=True, blank=True)
    ai_recommendation = models.CharField(max_length=30, blank=True)
    ai_checked_at = models.DateTimeField(null=True, blank=True)

    # Adjuster decision
    approved_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    adjuster_remarks = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="reviewed_claims")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.claim_number

    @property
    def is_closed(self):
        return self.status in ("approved", "rejected")

    @property
    def risk_level(self):
        if self.ai_risk_score is None:
            return ""
        if self.ai_risk_score >= 65:
            return "High"
        if self.ai_risk_score >= 35:
            return "Medium"
        return "Low"

    def details_display(self):
        labels = {f["name"]: f["label"] for f in claim_config(self.policy.plan.category)["fields"]}
        return [(labels.get(k, k), v) for k, v in self.details.items() if v]


def claim_doc_path(instance, filename):
    return f"claims/{instance.claim_id}/{filename}"


class ClaimDocument(models.Model):
    claim = models.ForeignKey(Claim, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=120)
    file = models.FileField(upload_to=claim_doc_path)
    original_name = models.CharField(max_length=255, blank=True)
    size = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.doc_type} - {self.original_name}"

    @property
    def filename(self):
        return os.path.basename(self.file.name)
