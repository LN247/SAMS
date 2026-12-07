"""
Tests for the accounts core.

They pass on both databases supported by the project settings:
  SQLite (default):     python manage.py test apps.accounts
  PostgreSQL:           set DB_ENGINE=postgresql in .env, then the same command
"""

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.views import View
from django.views.generic import ListView

from .models import BuyerProfile, BuyerType, FarmerProfile, Role
from .permissions import (BuyerRequiredMixin, FarmerOwnedQuerysetMixin, FarmerRequiredMixin, RoleRequiredMixin,
                          buyer_required, farmer_required, role_required)
from .registration_forms import SignUpForm
from .services import register_buyer, register_farmer

User = get_user_model()
PW = "Str0ng-pass-2026"


def make_admin(email="admin@example.com"):
    return User.objects.create_superuser(email, PW, first_name="Sys", last_name="Admin")


def make_farmer(email="f@example.com", name="F Farms"):
    return register_farmer(email=email, password=PW, first_name="F", last_name="F", display_name=name)


def make_buyer(email="b@example.com"):
    return register_buyer(email=email, password=PW, first_name="B", last_name="B")


class SignUpPasswordValidationTests(TestCase):
    def signup_form(self, *, email, first_name, last_name, password):
        return SignUpForm({
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
            "role": Role.FARMER,
            "display_name": "Farm profile",
            "password": password,
            "password_confirm": password,
        })

    def test_password_similar_to_email_is_rejected(self):
        email = "field.owner987@example.com"
        form = self.signup_form(
            email=email,
            first_name="Alexandra",
            last_name="Morrison",
            password=email,
        )

        self.assertFalse(form.is_valid())
        self.assertTrue(any("e-mail address" in error for error in form.non_field_errors()))
        self.assertFalse(User.objects.filter(email=email).exists())

    def test_password_similar_to_first_name_is_rejected(self):
        form = self.signup_form(
            email="farmer.unique987@example.com",
            first_name="Alexandra",
            last_name="Morrison",
            password="Alexandra2026!",
        )

        self.assertFalse(form.is_valid())
        self.assertTrue(any("first name" in error for error in form.non_field_errors()))

    def test_password_similar_to_last_name_is_rejected(self):
        form = self.signup_form(
            email="farmer.unique987@example.com",
            first_name="Alexandra",
            last_name="Morrison",
            password="Morrison2026!",
        )

        self.assertFalse(form.is_valid())
        self.assertTrue(any("last name" in error for error in form.non_field_errors()))

    def test_unrelated_password_passes_configured_validators(self):
        email = "farmer.unique987@example.com"
        form = self.signup_form(
            email=email,
            first_name="Alexandra",
            last_name="Morrison",
            password="VioletRiver928!",
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertFalse(User.objects.filter(email=email).exists())


# ============================================================== model and DB rules
class UserModelTests(TestCase):
    def test_custom_user_model_lives_in_apps_accounts(self):
        self.assertEqual(User._meta.label, "accounts.User")
        self.assertEqual(User.__module__, "apps.accounts.models")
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

    def test_superuser_is_admin_role_and_only_admin_holds_admin_permissions(self):
        admin = make_admin()
        farmer = User.objects.create_user("f@example.com", PW, role=Role.FARMER, first_name="F", last_name="F")
        self.assertEqual(admin.role, Role.ADMIN)
        self.assertTrue(admin.is_staff and admin.has_perm("accounts.view_user") and admin.has_module_perms("accounts"))
        self.assertFalse(farmer.is_staff or farmer.has_perm("accounts.view_user"))
        admin.is_active = False
        self.assertFalse(admin.has_perm("accounts.view_user"))


class RoleChangeTests(TestCase):
    """Changing an existing user's role must not leave a wrong or missing profile."""

    def test_role_of_existing_user_cannot_be_changed_on_save(self):
        farmer = make_farmer()
        farmer.role = Role.BUYER
        with self.assertRaises(ValidationError):
            farmer.save()
        farmer.refresh_from_db()
        self.assertEqual(farmer.role, Role.FARMER)
        self.assertEqual(farmer.farmer_profile.display_name, "F Farms")

    def test_role_change_is_reported_by_validation(self):
        admin = make_admin()
        admin.role = Role.FARMER  # would leave a FARMER without a farmer profile
        with self.assertRaises(ValidationError) as cm:
            admin.full_clean()
        self.assertIn("role", cm.exception.message_dict)

    def test_other_fields_can_still_be_edited(self):
        buyer = make_buyer()
        buyer.first_name = "Benjamin"
        buyer.save()
        self.client.login(email="b@example.com", password=PW)  # updates last_login only
        buyer.refresh_from_db()
        self.assertEqual(buyer.first_name, "Benjamin")
        self.assertIsNotNone(buyer.last_login)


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
        buyer = make_buyer("b2@example.com")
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
        u = make_farmer("one@example.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            FarmerProfile.objects.create(user=u, display_name="Second")

    def test_user_with_profile_cannot_be_deleted(self):
        u = make_farmer("keep@example.com")
        with self.assertRaises(ProtectedError):
            u.delete()


# ============================================================== access control
def _ok(request):
    return HttpResponse("ok")


class _FarmerPage(FarmerRequiredMixin, View):
    def get(self, request):
        return HttpResponse("farmer page")


class _BuyerPage(BuyerRequiredMixin, View):
    def get(self, request):
        return HttpResponse("buyer page")


class _FarmerOrBuyerPage(RoleRequiredMixin, View):
    allowed_roles = (Role.FARMER, Role.BUYER)

    def get(self, request):
        return HttpResponse("shared page")


class _MyProfiles(FarmerOwnedQuerysetMixin, ListView):
    """Stands in for a module list view (e.g. 'my farms'); FarmerProfile is the owned model here."""
    model = FarmerProfile
    owner_lookup = "farmer_id"

    def render_to_response(self, context, **kw):
        return HttpResponse(",".join(p.display_name for p in context["object_list"]))


class AccessControlTests(TestCase):
    def setUp(self):
        self.rf = RequestFactory()
        self.farmer = make_farmer()
        self.buyer = make_buyer()

    def _req(self, user):
        r = self.rf.get("/farm/dashboard/")
        r.user = user
        return r

    # --- function-view decorators
    def test_anonymous_user_is_sent_to_sams_login(self):
        resp = farmer_required(_ok)(self._req(AnonymousUser()))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], "/accounts/login/?next=/farm/dashboard/")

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

    # --- class-based mixins
    def test_class_mixins_send_anonymous_users_to_login(self):
        for view in (_FarmerPage, _BuyerPage, _FarmerOrBuyerPage):
            resp = view.as_view()(self._req(AnonymousUser()))
            self.assertEqual(resp.status_code, 302)
            self.assertTrue(resp["Location"].startswith("/accounts/login/"))

    def test_farmer_and_buyer_mixins_allow_only_their_role(self):
        self.assertEqual(_FarmerPage.as_view()(self._req(self.farmer)).status_code, 200)
        self.assertEqual(_BuyerPage.as_view()(self._req(self.buyer)).status_code, 200)
        with self.assertRaises(PermissionDenied):
            _FarmerPage.as_view()(self._req(self.buyer))
        with self.assertRaises(PermissionDenied):
            _BuyerPage.as_view()(self._req(self.farmer))

    def test_role_required_mixin_with_several_roles(self):
        self.assertEqual(_FarmerOrBuyerPage.as_view()(self._req(self.farmer)).status_code, 200)
        self.assertEqual(_FarmerOrBuyerPage.as_view()(self._req(self.buyer)).status_code, 200)
        with self.assertRaises(PermissionDenied):
            _FarmerOrBuyerPage.as_view()(self._req(make_admin()))

    def test_class_mixin_refuses_deactivated_user(self):
        self.buyer.is_active = False
        with self.assertRaises(PermissionDenied):
            _BuyerPage.as_view()(self._req(self.buyer))

    # --- ownership
    def test_owned_queryset_shows_only_the_signed_in_farmers_records(self):
        make_farmer("other@example.com", name="Other Farms")
        resp = _MyProfiles.as_view()(self._req(self.farmer))
        self.assertEqual(resp.content.decode(), "F Farms")

    def test_owned_queryset_refuses_non_farmers(self):
        with self.assertRaises(PermissionDenied):
            _MyProfiles.as_view()(self._req(self.buyer))

    def test_owned_queryset_refuses_farmer_without_profile(self):
        orphan = User.objects.create_user("orphan@example.com", PW, role=Role.FARMER, first_name="O", last_name="P")
        with self.assertRaises(PermissionDenied):
            _MyProfiles.as_view()(self._req(orphan))


# ============================================================== SAMS login route
class LoginRouteTests(TestCase):
    def test_login_url_is_the_sams_page_not_the_admin(self):
        from django.conf import settings
        self.assertEqual(reverse(settings.LOGIN_URL), "/accounts/login/")
        self.assertEqual(self.client.get("/accounts/login/").status_code, 200)

    def test_sign_in_with_email_any_case_redirects_farmer_to_dashboard(self):
        make_farmer()
        resp = self.client.post("/accounts/login/", {"username": "F@Example.com", "password": PW})
        self.assertRedirects(resp, "/production/")
        page = self.client.get("/production/")
        self.assertContains(page, "Farm overview")

    def test_wrong_password_is_refused(self):
        make_buyer()
        resp = self.client.post("/accounts/login/", {"username": "b@example.com", "password": "wrong"})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.wsgi_request.user.is_authenticated)

    def test_home_requires_sign_in_and_logout_works(self):
        self.assertRedirects(self.client.get("/accounts/home/"), "/accounts/login/?next=/accounts/home/")
        make_buyer()
        self.client.login(email="b@example.com", password=PW)
        self.assertRedirects(self.client.post("/accounts/logout/"), "/accounts/login/")
        self.assertRedirects(self.client.get("/accounts/home/"), "/accounts/login/?next=/accounts/home/")


# ============================================================== Django Admin
class AdminTests(TestCase):
    def setUp(self):
        make_admin()
        self.client.login(email="admin@example.com", password=PW)

    def _add_user(self, role, farmer=None, buyer=None, email="new@example.com"):
        data = {
            "email": email, "first_name": "New", "last_name": "User", "phone_number": "", "role": role,
            "usable_password": "true", "password1": PW, "password2": PW,
            "farmer_profile-TOTAL_FORMS": "1", "farmer_profile-INITIAL_FORMS": "0",
            "farmer_profile-MIN_NUM_FORMS": "0", "farmer_profile-MAX_NUM_FORMS": "1",
            "buyer_profile-TOTAL_FORMS": "1", "buyer_profile-INITIAL_FORMS": "0",
            "buyer_profile-MIN_NUM_FORMS": "0", "buyer_profile-MAX_NUM_FORMS": "1",
            "buyer_profile-0-buyer_type": "INDIVIDUAL",
        }
        for k, v in (farmer or {}).items():
            data[f"farmer_profile-0-{k}"] = v
        for k, v in (buyer or {}).items():
            data[f"buyer_profile-0-{k}"] = v
        return self.client.post("/admin/accounts/user/add/", data)

    def test_only_admin_reaches_admin_site(self):
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.client.logout()
        make_farmer()
        self.client.login(email="f@example.com", password=PW)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_add_farmer_with_profile(self):
        resp = self._add_user(Role.FARMER, farmer={"display_name": "New Farms", "town": "Buea"})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(User.objects.get(email="new@example.com").farmer_profile.display_name, "New Farms")

    def test_add_farmer_without_profile_is_refused(self):
        resp = self._add_user(Role.FARMER)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "needs a farmer profile")
        self.assertFalse(User.objects.filter(email="new@example.com").exists())

    def test_add_buyer_with_a_farmer_profile_is_refused(self):
        resp = self._add_user(Role.BUYER, farmer={"display_name": "Wrong"})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(email="new@example.com").exists())

    def test_add_admin_needs_no_profile(self):
        resp = self._add_user(Role.ADMIN)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(User.objects.get(email="new@example.com").role, Role.ADMIN)

    def test_role_is_read_only_after_creation(self):
        farmer = make_farmer()
        page = self.client.get(f"/admin/accounts/user/{farmer.pk}/change/")
        self.assertNotContains(page, 'name="role"')

    def test_no_delete_and_no_groups(self):
        farmer = make_farmer()
        self.assertEqual(self.client.get(f"/admin/accounts/user/{farmer.pk}/delete/").status_code, 403)
        self.assertEqual(self.client.get("/admin/auth/group/").status_code, 404)
