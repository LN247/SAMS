from django import forms

from .models import Farm, Plot


class FarmForm(forms.ModelForm):
    class Meta:
        model = Farm
        exclude = ("farm_id", "farmer", "created_at", "updated_at")
        widgets = {
            "location_description": forms.Textarea(attrs={"rows": 3}),
            "latitude": forms.NumberInput(attrs={"step": "any", "min": "-90", "max": "90"}),
            "longitude": forms.NumberInput(attrs={"step": "any", "min": "-180", "max": "180"}),
            "total_area": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_name(self):
        name = self.cleaned_data["name"]
        farmer_id = self.instance.farmer_id
        if farmer_id is not None:
            farms = Farm.objects.filter(farmer_id=farmer_id, name=name)
            if self.instance.pk:
                farms = farms.exclude(pk=self.instance.pk)
            if farms.exists():
                raise forms.ValidationError("You already have a farm with this name.")
        return name


class PlotForm(forms.ModelForm):
    class Meta:
        model = Plot
        exclude = ("plot_id", "farm", "created_at")
        widgets = {"area": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_name(self):
        name = self.cleaned_data["name"]
        farm_id = self.instance.farm_id
        if farm_id is not None:
            plots = Plot.objects.filter(farm_id=farm_id, name=name)
            if self.instance.pk:
                plots = plots.exclude(pk=self.instance.pk)
            if plots.exists():
                raise forms.ValidationError("This farm already has a plot with this name.")
        return name
