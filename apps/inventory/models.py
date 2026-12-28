"""
Inventory and Resource Management for SAMS.

Owned by Fang / Emmanuel. Implements FR-INV-01 to FR-INV-10.
Stock is owned by a FarmerProfile. Available stock is never stored
directly; it is calculated as total stock minus reserved stock.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, Sum

class InventoryItem(models.Model):
    """A type of produce, input, or resource held by a farmer. FR-INV-01, FR-INV-02."""

    class Category(models.TextChoices):
        PRODUCE = "PRODUCE", "Produce"
        INPUT = "INPUT", "Farm input"
        RESOURCE = "RESOURCE", "Resource / equipment"

    class Unit(models.TextChoices):
        KG = "KG", "Kilograms"
        BAG = "BAG", "Bags"
        LITRE = "LITRE", "Litres"
        PIECE = "PIECE", "Pieces"
        CRATE = "CRATE", "Crates"

    item_id = models.BigAutoField(primary_key=True)
    farmer = models.ForeignKey(
        "accounts.FarmerProfile",
        on_delete=models.PROTECT,
        related_name="inventory_items",
    )
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=10, choices=Category.choices)
    unit = models.CharField(max_length=10, choices=Unit.choices)
    minimum_stock_level = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00"),
        help_text="Alert threshold for low stock (FR-INV-09).",
    )
    is_active = models.BooleanField(default=True, db_default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "inventory_items"
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(minimum_stock_level__gte=0),
                name="chk_inventory_min_stock_gte_0",
            ),
            models.UniqueConstraint(
                fields=["farmer", "name", "unit"],
                name="uq_inventory_farmer_name_unit",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.unit}) - {self.farmer.display_name}"

    @property
    def total_stock(self):
        """Total physical stock from all batches."""
        result = self.batches.aggregate(total=Sum("quantity_remaining"))
        return result["total"] or Decimal("0.00")

    @property
    def reserved_stock(self):
        """Stock promised to active Marketplace orders."""
        result = self.reservations.filter(
            status=StockReservation.Status.ACTIVE
        ).aggregate(total=Sum("quantity_reserved"))
        return result["total"] or Decimal("0.00")

    @property
    def available_stock(self):
        """FR-INV-05, FR-INV-06: Available = Total - Reserved. Never negative in valid data."""
        return self.total_stock - self.reserved_stock

    @property
    def is_low_stock(self):
        return self.available_stock <= self.minimum_stock_level

class ProduceBatch(models.Model):
    """One harvest / purchase lot of an item. Supports harvest-to-stock integration."""

    batch_id = models.BigAutoField(primary_key=True)
    item = models.ForeignKey(
        InventoryItem, on_delete=models.PROTECT, related_name="batches"
    )
    batch_code = models.CharField(max_length=50, unique=True)
    quantity_received = models.DecimalField(max_digits=12, decimal_places=2)
    quantity_remaining = models.DecimalField(max_digits=12, decimal_places=2)
    harvest_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    # Chris (Production) will link this properly once his model is merged.
    # Stored as a reference for now to avoid a broken foreign key.
    source_reference = models.CharField(
        max_length=100, null=True, blank=True,
        help_text="e.g. production cycle / harvest ID from Production module.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "produce_batches"
        ordering = ["expiry_date", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity_received__gt=0),
                name="chk_batch_qty_received_gt_0",
            ),
            models.CheckConstraint(
                condition=Q(quantity_remaining__gte=0),
                name="chk_batch_qty_remaining_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(quantity_remaining__lte=models.F("quantity_received")),
                name="chk_batch_remaining_lte_received",
            ),
        ]

    def __str__(self):
        return f"{self.batch_code}: {self.item.name} ({self.quantity_remaining} {self.item.unit})"

    def clean(self):
        super().clean()
        if self.expiry_date and self.harvest_date and self.expiry_date < self.harvest_date:
            raise ValidationError({"expiry_date": "Expiry date cannot be before harvest date."})

class StockMovement(models.Model):
    """Immutable audit record of every stock change. FR-INV-03, FR-INV-04."""

    class MovementType(models.TextChoices):
        IN = "IN", "Stock in"
        OUT = "OUT", "Stock out"
        ADJUSTMENT = "ADJUSTMENT", "Adjustment"

    movement_id = models.BigAutoField(primary_key=True)
    item = models.ForeignKey(
        InventoryItem, on_delete=models.PROTECT, related_name="movements"
    )
    batch = models.ForeignKey(
        ProduceBatch, on_delete=models.PROTECT,
        related_name="movements", null=True, blank=True,
    )
    movement_type = models.CharField(max_length=10, choices=MovementType.choices)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=200)
    reference_id = models.CharField(
        max_length=100, null=True, blank=True,
        help_text="Harvest ID, order ID, or other cross-module reference.",
    )
    performed_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="stock_movements"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "stock_movements"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="chk_movement_qty_gt_0",
            ),
        ]

    def __str__(self):
        return f"{self.movement_type} {self.quantity} {self.item.unit} - {self.item.name}"

class StockReservation(models.Model):
    """Stock reserved for a Marketplace order. FR-INV-06, FR-INV-07, FR-INV-08."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        RELEASED = "RELEASED", "Released"
        FULFILLED = "FULFILLED", "Fulfilled"

    reservation_id = models.BigAutoField(primary_key=True)
    item = models.ForeignKey(
        InventoryItem, on_delete=models.PROTECT, related_name="reservations"
    )
    # Njoya (Marketplace) will link this to Order once that model is merged.
    order_reference = models.CharField(max_length=100, db_index=True)
    quantity_reserved = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.ACTIVE
    )
    reserved_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "stock_reservations"
        ordering = ["-reserved_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity_reserved__gt=0),
                name="chk_reservation_qty_gt_0",
            ),
        ]

    def __str__(self):
        return f"Reservation {self.order_reference}: {self.quantity_reserved} {self.item.unit} ({self.status})"