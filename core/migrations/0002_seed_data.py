from django.contrib.auth.hashers import make_password
from django.db import migrations

PLANS = [
    ("Arogya Family Floater", "health", "Complete health cover for your whole family",
     "A family floater health policy covering hospitalisation, surgeries, day-care procedures and "
     "pre & post hospitalisation expenses for self, spouse, children and parents.",
     "Cashless treatment at 6500+ network hospitals\nPre-hospitalisation 30 days, post 60 days\n"
     "Day-care procedures covered\nNo claim bonus 10% every year",
     12500, 500000, 12),
    ("Senior Citizen Health Care", "health", "Special health plan for age 60 and above",
     "Designed for senior citizens with cover for age related illnesses, domiciliary treatment "
     "and annual health check-up.",
     "Entry age up to 75 years\nFree annual health check-up\nAYUSH treatment covered\n"
     "Co-payment of 10% only",
     18000, 300000, 12),
    ("Two-Wheeler Comprehensive", "motor", "Own damage + third party cover for bikes & scooters",
     "Protects your two-wheeler against accident, theft, fire and natural calamities along with "
     "mandatory third party liability.",
     "Own damage & third party liability\nPersonal accident cover Rs. 15 lakh\n"
     "Network garage cashless repair\nZero depreciation add-on",
     2100, 80000, 12),
    ("Private Car Comprehensive", "motor", "Full protection for your private car",
     "Comprehensive car insurance covering damage to own car, theft, fire, flood and third "
     "party liability with roadside assistance.",
     "24x7 roadside assistance\nCashless at 4000+ garages\nEngine protect add-on\n"
     "Third party liability as per Motor Vehicles Act",
     9800, 600000, 12),
    ("Term Life Shield", "life", "High life cover at an affordable premium",
     "A pure term life insurance plan that pays the sum assured to the nominee in case of the "
     "unfortunate death of the life assured during the policy term.",
     "Life cover up to Rs. 50 lakh\nTerminal illness benefit\nTax benefit u/s 80C\n"
     "Accidental death rider available",
     11000, 5000000, 120),
    ("Griha Suraksha Home Cover", "home", "Protection for your house and belongings",
     "Covers your home structure and household contents against fire, burglary, flood, "
     "earthquake and other perils.",
     "Structure + contents cover\nBurglary & theft protection\nTemporary rent for alternate stay\n"
     "Electrical & mechanical breakdown",
     4500, 2500000, 12),
    ("International Travel Guard", "travel", "Travel worry-free across the world",
     "Overseas travel insurance covering medical emergencies, trip cancellation, baggage loss, "
     "passport loss and flight delays.",
     "Medical emergency up to Rs. 10 lakh\nLoss of passport & baggage\nTrip cancellation cover\n"
     "24x7 global assistance",
     1800, 1000000, 3),
]


def seed(apps, schema_editor):
    Plan = apps.get_model("core", "InsurancePlan")
    User = apps.get_model("auth", "User")
    Profile = apps.get_model("core", "Profile")

    for name, cat, tag, desc, feats, prem, si, months in PLANS:
        Plan.objects.get_or_create(name=name, defaults=dict(
            category=cat, tagline=tag, description=desc, features=feats,
            premium=prem, sum_insured=si, duration_months=months))

    if not User.objects.filter(username="adjuster").exists():
        user = User.objects.create(
            username="adjuster", first_name="Anil", last_name="Deshmukh",
            email="adjuster@claimguard.local", password=make_password("adjuster123"),
            is_staff=True, is_superuser=True)
        Profile.objects.create(user=user, role="adjuster", employee_id="CA-1001",
                               phone="9800000000", city="Pune")


def unseed(apps, schema_editor):
    apps.get_model("auth", "User").objects.filter(username="adjuster").delete()
    apps.get_model("core", "InsurancePlan").objects.filter(name__in=[p[0] for p in PLANS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]
    operations = [migrations.RunPython(seed, unseed)]
