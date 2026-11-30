"""
Creates demo accounts for local development and the evaluation demo:

    python manage.py seed_demo_accounts --password "SomeLocalPassword1"

Creates one administrator, two farmers and two buyers (one individual, one
business). Safe to run twice: existing e-mails are skipped.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import BuyerType, User
from apps.accounts.services import register_buyer, register_farmer

DEMO = {
    "admin": dict(email="admin@sams.local", first_name="System", last_name="Administrator"),
    "farmers": [
        dict(email="ama.farmer@sams.local", first_name="Ama", last_name="Nkeng", phone_number="+237670000101",
             display_name="Ama Green Farms", region="North West", town="Bamenda",
             bio="Maize, beans and Irish potatoes on two farms near Bamenda."),
        dict(email="paul.farmer@sams.local", first_name="Paul", last_name="Fon", phone_number="+237670000102",
             display_name="Fon Poultry & Crops", region="West", town="Dschang", bio=None),
    ],
    "buyers": [
        dict(email="ben.buyer@sams.local", first_name="Ben", last_name="Tabi", phone_number="+237670000201",
             buyer_type=BuyerType.INDIVIDUAL, business_name=None, town="Bamenda"),
        dict(email="orders@mamafoods.local", first_name="Grace", last_name="Mbah", phone_number="+237670000202",
             buyer_type=BuyerType.BUSINESS, business_name="Mama Foods Restaurant", town="Douala",
             default_delivery_address="Rue de la Joie, Akwa, Douala"),
    ],
}


class Command(BaseCommand):
    help = "Create demo SAMS accounts (1 admin, 2 farmers, 2 buyers) for local use."

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True, help="Password given to every demo account.")

    @transaction.atomic
    def handle(self, *args, password, **opts):
        made = []
        a = DEMO["admin"]
        if not User.objects.filter(email=a["email"]).exists():
            User.objects.create_superuser(a["email"], password, first_name=a["first_name"], last_name=a["last_name"])
            made.append(a["email"])
        for f in DEMO["farmers"]:
            if not User.objects.filter(email=f["email"]).exists():
                register_farmer(password=password, **f)
                made.append(f["email"])
        for b in DEMO["buyers"]:
            if not User.objects.filter(email=b["email"]).exists():
                register_buyer(password=password, **b)
                made.append(b["email"])
        self.stdout.write(self.style.SUCCESS(f"Created {len(made)} account(s): {', '.join(made) or 'none (already present)'}"))
