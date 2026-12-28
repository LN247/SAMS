from django.contrib import admin

from .models import InventoryItem, ProduceBatch, StockMovement, StockReservation

@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ["name", "farmer", "category", "unit", "minimum_stock_level", "is_active"]
    list_filter = ["category", "unit", "is_active"]
    search_fields = ["name", "farmer__display_name"]

@admin.register(ProduceBatch)
class ProduceBatchAdmin(admin.ModelAdmin):
    list_display = ["batch_code", "item", "quantity_received", "quantity_remaining", "expiry_date"]
    list_filter = ["item__category"]
    search_fields = ["batch_code", "item__name"]

@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ["movement_type", "item", "quantity", "reason", "performed_by", "created_at"]
    list_filter = ["movement_type", "created_at"]
    search_fields = ["item__name", "reference_id"]

@admin.register(StockReservation)
class StockReservationAdmin(admin.ModelAdmin):
    list_display = ["order_reference", "item", "quantity_reserved", "status", "reserved_at"]
    list_filter = ["status"]
    search_fields = ["order_reference", "item__name"]