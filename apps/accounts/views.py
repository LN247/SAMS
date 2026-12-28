from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import IntegrityError
from django.shortcuts import redirect, render
from django.urls import reverse

from .forms import EmailAuthenticationForm
from .models import BuyerType, Role
from .registration_forms import SignUpForm
from .services import register_buyer, register_farmer


class SAMSLoginView(LoginView):
    """SAMS sign-in page for every role (UC-02). Signed-in users are sent straight on."""

    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True

    def get_default_redirect_url(self):
        if self.request.user.is_farmer:
            return reverse("production:dashboard")
        return reverse("accounts:home")


@login_required
def home(request):
    """Landing page after sign-in; shows the area that matches the user's role."""
    return render(request, "accounts/home.html")


def sign_up(request):
    if request.user.is_authenticated:
        destination = "production:dashboard" if request.user.is_farmer else "accounts:home"
        return redirect(destination)
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            if data["role"] == Role.FARMER:
                user = register_farmer(
                    email=data["email"], password=data["password"], first_name=data["first_name"],
                    last_name=data["last_name"], display_name=data["display_name"],
                    phone_number=data["phone_number"] or None, region=data["region"] or None,
                    town=data["town"] or None, bio=data["bio"] or None,
                )
            else:
                user = register_buyer(
                    email=data["email"], password=data["password"], first_name=data["first_name"],
                    last_name=data["last_name"], buyer_type=data["buyer_type"],
                    business_name=data["business_name"] or None, phone_number=data["phone_number"] or None,
                    town=data["town"] or None, default_delivery_address=data["default_delivery_address"] or None,
                )
        except IntegrityError:
            form.add_error("email", "An account with this e-mail address or phone number already exists.")
        else:
            authenticated_user = authenticate(request, email=user.email, password=data["password"])
            if authenticated_user is not None:
                login(request, authenticated_user)
                destination = "production:dashboard" if authenticated_user.is_farmer else "accounts:home"
                return redirect(destination)
    return render(request, "accounts/sign_up.html", {"form": form})
