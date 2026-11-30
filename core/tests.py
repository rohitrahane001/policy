"""End-to-end flow test:  python manage.py test core"""
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .config import apply_config, claim_config
from .models import Claim, InsurancePlan, PolicyApplication

TMP_MEDIA = tempfile.mkdtemp()


def fake_file(name="doc.pdf", content=b"%PDF-1.4 sample document"):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


@override_settings(MEDIA_ROOT=TMP_MEDIA, GROQ_API_KEY="PASTE_YOUR_GROQ_API_KEY_HERE")
class FullFlowTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def test_customer_to_adjuster_flow(self):
        c = self.client
        # pages load
        for name in ["home", "customer_login", "adjuster_login", "register"]:
            self.assertEqual(c.get(reverse(name)).status_code, 200, name)

        # 1. register customer
        r = c.post(reverse("register"), {
            "username": "rahul", "first_name": "Rahul", "last_name": "Patil", "email": "rahul@example.com",
            "password1": "rahul123", "password2": "rahul123", "phone": "9876543210",
            "dob": "1995-04-10", "city": "Pune", "address": "FC Road, Pune",
        })
        self.assertRedirects(r, reverse("customer_dashboard"))
        self.assertEqual(c.get(reverse("plans")).status_code, 200)

        # 2. apply for motor plan with documents
        plan = InsurancePlan.objects.get(name="Private Car Comprehensive")
        self.assertEqual(c.get(reverse("plan_apply", args=[plan.id])).status_code, 200)
        data = {
            "full_name": "Rahul Patil", "dob": "1995-04-10", "gender": "Male", "phone": "9876543210",
            "occupation": "Engineer", "annual_income": "900000", "nominee_name": "Sneha Patil",
            "nominee_relation": "Wife", "declaration": "on",
            "d_vehicle_number": "MH12AB1234", "d_vehicle_model": "Maruti Swift", "d_manufacture_year": "2021",
            "d_chassis_number": "CH123", "d_engine_number": "EN456",
        }
        for i, d in enumerate(apply_config("motor")["documents"]):
            if d["required"]:
                data[f"doc_{i}"] = fake_file(f"kyc_{i}.pdf")
        r = c.post(reverse("plan_apply", args=[plan.id]), data)
        app = PolicyApplication.objects.get(customer__username="rahul")
        self.assertRedirects(r, reverse("application_detail", args=[app.id]))
        self.assertEqual(app.documents.count(), 4)

        # customer cannot open adjuster pages; adjuster login rejects customer
        self.assertRedirects(c.get(reverse("adjuster_dashboard")), reverse("home"))
        c.get(reverse("logout"))
        r = c.post(reverse("adjuster_login"), {"username": "rahul", "password": "rahul123"})
        self.assertContains(r, "Customer account")

        # 3. adjuster approves
        r = c.post(reverse("adjuster_login"), {"username": "adjuster", "password": "adjuster123"})
        self.assertRedirects(r, reverse("adjuster_dashboard"))
        self.assertEqual(c.get(reverse("adjuster_dashboard")).status_code, 200)
        self.assertEqual(c.get(reverse("adjuster_applications")).status_code, 200)
        self.assertEqual(c.get(reverse("adjuster_application_detail", args=[app.id])).status_code, 200)
        start = (timezone.localdate() - timezone.timedelta(days=60)).isoformat()
        c.post(reverse("adjuster_application_detail", args=[app.id]),
               {"action": "approve", "remarks": "KYC verified", "start_date": start})
        app.refresh_from_db()
        self.assertEqual(app.status, "approved")
        self.assertTrue(app.is_active)
        self.assertTrue(app.policy_number.startswith("CG/MOT/"))
        c.get(reverse("logout"))

        # 4. customer files a theft claim on a DIFFERENT vehicle without FIR (should be flagged)
        c.post(reverse("customer_login"), {"username": "rahul", "password": "rahul123"})
        self.assertEqual(c.get(reverse("application_detail", args=[app.id])).status_code, 200)
        self.assertEqual(c.get(reverse("claim_new", args=[app.id])).status_code, 200)
        claim_data = {
            "reason": "Vehicle Theft", "incident_date": timezone.localdate().isoformat(),
            "incident_place": "Kothrud, Pune", "claim_amount": "550000",
            "description": "Car was stolen.", "declaration": "on",
            "d_vehicle_number": "MH14XY9999", "d_driver_name": "Rahul", "d_driving_licence": "DL123",
        }
        for i, d in enumerate(claim_config("motor")["documents"]):
            if d["required"]:
                claim_data[f"doc_{i}"] = fake_file(f"claim_{i}.pdf")
        r = c.post(reverse("claim_new", args=[app.id]), claim_data)
        claim = Claim.objects.get(customer__username="rahul")
        self.assertRedirects(r, reverse("claim_detail", args=[claim.id]))
        self.assertEqual(c.get(reverse("customer_dashboard")).status_code, 200)
        c.get(reverse("logout"))

        # 5. adjuster runs AI check (no key -> rule engine) and rejects
        c.post(reverse("adjuster_login"), {"username": "adjuster", "password": "adjuster123"})
        self.assertEqual(c.get(reverse("adjuster_claims")).status_code, 200)
        c.post(reverse("adjuster_claim_detail", args=[claim.id]), {"action": "ai_check"})
        claim.refresh_from_db()
        self.assertEqual(claim.status, "under_review")
        self.assertIsNotNone(claim.ai_risk_score)
        fails = [x["check"] for x in claim.ai_report["rule_checks"] if x["status"] == "fail"]
        self.assertIn("Vehicle number match", fails)
        self.assertIn("FIR for theft", fails)
        self.assertGreaterEqual(claim.ai_risk_score, 65)
        r = c.get(reverse("adjuster_claim_detail", args=[claim.id]))
        self.assertContains(r, "Red Flags")
        c.post(reverse("adjuster_claim_detail", args=[claim.id]),
               {"action": "reject", "remarks": "Vehicle not insured under this policy."})
        claim.refresh_from_db()
        self.assertEqual(claim.status, "rejected")
