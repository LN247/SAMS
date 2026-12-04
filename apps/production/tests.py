from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Role
from apps.accounts.services import register_farmer

from .models import Farm, Plot

User = get_user_model()
PASSWORD = "Sams-Tests-2026!"


def create_farmer(email):
    return register_farmer(
        email=email,
        password=PASSWORD,
        first_name="Farm",
        last_name="Owner",
        display_name=f"{email} farm profile",
    )


def create_farm(farmer, name="Farm One"):
    return Farm.objects.create(
        farmer=farmer.farmer_profile,
        name=name,
        region="Region",
        town="Town",
        area_unit="hectare",
        status="ACTIVE",
    )


class WelcomeAndAccessTests(TestCase):
    def test_public_root_is_the_welcome_page(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Welcome, farmers")
        self.assertContains(response, "production/images/sams-logo.jpeg")
        self.assertContains(response, reverse("accounts:login"))
        self.assertContains(response, reverse("accounts:sign_up"))

    def test_farmer_pages_require_sign_in(self):
        urls = (
            reverse("production:dashboard"),
            reverse("production:farm_list"),
            reverse("production:farm_create"),
            reverse("production:farm_detail", args=(1,)),
            reverse("production:farm_update", args=(1,)),
            reverse("production:plot_create", args=(1,)),
            reverse("production:plot_update", args=(1,)),
        )
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(
                    response,
                    f"{reverse('accounts:login')}?next={url}",
                )

    def test_dashboard_requires_sign_in(self):
        response = self.client.get(reverse("production:dashboard"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('production:dashboard')}")

    def test_farmer_login_redirects_to_farm_dashboard(self):
        farmer = create_farmer("login-farmer@example.com")
        response = self.client.post(reverse("accounts:login"), {
            "username": farmer.email,
            "password": PASSWORD,
        })
        self.assertRedirects(response, reverse("production:dashboard"))

    def test_buyer_login_redirects_to_account_home(self):
        buyer = User.objects.create_user("login-buyer@example.com", PASSWORD, role=Role.BUYER,
                                         first_name="Buyer", last_name="User")
        response = self.client.post(reverse("accounts:login"), {
            "username": buyer.email,
            "password": PASSWORD,
        })
        self.assertRedirects(response, reverse("accounts:home"))

    def test_signed_in_farmer_lands_on_the_protected_dashboard(self):
        farmer = create_farmer("signed-in@example.com")
        self.client.force_login(farmer)
        self.assertRedirects(self.client.get(reverse("home")), reverse("production:dashboard"))

    def test_non_farmer_cannot_open_farm_dashboard(self):
        buyer = User.objects.create_user("buyer@example.com", PASSWORD, role=Role.BUYER,
                                         first_name="Buyer", last_name="User")
        self.client.force_login(buyer)
        self.assertEqual(self.client.get(reverse("production:dashboard")).status_code, 403)

    def test_sign_up_uses_the_existing_farmer_registration_service(self):
        response = self.client.post(reverse("accounts:sign_up"), {
            "first_name": "Ama",
            "last_name": "Farmer",
            "email": "new-farmer@example.com",
            "role": Role.FARMER,
            "password": "Sams-Account-Pass-93!",
            "password_confirm": "Sams-Account-Pass-93!",
            "display_name": "Ama Farm",
            "region": "North West",
            "town": "Bamenda",
        })
        user = User.objects.get(email="new-farmer@example.com")
        self.assertEqual(user.role, Role.FARMER)
        self.assertEqual(user.farmer_profile.display_name, "Ama Farm")
        self.assertRedirects(response, reverse("production:dashboard"))
        self.assertTrue(response.wsgi_request.user.is_authenticated)


class FarmOwnershipTests(TestCase):
    def setUp(self):
        self.farmer = create_farmer("farmer@example.com")
        self.other_farmer = create_farmer("other@example.com")
        self.client.force_login(self.farmer)

    def test_dashboard_and_farm_list_show_only_current_farmers_records(self):
        own_farm = create_farm(self.farmer)
        create_farm(self.other_farmer, "Private Farm")
        for url in (reverse("production:dashboard"), reverse("production:farm_list")):
            response = self.client.get(url)
            self.assertContains(response, own_farm.name)
            self.assertNotContains(response, "Private Farm")

    def test_farm_create_assigns_authenticated_farmer(self):
        response = self.client.post(reverse("production:farm_create"), {
            "name": "New Farm", "region": "North", "town": "Buea", "area_unit": "hectare", "status": "ACTIVE",
        })
        farm = Farm.objects.get(name="New Farm")
        self.assertEqual(farm.farmer_id, self.farmer.farmer_profile.pk)
        self.assertRedirects(response, reverse("production:farm_detail", args=(farm.pk,)))

    def test_farmer_cannot_view_or_edit_another_farm(self):
        foreign_farm = create_farm(self.other_farmer, "Private Farm")
        self.assertEqual(self.client.get(reverse("production:farm_detail", args=(foreign_farm.pk,))).status_code, 404)
        self.assertEqual(self.client.get(reverse("production:farm_update", args=(foreign_farm.pk,))).status_code, 404)

    def test_plot_is_scoped_to_an_owned_farm(self):
        own_farm = create_farm(self.farmer)
        other_farm = create_farm(self.other_farmer, "Private Farm")
        response = self.client.post(reverse("production:plot_create", args=(own_farm.pk,)), {
            "name": "North plot", "area": "2.50", "soil_type": "Loam", "status": "ACTIVE",
        })
        self.assertRedirects(response, reverse("production:farm_detail", args=(own_farm.pk,)))
        self.assertTrue(Plot.objects.filter(farm=own_farm, name="North plot").exists())
        self.assertEqual(self.client.get(reverse("production:plot_create", args=(other_farm.pk,))).status_code, 404)

    def test_farmer_cannot_edit_another_farmers_plot(self):
        foreign_farm = create_farm(self.other_farmer, "Private Farm")
        foreign_plot = Plot.objects.create(farm=foreign_farm, name="Private plot", status="ACTIVE")
        self.assertEqual(
            self.client.get(reverse("production:plot_update", args=(foreign_plot.pk,))).status_code,
            404,
        )
