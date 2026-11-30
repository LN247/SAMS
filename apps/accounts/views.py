from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import render

from .forms import EmailAuthenticationForm


class SAMSLoginView(LoginView):
    """SAMS sign-in page for every role (UC-02). Signed-in users are sent straight on."""

    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True


@login_required
def home(request):
    """Landing page after sign-in; shows the area that matches the user's role."""
    return render(request, "accounts/home.html")
