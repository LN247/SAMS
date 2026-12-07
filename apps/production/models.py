from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import PROTECT

from apps.accounts.models import FarmerProfile


class FarmStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    INACTIVE = "INACTIVE", "Inactive"


class PlotStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    FALLOW = "FALLOW", "Fallow"
    INACTIVE = "INACTIVE", "Inactive"


class Farm(models.Model):
    farm_id = models.BigAutoField(primary_key=True)
    farmer = models.ForeignKey(
        FarmerProfile,
        on_delete=PROTECT,
        related_name="farms",
        db_column="farmer_id",
    )
    name = models.CharField(max_length=150)
    region = models.CharField(max_length=100)
    town = models.CharField(max_length=100, null=True, blank=True)
    location_description = models.TextField(null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    total_area = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    area_unit = models.CharField(max_length=15)
    status = models.CharField(max_length=10, choices=FarmStatus.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "farms"
        ordering = ["name", "farm_id"]
        constraints = [
            models.UniqueConstraint(fields=["farmer", "name"], name="uq_farm_farmer_name"),
            models.CheckConstraint(
                condition=models.Q(total_area__isnull=True) | models.Q(total_area__gt=0),
                name="ck_farm_total_area_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=FarmStatus.values),
                name="ck_farm_status_allowed",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.total_area is not None and self.total_area <= Decimal("0"):
            errors["total_area"] = "Farm area must be greater than zero."
        if self.latitude is not None and not Decimal("-90") <= self.latitude <= Decimal("90"):
            errors["latitude"] = "Latitude must be between -90 and 90 degrees."
        if self.longitude is not None and not Decimal("-180") <= self.longitude <= Decimal("180"):
            errors["longitude"] = "Longitude must be between -180 and 180 degrees."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return self.name


class Plot(models.Model):
    plot_id = models.BigAutoField(primary_key=True)
    farm = models.ForeignKey(
        Farm,
        on_delete=PROTECT,
        related_name="plots",
        db_column="farm_id",
    )
    name = models.CharField(max_length=100)
    area = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    soil_type = models.CharField(max_length=50, null=True, blank=True)
    status = models.CharField(max_length=10, choices=PlotStatus.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "plots"
        ordering = ["name", "plot_id"]
        constraints = [
            models.UniqueConstraint(fields=["farm", "name"], name="uq_plot_farm_name"),
            models.CheckConstraint(
                condition=models.Q(area__isnull=True) | models.Q(area__gt=0),
                name="ck_plot_area_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PlotStatus.values),
                name="ck_plot_status_allowed",
            ),
        ]

    def clean(self):
        super().clean()
        if self.area is not None and self.area <= Decimal("0"):
            raise ValidationError({"area": "Plot area must be greater than zero."})

    def __str__(self):
        return self.name
