"""
Core account entities of SAMS: User, FarmerProfile and BuyerProfile.

Implements the approved database design (Member 3 data dictionary, tables
`users`, `farmer_profiles`, `buyer_profiles`). Table and column names follow
the design exactly so the code, the ERD and the data dictionary agree.
"""

from django.contrib.auth.base_user import AbstractBaseUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .managers import UserManager


class Role(models.TextChoices):
    """The three agreed roles. Every account has exactly one (BR-01)."""

    FARMER = "FARMER", "Farmer"
    BUYER = "BUYER", "Buyer"
    ADMIN = "ADMIN", "Administrator"


class User(AbstractBaseUser):
    """Every person who can sign in. Signs in with e-mail; one role per account."""

    user_id = models.BigAutoField(primary_key=True)
    email = models.EmailField("e-mail address", max_length=254, unique=True,
                              help_text="Login identifier; stored in lower case.")
    # Django's hashed-password field, stored in the column named in the design.
    password = models.CharField("password", max_length=128, db_column="password_hash")
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=20, unique=True, null=True, blank=True,
                                    help_text="International format, e.g. +237 6XX XXX XXX.")
    role = models.CharField(max_length=10, choices=Role.choices,
                            help_text="Determines which SAMS features the user may access.")
    is_active = models.BooleanField(default=True, db_default=True,
                                    help_text="Untick to deactivate the account. Accounts are deactivated, never deleted.")
    date_joined = models.DateTimeField(default=timezone.now)
    # last_login (nullable) is inherited from AbstractBaseUser.

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]  # role is set by the manager

    class Meta:
        db_table = "users"
        ordering = ["email"]
        verbose_name = "user"
        verbose_name_plural = "users"
        constraints = [
            models.CheckConstraint(condition=Q(role__in=Role.values), name="chk_users_role"),
        ]

    def __str__(self):
        return f"{self.get_full_name()} <{self.email}> ({self.get_role_display()})"

    # -- normalisation and role protection -------------------------------------
    ROLE_CHANGE_ERROR = ("The role of an existing account cannot be changed: it would leave a wrong or missing "
                         "profile. Someone who needs another role uses a separate account (assumption A-01).")

    def _role_changed(self):
        """True if this is an existing user whose role differs from the one stored in the database."""
        if self._state.adding or self.pk is None:
            return False
        stored = type(self).objects.filter(pk=self.pk).values_list("role", flat=True).first()
        return stored is not None and stored != self.role

    def clean(self):
        super().clean()
        self.email = self.__class__.objects.normalize_email(self.email).lower()
        if not self.phone_number:
            self.phone_number = None
        if self._role_changed():
            raise ValidationError({"role": self.ROLE_CHANGE_ERROR})

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        # e.g. login only updates last_login; no need to check the role then
        if (update_fields is None or "role" in update_fields) and self._role_changed():
            raise ValidationError({"role": self.ROLE_CHANGE_ERROR})
        self.email = (self.email or "").strip().lower()
        if not self.phone_number:
            self.phone_number = None  # several users may have no phone; '' would clash on UNIQUE
        super().save(*args, **kwargs)

    # -- names -----------------------------------------------------------------
    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def get_short_name(self):
        return self.first_name

    # -- roles -----------------------------------------------------------------
    @property
    def is_farmer(self):
        return self.role == Role.FARMER

    @property
    def is_buyer(self):
        return self.role == Role.BUYER

    @property
    def is_administrator(self):
        return self.role == Role.ADMIN

    # Django Admin and Django's auth framework expect these attributes. In SAMS
    # they are *derived from the role* instead of being separate columns, so the
    # role remains the single source of truth for access.
    @property
    def is_staff(self):
        return self.role == Role.ADMIN

    @property
    def is_superuser(self):
        return self.role == Role.ADMIN

    def has_perm(self, perm, obj=None):
        """Only active administrators hold Django Admin permissions."""
        return self.is_active and self.role == Role.ADMIN

    def has_perms(self, perm_list, obj=None):
        return all(self.has_perm(p, obj) for p in perm_list)

    def has_module_perms(self, app_label):
        return self.is_active and self.role == Role.ADMIN


class FarmerProfile(models.Model):
    """Farmer details for a FARMER user; owns all private farm and financial records."""

    farmer_id = models.BigAutoField(primary_key=True)
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="farmer_profile",
                                limit_choices_to={"role": Role.FARMER})
    display_name = models.CharField(max_length=150, help_text="Public name shown on produce listings.")
    region = models.CharField(max_length=100, null=True, blank=True)
    town = models.CharField(max_length=100, null=True, blank=True)
    bio = models.TextField(null=True, blank=True, help_text="Short public description of the farmer.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "farmer_profiles"
        ordering = ["display_name"]
        verbose_name = "farmer profile"

    def __str__(self):
        return self.display_name

    def clean(self):
        super().clean()
        if self.user_id and self.user.role != Role.FARMER:
            raise ValidationError({"user": "A farmer profile can only belong to a user with the FARMER role (BR-01)."})


class BuyerType(models.TextChoices):
    INDIVIDUAL = "INDIVIDUAL", "Individual"
    BUSINESS = "BUSINESS", "Business"


class BuyerProfile(models.Model):
    """Buyer details for a BUYER user; required before an order can be placed."""

    buyer_id = models.BigAutoField(primary_key=True)
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="buyer_profile",
                                limit_choices_to={"role": Role.BUYER})
    buyer_type = models.CharField(max_length=10, choices=BuyerType.choices, default=BuyerType.INDIVIDUAL,
                                  db_default=BuyerType.INDIVIDUAL)
    business_name = models.CharField(max_length=150, null=True, blank=True,
                                     help_text="Required when the buyer is a business.")
    default_delivery_address = models.TextField(null=True, blank=True)
    town = models.CharField(max_length=100, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "buyer_profiles"
        ordering = ["user__email"]
        verbose_name = "buyer profile"
        constraints = [
            models.CheckConstraint(condition=Q(buyer_type__in=BuyerType.values), name="chk_buyer_profiles_buyer_type"),
            models.CheckConstraint(
                condition=~Q(buyer_type=BuyerType.BUSINESS) | (Q(business_name__isnull=False) & ~Q(business_name="")),
                name="chk_buyer_business_name",
            ),
        ]

    def __str__(self):
        return self.business_name or self.user.get_full_name()

    def clean(self):
        super().clean()
        errors = {}
        if self.user_id and self.user.role != Role.BUYER:
            errors["user"] = "A buyer profile can only belong to a user with the BUYER role (BR-01)."
        if self.buyer_type == BuyerType.BUSINESS and not self.business_name:
            errors["business_name"] = "A business buyer must have a business name."
        if errors:
            raise ValidationError(errors)
