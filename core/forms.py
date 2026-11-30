from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone

from .models import Claim, PolicyApplication, Profile

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class CustomerRegisterForm(UserCreationForm):
    first_name = forms.CharField(max_length=50)
    last_name = forms.CharField(max_length=50)
    email = forms.EmailField()
    phone = forms.CharField(max_length=15, label="Mobile Number")
    dob = forms.DateField(label="Date of Birth", widget=DATE)
    city = forms.CharField(max_length=60)
    address = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}))

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
            Profile.objects.create(
                user=user, role=Profile.ROLE_CUSTOMER,
                phone=self.cleaned_data["phone"], dob=self.cleaned_data["dob"],
                city=self.cleaned_data["city"], address=self.cleaned_data["address"],
            )
        return user


class ApplicationForm(forms.ModelForm):
    declaration = forms.BooleanField(
        label="I hereby declare that the information given above is true and complete to the best of my knowledge."
    )

    class Meta:
        model = PolicyApplication
        fields = ["full_name", "dob", "gender", "phone", "occupation", "annual_income",
                  "nominee_name", "nominee_relation"]
        labels = {"annual_income": "Annual Income (Rs.)", "phone": "Mobile Number"}
        widgets = {"dob": DATE}


class ClaimForm(forms.ModelForm):
    declaration = forms.BooleanField(
        label="I declare that this claim is genuine and the documents submitted are original. "
              "I understand that a false claim is a punishable offence."
    )

    class Meta:
        model = Claim
        fields = ["reason", "incident_date", "incident_place", "claim_amount", "description"]
        widgets = {"incident_date": DATE, "description": forms.Textarea(attrs={"rows": 5})}

    def __init__(self, *args, reasons=(), sum_insured=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.sum_insured = sum_insured
        self.fields["reason"] = forms.ChoiceField(
            label="Reason for Claim",
            choices=[("", "-- Select Reason --")] + [(r, r) for r in reasons],
        )

    def clean_incident_date(self):
        d = self.cleaned_data["incident_date"]
        if d > timezone.localdate():
            raise forms.ValidationError("Incident date cannot be in the future.")
        return d

    def clean_claim_amount(self):
        amt = self.cleaned_data["claim_amount"]
        if amt <= 0:
            raise forms.ValidationError("Claim amount must be greater than zero.")
        if self.sum_insured is not None and amt > self.sum_insured:
            raise forms.ValidationError(f"Claim amount cannot exceed the Sum Insured (Rs. {self.sum_insured:,.0f}).")
        return amt
