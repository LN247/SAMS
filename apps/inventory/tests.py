from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import FarmerProfile, Role

from .models import InventoryItem, StockMovement, StockReservation
from .services import (
    add_stock,
    fulfil_reservation,
    release_reservation,
    remove_stock,
    reserve_stock,
)

User = get_user_model()

class InventoryServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            email="farmer@test.com",
            first_name="Test",
            last_name="Farmer",
            role=Role.FARMER,
        )
        self.user.set_password("testpass123")
        self.user.save()

        self.farmer = FarmerProfile.objects.create(
            user=self.user,
            display_name="Test Farm",
        )
        self.item = InventoryItem.objects.create(
            farmer=self.farmer,
            name="Tomatoes",
            category=InventoryItem.Category.PRODUCE,
            unit=InventoryItem.Unit.KG,
            minimum_stock_level=Decimal("10.00"),
        )

    def test_add_stock_increases_total_and_available(self):
        """FR-INV-03"""
        add_stock(
            item=self.item, quantity=100, batch_code="BATCH-001",
            performed_by=self.user, reason="Harvest",
        )
        self.assertEqual(self.item.total_stock, Decimal("100.00"))
        self.assertEqual(self.item.available_stock, Decimal("100.00"))
        self.assertEqual(
            StockMovement.objects.filter(
                movement_type=StockMovement.MovementType.IN
            ).count(), 1,
        )

    def test_reserve_stock_reduces_available_not_total(self):
        """FR-INV-06"""
        add_stock(item=self.item, quantity=100, batch_code="BATCH-001",
                  performed_by=self.user)
        reserve_stock(item=self.item, quantity=30, order_reference="ORDER-1")

        self.assertEqual(self.item.total_stock, Decimal("100.00"))
        self.assertEqual(self.item.reserved_stock, Decimal("30.00"))
        self.assertEqual(self.item.available_stock, Decimal("70.00"))

    def test_oversell_is_blocked(self):
        """FR-INV-05: Cannot reserve or remove more than available."""
        add_stock(item=self.item, quantity=50, batch_code="BATCH-001",
                  performed_by=self.user)
        reserve_stock(item=self.item, quantity=40, order_reference="ORDER-1")

        with self.assertRaises(ValidationError):
            reserve_stock(item=self.item, quantity=20, order_reference="ORDER-2")

        with self.assertRaises(ValidationError):
            remove_stock(item=self.item, quantity=20, performed_by=self.user)

    def test_release_reservation_frees_stock(self):
        """FR-INV-07"""
        add_stock(item=self.item, quantity=100, batch_code="BATCH-001",
                  performed_by=self.user)
        reserve_stock(item=self.item, quantity=30, order_reference="ORDER-1")
        release_reservation(order_reference="ORDER-1")

        self.assertEqual(self.item.available_stock, Decimal("100.00"))
        self.assertEqual(
            StockReservation.objects.get(order_reference="ORDER-1").status,
            StockReservation.Status.RELEASED,
        )

    def test_fulfil_reservation_deducts_stock_permanently(self):
        """FR-INV-08"""
        add_stock(item=self.item, quantity=100, batch_code="BATCH-001",
                  performed_by=self.user)
        reserve_stock(item=self.item, quantity=30, order_reference="ORDER-1")
        fulfil_reservation(order_reference="ORDER-1", performed_by=self.user)

        self.assertEqual(self.item.total_stock, Decimal("70.00"))
        self.assertEqual(self.item.available_stock, Decimal("70.00"))
        self.assertEqual(
            StockReservation.objects.get(order_reference="ORDER-1").status,
            StockReservation.Status.FULFILLED,
        )

    def test_low_stock_alert_flag(self):
        """FR-INV-09"""
        add_stock(item=self.item, quantity=15, batch_code="BATCH-001",
                  performed_by=self.user)
        self.assertFalse(self.item.is_low_stock)

        remove_stock(item=self.item, quantity=10, performed_by=self.user,
                     reason="Spoilage")
        self.assertTrue(self.item.is_low_stock)