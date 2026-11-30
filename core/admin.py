from django.contrib import admin

from .models import (ApplicationDocument, Claim, ClaimDocument, InsurancePlan,
                     PolicyApplication, Profile)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "phone", "city", "employee_id")
    list_filter = ("role",)


@admin.register(InsurancePlan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "premium", "sum_insured", "duration_months", "is_active")
    list_filter = ("category", "is_active")


class AppDocInline(admin.TabularInline):
    model = ApplicationDocument
    extra = 0


@admin.register(PolicyApplication)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("ref_no", "full_name", "plan", "status", "policy_number", "applied_at")
    list_filter = ("status", "plan__category")
    inlines = [AppDocInline]


class ClaimDocInline(admin.TabularInline):
    model = ClaimDocument
    extra = 0


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ("claim_number", "customer", "reason", "claim_amount", "status", "ai_risk_score", "created_at")
    list_filter = ("status",)
    inlines = [ClaimDocInline]
