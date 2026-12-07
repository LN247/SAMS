from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

from .models import BuyerType, Role


class SignUpForm(forms.Form):
    ROLE_CHOICES = ((Role.FARMER, "Farmer"), (Role.BUYER, "Buyer"))

    first_name = forms.CharField(max_length=100)
    last_name = forms.CharField(max_length=100)
    email = forms.EmailField(max_length=254)
    phone_number = forms.CharField(max_length=20, required=False)
    role = forms.ChoiceField(choices=ROLE_CHOICES)
    password = forms.CharField(widget=forms.PasswordInput, strip=False)
    password_confirm = forms.CharField(label="Confirm password", widget=forms.PasswordInput, strip=False)
    display_name = forms.CharField(max_length=150, required=False, label="Farmer display name")
    region = forms.CharField(max_length=100, required=False)
    town = forms.CharField(max_length=100, required=False)
    bio = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    buyer_type = forms.ChoiceField(choices=BuyerType.choices, required=False)
    business_name = forms.CharField(max_length=150, required=False)
    default_delivery_address = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
        self.fields["role"].widget.attrs["class"] = "form-select"
        self.fields["buyer_type"].widget.attrs["class"] = "form-select"

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirm = cleaned.get("password_confirm")
        if password and confirm and password != confirm:
            self.add_error("password_confirm", "The passwords do not match.")
        if password:
            user = get_user_model()(
                email=cleaned.get("email", ""),
                first_name=cleaned.get("first_name", ""),
                last_name=cleaned.get("last_name", ""),
            )
            validate_password(password, user=user)
        if cleaned.get("role") == Role.FARMER and not cleaned.get("display_name", "").strip():
            self.add_error("display_name", "Enter the name to use for your farmer profile.")
        if cleaned.get("role") == Role.BUYER:
            if not cleaned.get("buyer_type"):
                self.add_error("buyer_type", "Select a buyer type.")
            if cleaned.get("buyer_type") == BuyerType.BUSINESS and not cleaned.get("business_name", "").strip():
                self.add_error("business_name", "A business buyer must provide a business name.")
        return cleaned
