"""Tests for the accounts core. They run against PostgreSQL (DB constraints are checked there)."""

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.http import HttpResponse
from django.test import RequestFactory, TestCase

from .models import BuyerProfile, BuyerType, FarmerProfile, Role
from .permissions import buyer_required, farmer_required, role_required
from .services import register_buyer, register_farmer

User = get_user_model()
PW = "Str0ng-pass-2026"


class UserModelTests(TestCase):
    def test_custom_user_model_is_active(self):
        self.assertEqual(User._meta.label, "accounts.User")
        self.assertEqual(User.USERNAME_FIELD, "email")

    def test_tables_and_columns_follow_approved_design(self):
        tables = connection.introspection.table_names()
        for t in ("users", "farmer_profiles", "buyer_profiles"):
            self.assertIn(t, tables)
        with connection.cursor() as cur:
            cols = [c.name for c in connection.introspection.get_table_description(cur, "users")]
        for c in ("user_id", "email", "password_hash", "first_name", "last_name", "phone_number",
                  "role", "is_active", "date_joined", "last_login"):
            self.assertIn(c, cols)

    def test_email_is_lowercased_and_password_hashed(self):
        u = User.objects.create_user("Ama.Farmer@Example.COM", PW, role=Role.FARMER, first_name="Ama", last_name="N")
        self.assertEqual(u.email, "ama.farmer@example.com")
        self.assertNotEqual(u.password, PW)
        self.assertTrue(u.check_password(PW))
        self.assertEqual(authenticate(email="ama.farmer@example.com", password=PW), u)

    def test_role_is_required(self):
        with self.assertRaises(ValueError):
            User.objects.create_user("x@example.com", PW, first_name="X", last_name="Y")

    def test_database_rejects_unknown_role(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create(email="bad@example.com", first_name="B", last_name="R", role="MANAGER")

    def test_email_unique(self):
        User.objects.create_user("dup@example.com", PW, role=Role.BUYER, first_name="A", last_name="B")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("DUP@example.com", PW, role=Role.BUYER, first_name="C", last_name="D")

    def test_phone_unique_but_optional(self):
        User.objects.create_user("p1@example.com", PW, role=Role.BUYER, first_name="A", last_name="B", phone_number="")
        User.objects.create_user("p2@example.com", PW, role=Role.BUYER, first_name="A", last_name="B")
        User.objects.create_user("p3@example.com", PW, role=Role.BUYER, first_name="A", last_name="B", phone_number="+237670000001")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("p4@example.com", PW, role=Role.BUYER, first_name="A", last_name="B", phone_number="+237670000001")

    def test_superuser_is_admin_role_and_only_admin_reaches_django_admin(self):
        admin = User.objects.create_superuser("admin@example.com", PW, first_name="Sys", last_name="Admin")
        farmer = User.objects.create_user("f@example.com", PW, role=Role.FARMER, first_name="F", last_name="F")
        self.assertEqual(admin.role, Role.ADMIN)
        self.assertTrue(admin.is_staff and admin.has_perm("accounts.view_user") and admin.has_module_perms("accounts"))
        self.assertFalse(farmer.is_staff or farmer.has_perm("accounts.view_user"))
        admin.is_active = False
        self.assertFalse(admin.has_perm("accounts.view_user"))

    def test_admin_site_access_by_role(self):
        User.objects.create_superuser("admin@example.com", PW, first_name="Sys", last_name="Admin")
        register_farmer(email="f@example.com", password=PW, first_name="F", last_name="F", display_name="F Farms")
        self.client.login(email="f@example.com", password=PW)
        self.assertEqual(self.client.get("/admin/").status_code, 302)  # farmer bounced to admin login
        self.client.logout()
        self.client.login(email="admin@example.com", password=PW)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertEqual(self.client.get("/admin/accounts/user/").status_code, 200)
        farmer = User.objects.get(email="f@example.com")
        # accounts cannot be deleted from the admin (BR-20); Groups are not used
        self.assertEqual(self.client.get(f"/admin/accounts/user/{farmer.pk}/delete/").status_code, 403)
        self.assertEqual(self.client.get("/admin/auth/group/").status_code, 404)


class ProfileTests(TestCase):
    def test_register_farmer_creates_user_and_profile_together(self):
        u = register_farmer(email="farmer@example.com", password=PW, first_name="Ama", last_name="N",
                            display_name="Ama Farms", town="Bamenda", region="North West")
        self.assertEqual(u.role, Role.FARMER)
        self.assertEqual(u.farmer_profile.display_name, "Ama Farms")

    def test_register_buyer(self):
        u = register_buyer(email="b@example.com", password=PW, first_name="Ben", last_name="B",
                           buyer_type=BuyerType.BUSINESS, business_name="Ben Foods Ltd")
        self.assertEqual(u.buyer_profile.business_name, "Ben Foods Ltd")

    def test_profile_must_match_role(self):
        buyer = User.objects.create_user("b2@example.com", PW, role=Role.BUYER, first_name="B", last_name="B")
        with self.assertRaises(ValidationError):
            FarmerProfile(user=buyer, display_name="Wrong").full_clean()

    def test_failed_registration_leaves_nothing_behind(self):
        with self.assertRaises(ValidationError):
            register_buyer(email="biz@example.com", password=PW, first_name="A", last_name="B",
                           buyer_type=BuyerType.BUSINESS)  # business without a name
        self.assertFalse(User.objects.filter(email="biz@example.com").exists())

    def test_database_requires_business_name_for_business_buyer(self):
        u = User.objects.create_user("biz2@example.com", PW, role=Role.BUYER, first_name="A", last_name="B")
        with self.assertRaises(IntegrityError), transaction.atomic():
            BuyerProfile.objects.create(user=u, buyer_type=BuyerType.BUSINESS)

    def test_one_profile_per_user(self):
        u = register_farmer(email="one@example.com", password=PW, first_name="A", last_name="B", display_name="A")
        with self.assertRaises(IntegrityError), transaction.atomic():
            FarmerProfile.objects.create(user=u, display_name="Second")

    def test_user_with_profile_cannot_be_deleted(self):
        u = register_farmer(email="keep@example.com", password=PW, first_name="A", last_name="B", display_name="A")
        with self.assertRaises(ProtectedError):
            u.delete()


def _ok(request):
    return HttpResponse("ok")


class AccessControlTests(TestCase):
    def setUp(self):
        self.rf = RequestFactory()
        self.farmer = register_farmer(email="f@example.com", password=PW, first_name="F", last_name="F", display_name="F")
        self.buyer = register_buyer(email="b@example.com", password=PW, first_name="B", last_name="B")

    def _req(self, user):
        r = self.rf.get("/farm/dashboard/")
        r.user = user
        return r

    def test_anonymous_user_is_sent_to_login(self):
        resp = farmer_required(_ok)(self._req(AnonymousUser()))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/admin/login/?next=/farm/dashboard/", resp["Location"])

    def test_wrong_role_is_forbidden(self):
        with self.assertRaises(PermissionDenied):
            farmer_required(_ok)(self._req(self.buyer))
        with self.assertRaises(PermissionDenied):
            buyer_required(_ok)(self._req(self.farmer))

    def test_right_role_is_allowed(self):
        self.assertEqual(farmer_required(_ok)(self._req(self.farmer)).status_code, 200)
        self.assertEqual(role_required(Role.FARMER, Role.BUYER)(_ok)(self._req(self.buyer)).status_code, 200)

    def test_deactivated_account_is_forbidden(self):
        self.farmer.is_active = False
        with self.assertRaises(PermissionDenied):
            farmer_required(_ok)(self._req(self.farmer))
