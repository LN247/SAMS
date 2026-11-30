from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group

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


class FarmerProfileInline(admin.StackedInline):
    model = FarmerProfile
    can_delete = False
    extra = 1
    max_num = 1
    fields = ("display_name", "region", "town", "bio")


class BuyerProfileInline(admin.StackedInline):
    model = BuyerProfile
    can_delete = False
    extra = 1
    max_num = 1
    fields = ("buyer_type", "business_name", "town", "default_delivery_address")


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
                             "description": "The role decides what the user can do in SAMS. Only ADMIN users can open this admin site."}),
        ("Dates", {"fields": ("date_joined", "last_login")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",),
                "fields": ("email", "first_name", "last_name", "phone_number", "role", "usable_password", "password1", "password2")}),
    )

    def get_inlines(self, request, obj):
        # Show the profile that matches the user's role (BR-01).
        if obj is None:
            return []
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
