"""
Inventory service layer for SAMS.

All stock changes go through these functions. Implements:
- FR-INV-03: stock-in from harvests / purchases
- FR-INV-04: stock-out for sales, spoilage, internal use
- FR-INV-05: prevent negative stock / overselling
- FR-INV-06: reserve stock for a Marketplace order
- FR-INV-07: release reservation on order cancellation
- FR-INV-08: fulfil reservation on order completion

Every function runs in a database transaction and locks the item row
with select_for_update(), so two buyers cannot reserve the same stock
at the same time.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import InventoryItem, ProduceBatch, StockMovement, StockReservation

def _validate_quantity(quantity):
    quantity = Decimal(str(quantity))
    if quantity <= 0:
        raise ValidationError("Quantity must be greater than zero.")
    return quantity

def _get_locked_item(item_id):
    return InventoryItem.objects.select_for_update().get(pk=item_id, is_active=True)

@transaction.atomic
def add_stock(*, item, quantity, batch_code, performed_by, reason="Stock in",
              reference_id=None, harvest_date=None, expiry_date=None,
              source_reference=None):
    """FR-INV-03: Add a new batch and record a stock-in movement."""
    quantity = _validate_quantity(quantity)
    locked_item = _get_locked_item(item.pk)

    batch = ProduceBatch.objects.create(
        item=locked_item,
        batch_code=batch_code,
        quantity_received=quantity,
        quantity_remaining=quantity,
        harvest_date=harvest_date,
        expiry_date=expiry_date,
        source_reference=source_reference,
    )
    StockMovement.objects.create(
        item=locked_item,
        batch=batch,
        movement_type=StockMovement.MovementType.IN,
        quantity=quantity,
        reason=reason,
        reference_id=reference_id,
        performed_by=performed_by,
    )
    return batch

@transaction.atomic
def remove_stock(*, item, quantity, performed_by, reason="Stock out",
                 reference_id=None):
    """FR-INV-04, FR-INV-05: Remove stock, oldest expiry first (FIFO/FEFO)."""
    quantity = _validate_quantity(quantity)
    locked_item = _get_locked_item(item.pk)

    if quantity > locked_item.available_stock:
        raise ValidationError(
            f"Insufficient available stock. Available: {locked_item.available_stock} "
            f"{locked_item.unit}, requested: {quantity} {locked_item.unit}."
        )

    _deduct_from_batches(locked_item, quantity)

    return StockMovement.objects.create(
        item=locked_item,
        movement_type=StockMovement.MovementType.OUT,
        quantity=quantity,
        reason=reason,
        reference_id=reference_id,
        performed_by=performed_by,
    )

def _deduct_from_batches(item, quantity):
    """Deduct from batches with earliest expiry first. Caller must hold the lock."""
    remaining_to_deduct = quantity
    batches = (
        item.batches.select_for_update()
        .filter(quantity_remaining__gt=0)
        .order_by("expiry_date", "created_at")
    )
    for batch in batches:
        if remaining_to_deduct <= 0:
            break
        deducted = min(batch.quantity_remaining, remaining_to_deduct)
        batch.quantity_remaining -= deducted
        batch.save(update_fields=["quantity_remaining"])
        remaining_to_deduct -= deducted

    if remaining_to_deduct > 0:
        # Should never happen if available_stock was checked under lock.
        raise ValidationError("Insufficient physical stock in batches.")

@transaction.atomic
def reserve_stock(*, item, quantity, order_reference):
    """FR-INV-06, FR-INV-05: Reserve stock for a Marketplace order."""
    quantity = _validate_quantity(quantity)
    locked_item = _get_locked_item(item.pk)

    if quantity > locked_item.available_stock:
        raise ValidationError(
            f"Cannot reserve {quantity} {locked_item.unit}. "
            f"Only {locked_item.available_stock} {locked_item.unit} available."
        )

    return StockReservation.objects.create(
        item=locked_item,
        order_reference=str(order_reference),
        quantity_reserved=quantity,
        status=StockReservation.Status.ACTIVE,
    )

@transaction.atomic
def release_reservation(*, order_reference):
    """FR-INV-07: Release all active reservations for a cancelled order."""
    reservations = StockReservation.objects.select_for_update().filter(
        order_reference=str(order_reference),
        status=StockReservation.Status.ACTIVE,
    )
    count = reservations.update(
        status=StockReservation.Status.RELEASED,
        updated_at=timezone.now(),
    )
    return count

@transaction.atomic
def fulfil_reservation(*, order_reference, performed_by):
    """FR-INV-08: Permanently deduct reserved stock for a completed order."""
    reservations = list(
        StockReservation.objects.select_for_update()
        .select_related("item")
        .filter(
            order_reference=str(order_reference),
            status=StockReservation.Status.ACTIVE,
        )
    )
    if not reservations:
        raise ValidationError(f"No active reservation found for order {order_reference}.")

    for reservation in reservations:
        locked_item = _get_locked_item(reservation.item.pk)
        _deduct_from_batches(locked_item, reservation.quantity_reserved)
        StockMovement.objects.create(
            item=locked_item,
            movement_type=StockMovement.MovementType.OUT,
            quantity=reservation.quantity_reserved,
            reason="Order fulfilled",
            reference_id=str(order_reference),
            performed_by=performed_by,
        )
        reservation.status = StockReservation.Status.FULFILLED
        reservation.save(update_fields=["status", "updated_at"])

    return len(reservations)