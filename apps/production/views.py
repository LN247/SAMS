from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.models import Role
from apps.accounts.permissions import farmer_required

from .forms import FarmForm, PlotForm
from .models import Farm, Plot


def _farmer_profile(user):
    if not user.is_active or user.role != Role.FARMER:
        raise PermissionDenied
    profile = getattr(user, "farmer_profile", None)
    if profile is None:
        raise PermissionDenied("Your farmer profile is missing. Contact the administrator.")
    return profile


def welcome(request):
    if request.user.is_authenticated:
        if request.user.role == Role.FARMER:
            return redirect("production:dashboard")
        return redirect("accounts:home")
    return render(request, "production/welcome.html")


@farmer_required
def dashboard(request):
    profile = _farmer_profile(request.user)
    farms = list(Farm.objects.filter(farmer=profile).annotate(plot_count=Count("plots")))
    return render(request, "production/dashboard.html", {
        "farms": farms,
        "farm_count": len(farms),
        "plot_count": sum(farm.plot_count for farm in farms),
    })


@farmer_required
def farm_list(request):
    profile = _farmer_profile(request.user)
    farms = Farm.objects.filter(farmer=profile).annotate(plot_count=Count("plots"))
    return render(request, "production/farm_list.html", {"farms": farms})


@farmer_required
def farm_create(request):
    profile = _farmer_profile(request.user)
    form = FarmForm(request.POST or None, instance=Farm(farmer=profile))
    if request.method == "POST" and form.is_valid():
        farm = form.save(commit=False)
        farm.farmer = profile
        farm.save()
        return redirect("production:farm_detail", pk=farm.pk)
    return render(request, "production/farm_form.html", {"form": form, "page_title": "Register a farm"})


@farmer_required
def farm_update(request, pk):
    profile = _farmer_profile(request.user)
    farm = get_object_or_404(Farm, pk=pk, farmer=profile)
    form = FarmForm(request.POST or None, instance=farm)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("production:farm_detail", pk=farm.pk)
    return render(request, "production/farm_form.html", {"form": form, "farm": farm, "page_title": "Edit farm"})


@farmer_required
def farm_detail(request, pk):
    profile = _farmer_profile(request.user)
    farm = get_object_or_404(Farm.objects.annotate(plot_count=Count("plots")), pk=pk, farmer=profile)
    return render(request, "production/farm_detail.html", {"farm": farm, "plots": farm.plots.all()})


@farmer_required
def plot_create(request, farm_id):
    profile = _farmer_profile(request.user)
    farm = get_object_or_404(Farm, pk=farm_id, farmer=profile)
    form = PlotForm(request.POST or None, instance=Plot(farm=farm))
    if request.method == "POST" and form.is_valid():
        plot = form.save(commit=False)
        plot.farm = farm
        plot.save()
        return redirect("production:farm_detail", pk=farm.pk)
    return render(request, "production/plot_form.html", {"form": form, "farm": farm, "page_title": "Add a plot"})


@farmer_required
def plot_update(request, pk):
    profile = _farmer_profile(request.user)
    plot = get_object_or_404(Plot.objects.select_related("farm"), pk=pk, farm__farmer=profile)
    form = PlotForm(request.POST or None, instance=plot)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("production:farm_detail", pk=plot.farm_id)
    return render(request, "production/plot_form.html", {"form": form, "farm": plot.farm, "plot": plot, "page_title": "Edit plot"})
