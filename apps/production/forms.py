from django import forms

from .models import Farm, Plot


class FarmForm(forms.ModelForm):
    class Meta:
        model = Farm
        exclude = ("farm_id", "farmer", "created_at", "updated_at")
        widgets = {
            "location_description": forms.Textarea(attrs={"rows": 3}),
            "latitude": forms.NumberInput(attrs={"step": "any"}),
            "longitude": forms.NumberInput(attrs={"step": "any"}),
            "total_area": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class PlotForm(forms.ModelForm):
    class Meta:
        model = Plot
        exclude = ("plot_id", "farm", "created_at")
        widgets = {"area": forms.NumberInput(attrs={"step": "0.01", "min": "0"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
