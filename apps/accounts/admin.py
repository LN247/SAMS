from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet

from .models import BuyerProfile, FarmerProfile, Role, User

admin.site.site_header = "SAMS Administration"
admin.site.site_title = "SAMS Admin"
admin.site.index_title = "Accounts and system administration"

# SAMS controls access by role (FARMER / BUYER / ADMIN), not by Django groups,
# so the Groups screen is hidden to avoid a second, unofficial role system.
admin.site.unregister(Group)


class NoDeleteMixin:
    """Accounts are deactivated, never deleted (BR-20)."""

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


class SAMSUserCreationForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ("email", "first_name", "last_name", "phone_number", "role")


class SAMSUserChangeForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"


class RoleProfileFormSet(BaseInlineFormSet):
    """
    Keeps profile and role in step (BR-01): the profile that matches the user's
    role must be filled in, and the other profile must stay empty.
    """

    required_role = None
    label = "profile"

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        present = [f for f in self.forms
                   if getattr(f, "cleaned_data", None) and not f.cleaned_data.get("DELETE")
                   and (f.instance.pk or f.has_changed())]
        role = self.instance.role
        if role == self.required_role and not present:
            raise ValidationError(f"A {Role(role).label.lower()} account needs a {self.label}. Fill in the {self.label} section.")
        if role != self.required_role and present:
            who = Role(role).label.lower() if role in Role.values else "this"
            raise ValidationError(f"A {who} account cannot have a {self.label}. Leave the {self.label} section empty.")


class FarmerProfileFormSet(RoleProfileFormSet):
    required_role = Role.FARMER
    label = "farmer profile"


class BuyerProfileFormSet(RoleProfileFormSet):
    required_role = Role.BUYER
    label = "buyer profile"


class FarmerProfileInline(admin.StackedInline):
    model = FarmerProfile
    formset = FarmerProfileFormSet
    can_delete = False
    extra = 1
    max_num = 1
    fields = ("display_name", "region", "town", "bio")
    verbose_name = "farmer profile (fill in only for a FARMER)"


class BuyerProfileInline(admin.StackedInline):
    model = BuyerProfile
    formset = BuyerProfileFormSet
    can_delete = False
    extra = 1
    max_num = 1
    fields = ("buyer_type", "business_name", "town", "default_delivery_address")
    verbose_name = "buyer profile (fill in only for a BUYER)"


@admin.register(User)
class UserAdmin(NoDeleteMixin, DjangoUserAdmin):
    add_form = SAMSUserCreationForm
    form = SAMSUserChangeForm
    list_display = ("email", "first_name", "last_name", "role", "phone_number", "is_active", "date_joined", "last_login")
    list_filter = ("role", "is_active")
    search_fields = ("email", "first_name", "last_name", "phone_number")
    ordering = ("email",)
    readonly_fields = ("user_id", "date_joined", "last_login")
    filter_horizontal = ()
    fieldsets = (
        (None, {"fields": ("user_id", "email", "password")}),
        ("Personal details", {"fields": ("first_name", "last_name", "phone_number")}),
        ("Role and access", {"fields": ("role", "is_active"),
                             "description": "The role decides what the user can do in SAMS and is fixed when the account is created. Only ADMIN users can open this admin site."}),
        ("Dates", {"fields": ("date_joined", "last_login")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",),
                "fields": ("email", "first_name", "last_name", "phone_number", "role", "usable_password", "password1", "password2")}),
    )

    add_form_template = "admin/accounts/user/add_form.html"

    def get_readonly_fields(self, request, obj=None):
        # The role is chosen once, when the account is created (see User.ROLE_CHANGE_ERROR).
        ro = super().get_readonly_fields(request, obj)
        return (*ro, "role") if obj is not None else ro

    def get_inlines(self, request, obj):
        # Adding: show both profile sections; the formsets require the one that matches the role.
        # Changing: show only the profile that matches the user's role (BR-01).
        if obj is None:
            return [FarmerProfileInline, BuyerProfileInline]
        if obj.role == Role.FARMER:
            return [FarmerProfileInline]
        if obj.role == Role.BUYER:
            return [BuyerProfileInline]
        return []


@admin.register(FarmerProfile)
class FarmerProfileAdmin(NoDeleteMixin, admin.ModelAdmin):
    list_display = ("display_name", "user", "region", "town", "created_at")
    list_filter = ("region",)
    search_fields = ("display_name", "user__email", "town")
    readonly_fields = ("farmer_id", "created_at", "updated_at")
    autocomplete_fields = ("user",)


@admin.register(BuyerProfile)
class BuyerProfileAdmin(NoDeleteMixin, admin.ModelAdmin):
    list_display = ("__str__", "user", "buyer_type", "town", "created_at")
    list_filter = ("buyer_type",)
    search_fields = ("business_name", "user__email", "user__first_name", "user__last_name", "town")
    readonly_fields = ("buyer_id", "created_at", "updated_at")
    autocomplete_fields = ("user",)
