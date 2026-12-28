from django.contrib import admin

from .models import Farm, Plot


@admin.register(Farm)
class FarmAdmin(admin.ModelAdmin):
    list_display = ("name", "farmer", "town", "region", "status")
    list_filter = ("region", "status")
    search_fields = ("name", "farmer__display_name", "town", "region")
    readonly_fields = ("farm_id", "created_at", "updated_at")


@admin.register(Plot)
class PlotAdmin(admin.ModelAdmin):
    list_display = ("name", "farm", "area", "soil_type", "status")
    list_filter = ("status", "soil_type")
    search_fields = ("name", "farm__name")
    readonly_fields = ("plot_id", "created_at")
