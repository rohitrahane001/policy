from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("register/", views.register, name="register"),
    path("login/", views.customer_login, name="customer_login"),
    path("adjuster/login/", views.adjuster_login, name="adjuster_login"),
    path("logout/", views.logout_view, name="logout"),

    # Customer
    path("my/", views.customer_dashboard, name="customer_dashboard"),
    path("plans/", views.plans, name="plans"),
    path("plans/<int:plan_id>/apply/", views.plan_apply, name="plan_apply"),
    path("my/applications/<int:pk>/", views.application_detail, name="application_detail"),
    path("my/policies/<int:policy_id>/claim/", views.claim_new, name="claim_new"),
    path("my/claims/<int:pk>/", views.claim_detail, name="claim_detail"),

    # Claims Adjuster
    path("adjuster/", views.adjuster_dashboard, name="adjuster_dashboard"),
    path("adjuster/applications/", views.adjuster_applications, name="adjuster_applications"),
    path("adjuster/applications/<int:pk>/", views.adjuster_application_detail, name="adjuster_application_detail"),
    path("adjuster/claims/", views.adjuster_claims, name="adjuster_claims"),
    path("adjuster/claims/<int:pk>/", views.adjuster_claim_detail, name="adjuster_claim_detail"),
]
