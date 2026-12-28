from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Role
from apps.accounts.services import register_farmer

from .forms import FarmForm, PlotForm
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


class MeasurementValidationTests(TestCase):
    def farm_form_data(self):
        return {
            "name": "Farm",
            "region": "Region",
            "town": "Town",
            "area_unit": "hectare",
            "status": "ACTIVE",
        }

    def test_negative_farm_area_is_rejected(self):
        data = self.farm_form_data()
        data["total_area"] = "-0.01"
        form = FarmForm(data)

        self.assertFalse(form.is_valid())
        self.assertIn("total_area", form.errors)

    def test_zero_farm_area_is_rejected(self):
        data = self.farm_form_data()
        data["total_area"] = "0"
        form = FarmForm(data)

        self.assertFalse(form.is_valid())
        self.assertIn("greater than zero", form.errors["total_area"][0])

    def test_negative_plot_area_is_rejected(self):
        form = PlotForm({"name": "Plot", "area": "-0.01", "status": "ACTIVE"})

        self.assertFalse(form.is_valid())
        self.assertIn("area", form.errors)

    def test_zero_plot_area_is_rejected(self):
        form = PlotForm({"name": "Plot", "area": "0", "status": "ACTIVE"})

        self.assertFalse(form.is_valid())
        self.assertIn("greater than zero", form.errors["area"][0])

    def test_latitude_outside_range_is_rejected(self):
        for value in ("90.000001", "-90.000001"):
            with self.subTest(value=value):
                data = self.farm_form_data()
                data["latitude"] = value
                form = FarmForm(data)

                self.assertFalse(form.is_valid())
                self.assertIn("latitude", form.errors)

    def test_longitude_outside_range_is_rejected(self):
        for value in ("180.000001", "-180.000001"):
            with self.subTest(value=value):
                data = self.farm_form_data()
                data["longitude"] = value
                form = FarmForm(data)

                self.assertFalse(form.is_valid())
                self.assertIn("longitude", form.errors)

    def test_optional_areas_and_coordinates_remain_blank(self):
        farm_form = FarmForm(self.farm_form_data())
        plot_form = PlotForm({"name": "Plot", "status": "ACTIVE"})

        self.assertTrue(farm_form.is_valid(), farm_form.errors)
        self.assertTrue(plot_form.is_valid(), plot_form.errors)
        self.assertIsNone(farm_form.cleaned_data["total_area"])
        self.assertIsNone(farm_form.cleaned_data["latitude"])
        self.assertIsNone(farm_form.cleaned_data["longitude"])
        self.assertIsNone(plot_form.cleaned_data["area"])


class FarmPlotSchemaTests(TestCase):
    def setUp(self):
        self.farmer = create_farmer("schema-farmer@example.com")
        self.other_farmer = create_farmer("schema-other@example.com")
        self.farm = create_farm(self.farmer, "First Farm")
        self.other_farm = create_farm(self.farmer, "Second Farm")
        self.client.force_login(self.farmer)

    def farm_data(self, name):
        return {
            "name": name,
            "region": "Region",
            "area_unit": "hectare",
            "status": "ACTIVE",
        }

    def test_town_is_optional_and_stored_as_null(self):
        form = FarmForm(self.farm_data("No Town Farm"), instance=Farm(farmer=self.farmer.farmer_profile))

        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNone(form.cleaned_data["town"])

    def test_farm_name_is_unique_per_farmer_and_database_enforced(self):
        response = self.client.post(reverse("production:farm_create"), self.farm_data("First Farm"))

        self.assertEqual(response.status_code, 200)
        self.assertIn("You already have a farm", response.context["form"].errors["name"][0])
        self.assertEqual(Farm.objects.filter(farmer=self.farmer.farmer_profile, name="First Farm").count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            create_farm(self.farmer, "First Farm")

    def test_same_farm_name_is_allowed_for_different_farmers(self):
        self.client.force_login(self.other_farmer)
        response = self.client.post(reverse("production:farm_create"), self.farm_data("First Farm"))

        self.assertRedirects(response, reverse("production:farm_detail", args=(Farm.objects.get(
            farmer=self.other_farmer.farmer_profile, name="First Farm",
        ).pk,)))

    def test_plot_name_is_unique_per_farm_and_database_enforced(self):
        Plot.objects.create(farm=self.farm, name="North Plot", status="ACTIVE")
        response = self.client.post(
            reverse("production:plot_create", args=(self.farm.pk,)),
            {"name": "North Plot", "status": "ACTIVE"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("already has a plot", response.context["form"].errors["name"][0])
        self.assertEqual(Plot.objects.filter(farm=self.farm, name="North Plot").count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Plot.objects.create(farm=self.farm, name="North Plot", status="ACTIVE")

    def test_same_plot_name_is_allowed_in_different_farms(self):
        Plot.objects.create(farm=self.farm, name="Shared Name", status="ACTIVE")
        response = self.client.post(
            reverse("production:plot_create", args=(self.other_farm.pk,)),
            {"name": "Shared Name", "status": "ACTIVE"},
        )

        self.assertRedirects(response, reverse("production:farm_detail", args=(self.other_farm.pk,)))
        self.assertTrue(Plot.objects.filter(farm=self.other_farm, name="Shared Name").exists())

    def test_documented_farm_statuses_are_accepted(self):
        for status in ("ACTIVE", "INACTIVE"):
            with self.subTest(status=status):
                form = FarmForm(
                    self.farm_data(f"{status} Farm") | {"status": status},
                    instance=Farm(farmer=self.farmer.farmer_profile),
                )
                self.assertTrue(form.is_valid(), form.errors)

    def test_documented_plot_statuses_are_accepted(self):
        for status in ("ACTIVE", "FALLOW", "INACTIVE"):
            with self.subTest(status=status):
                form = PlotForm(
                    {"name": f"{status} Plot", "status": status},
                    instance=Plot(farm=self.farm),
                )
                self.assertTrue(form.is_valid(), form.errors)

    def test_invalid_farm_status_is_rejected_by_form_and_database(self):
        form = FarmForm(
            self.farm_data("Invalid Status Farm") | {"status": "ARCHIVED"},
            instance=Farm(farmer=self.farmer.farmer_profile),
        )

        self.assertFalse(form.is_valid())
        self.assertIn("status", form.errors)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Farm.objects.create(
                farmer=self.farmer.farmer_profile,
                name="Invalid Status Farm",
                region="Region",
                area_unit="hectare",
                status="ARCHIVED",
            )

    def test_invalid_plot_status_is_rejected_by_form_and_database(self):
        form = PlotForm({"name": "Invalid Status Plot", "status": "ARCHIVED"}, instance=Plot(farm=self.farm))

        self.assertFalse(form.is_valid())
        self.assertIn("status", form.errors)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Plot.objects.create(farm=self.farm, name="Invalid Status Plot", status="ARCHIVED")

    def test_null_areas_are_allowed_but_zero_is_rejected_by_database(self):
        farm = Farm.objects.create(
            farmer=self.farmer.farmer_profile,
            name="Unmeasured Farm",
            region="Region",
            area_unit="hectare",
            status="ACTIVE",
            total_area=None,
        )
        plot = Plot.objects.create(farm=farm, name="Unmeasured Plot", status="ACTIVE", area=None)

        self.assertIsNone(farm.total_area)
        self.assertIsNone(plot.area)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Farm.objects.create(
                farmer=self.other_farmer.farmer_profile,
                name="Zero Area Farm",
                region="Region",
                area_unit="hectare",
                status="ACTIVE",
                total_area=0,
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Plot.objects.create(farm=farm, name="Zero Area Plot", status="ACTIVE", area=0)

    def test_negative_farm_area_is_rejected_by_database(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Farm.objects.create(
                farmer=self.farmer.farmer_profile,
                name="Negative Area Farm",
                region="Region",
                area_unit="hectare",
                status="ACTIVE",
                total_area="-0.01",
            )

    def test_negative_plot_area_is_rejected_by_database(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Plot.objects.create(
                farm=self.farm,
                name="Negative Area Plot",
                status="ACTIVE",
                area="-0.01",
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

    def farm_page_responses(self, farm):
        return (
            self.client.get(reverse("production:dashboard")),
            self.client.get(reverse("production:farm_list")),
            self.client.get(reverse("production:farm_detail", args=(farm.pk,))),
        )

    def test_dashboard_and_farm_list_show_only_current_farmers_records(self):
        own_farm = create_farm(self.farmer)
        create_farm(self.other_farmer, "Private Farm")
        for url in (reverse("production:dashboard"), reverse("production:farm_list")):
            response = self.client.get(url)
            self.assertContains(response, own_farm.name)
            self.assertNotContains(response, "Private Farm")

    def test_town_and_region_render_with_separators_on_farm_pages(self):
        farm = create_farm(self.farmer)

        dashboard, farm_list, detail = self.farm_page_responses(farm)

        for response in (dashboard, farm_list, detail):
            self.assertContains(response, "Town, Region")
        self.assertContains(detail, "Region / Town")

    def test_null_town_renders_region_without_empty_separator(self):
        farm = create_farm(self.farmer)
        farm.town = None
        farm.save(update_fields=["town"])

        for response in self.farm_page_responses(farm):
            self.assertContains(response, "Region")
            self.assertNotContains(response, ", Region")
            self.assertNotContains(response, "Region / ")

    def test_empty_town_renders_region_without_empty_separator(self):
        farm = create_farm(self.farmer)
        farm.town = ""
        farm.save(update_fields=["town"])

        for response in self.farm_page_responses(farm):
            self.assertContains(response, "Region")
            self.assertNotContains(response, ", Region")
            self.assertNotContains(response, "Region / ")

    def test_missing_region_renders_town_without_empty_separator(self):
        farm = create_farm(self.farmer)
        farm.region = ""
        farm.save(update_fields=["region"])

        for response in self.farm_page_responses(farm):
            self.assertContains(response, "Town")
            self.assertNotContains(response, "Town, ")
            self.assertNotContains(response, " / Town")

    def test_empty_location_is_omitted_from_farm_pages(self):
        farm = create_farm(self.farmer)
        farm.region = ""
        farm.town = ""
        farm.save(update_fields=["region", "town"])

        for response in self.farm_page_responses(farm):
            self.assertNotContains(response, ", </div>")
            self.assertNotContains(response, " / </div>")
            self.assertNotContains(response, ">Location</div>")

    def test_positive_farm_area_is_rendered_on_dashboard_list_and_detail(self):
        farm = create_farm(self.farmer)
        farm.total_area = "2.50"
        farm.save(update_fields=["total_area"])

        for url in (
            reverse("production:dashboard"),
            reverse("production:farm_list"),
            reverse("production:farm_detail", args=(farm.pk,)),
        ):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), "2.50 hectare")

    def test_positive_plot_area_is_rendered_in_farm_detail(self):
        farm = create_farm(self.farmer)
        Plot.objects.create(farm=farm, name="Measured Plot", area="1.25", status="ACTIVE")

        response = self.client.get(reverse("production:farm_detail", args=(farm.pk,)))

        self.assertContains(response, "<td>1.25</td>", html=True)

    def test_missing_farm_area_keeps_existing_empty_state_labels(self):
        farm = create_farm(self.farmer)

        self.assertContains(self.client.get(reverse("production:dashboard")), "<strong>—</strong>", html=True)
        self.assertContains(self.client.get(reverse("production:farm_list")), "Area not provided")
        self.assertContains(self.client.get(reverse("production:farm_detail", args=(farm.pk,))), "Not provided")

    def test_missing_plot_area_keeps_existing_empty_state_label(self):
        farm = create_farm(self.farmer)
        Plot.objects.create(farm=farm, name="Unmeasured Plot", area=None, status="ACTIVE")

        response = self.client.get(reverse("production:farm_detail", args=(farm.pk,)))

        self.assertContains(response, "<td>—</td>", html=True)

    def test_farm_create_assigns_authenticated_farmer(self):
        response = self.client.post(reverse("production:farm_create"), {
            "name": "New Farm", "region": "North", "town": "Buea", "area_unit": "hectare", "status": "ACTIVE",
        })
        farm = Farm.objects.get(name="New Farm")
        self.assertEqual(farm.farmer_id, self.farmer.farmer_profile.pk)
        self.assertRedirects(response, reverse("production:farm_detail", args=(farm.pk,)))

    def test_farmer_cannot_post_update_to_another_farm(self):
        foreign_farm = create_farm(self.other_farmer, "Private Farm")
        response = self.client.post(reverse("production:farm_update", args=(foreign_farm.pk,)), {
            "name": "Changed Farm",
            "region": "Changed Region",
            "town": "Changed Town",
            "area_unit": "hectare",
            "status": "ACTIVE",
        })

        self.assertEqual(response.status_code, 404)
        foreign_farm.refresh_from_db()
        self.assertEqual(foreign_farm.name, "Private Farm")
        self.assertEqual(foreign_farm.farmer_id, self.other_farmer.farmer_profile.pk)

    def test_farmer_cannot_post_plot_creation_under_another_farm(self):
        foreign_farm = create_farm(self.other_farmer, "Private Farm")
        response = self.client.post(reverse("production:plot_create", args=(foreign_farm.pk,)), {
            "name": "Unauthorized Plot",
            "area": "1.00",
            "status": "ACTIVE",
        })

        self.assertEqual(response.status_code, 404)
        self.assertFalse(Plot.objects.filter(name="Unauthorized Plot").exists())

    def test_farmer_cannot_post_update_to_another_farmers_plot(self):
        foreign_farm = create_farm(self.other_farmer, "Private Farm")
        foreign_plot = Plot.objects.create(farm=foreign_farm, name="Private Plot", status="ACTIVE")
        response = self.client.post(reverse("production:plot_update", args=(foreign_plot.pk,)), {
            "name": "Changed Plot",
            "area": "1.00",
            "status": "ACTIVE",
        })

        self.assertEqual(response.status_code, 404)
        foreign_plot.refresh_from_db()
        self.assertEqual(foreign_plot.name, "Private Plot")
        self.assertEqual(foreign_plot.farm_id, foreign_farm.pk)

    def test_farm_create_ignores_forged_farmer_identifiers(self):
        response = self.client.post(reverse("production:farm_create"), {
            "name": "Owned Farm",
            "region": "Region",
            "town": "Town",
            "area_unit": "hectare",
            "status": "ACTIVE",
            "farmer": self.other_farmer.farmer_profile.pk,
            "farmer_id": self.other_farmer.farmer_profile.pk,
        })

        farm = Farm.objects.get(name="Owned Farm")
        self.assertRedirects(response, reverse("production:farm_detail", args=(farm.pk,)))
        self.assertEqual(farm.farmer_id, self.farmer.farmer_profile.pk)
        self.assertFalse(Farm.objects.filter(name="Owned Farm", farmer=self.other_farmer.farmer_profile).exists())

    def test_plot_create_ignores_forged_farm_identifiers(self):
        own_farm = create_farm(self.farmer, "Own Farm")
        foreign_farm = create_farm(self.other_farmer, "Private Farm")
        response = self.client.post(reverse("production:plot_create", args=(own_farm.pk,)), {
            "name": "Owned Plot",
            "area": "1.00",
            "status": "ACTIVE",
            "farm": foreign_farm.pk,
            "farm_id": foreign_farm.pk,
        })

        plot = Plot.objects.get(name="Owned Plot")
        self.assertRedirects(response, reverse("production:farm_detail", args=(own_farm.pk,)))
        self.assertEqual(plot.farm_id, own_farm.pk)
        self.assertNotEqual(plot.farm_id, foreign_farm.pk)

    def test_farm_update_ignores_forged_farmer_identifiers(self):
        own_farm = create_farm(self.farmer, "Own Farm")
        response = self.client.post(reverse("production:farm_update", args=(own_farm.pk,)), {
            "name": "Updated Farm",
            "region": "Region",
            "town": "Town",
            "area_unit": "hectare",
            "status": "ACTIVE",
            "farmer": self.other_farmer.farmer_profile.pk,
            "farmer_id": self.other_farmer.farmer_profile.pk,
        })

        self.assertRedirects(response, reverse("production:farm_detail", args=(own_farm.pk,)))
        own_farm.refresh_from_db()
        self.assertEqual(own_farm.name, "Updated Farm")
        self.assertEqual(own_farm.farmer_id, self.farmer.farmer_profile.pk)

    def test_plot_update_ignores_forged_farm_identifiers(self):
        own_farm = create_farm(self.farmer, "Own Farm")
        foreign_farm = create_farm(self.other_farmer, "Private Farm")
        own_plot = Plot.objects.create(farm=own_farm, name="Own Plot", status="ACTIVE")
        response = self.client.post(reverse("production:plot_update", args=(own_plot.pk,)), {
            "name": "Updated Plot",
            "area": "1.00",
            "status": "ACTIVE",
            "farm": foreign_farm.pk,
            "farm_id": foreign_farm.pk,
        })

        self.assertRedirects(response, reverse("production:farm_detail", args=(own_farm.pk,)))
        own_plot.refresh_from_db()
        self.assertEqual(own_plot.name, "Updated Plot")
        self.assertEqual(own_plot.farm_id, own_farm.pk)
        self.assertNotEqual(own_plot.farm_id, foreign_farm.pk)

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
