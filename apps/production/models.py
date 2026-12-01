from django.db import models
from django.db.models import PROTECT

from apps.accounts.models import FarmerProfile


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
    town = models.CharField(max_length=100)
    location_description = models.TextField(null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    total_area = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    area_unit = models.CharField(max_length=15)
    status = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "farms"
        ordering = ["name", "farm_id"]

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
    status = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "plots"
        ordering = ["name", "plot_id"]

    def __str__(self):
        return self.name
