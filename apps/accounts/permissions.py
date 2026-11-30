"""
Role-based access control for SAMS views.

Access is checked at two levels (approved design, Member 3 Section 1.4):

1. Role: may this kind of user use the feature at all?
   -> `role_required(...)` for function views, `RoleRequiredMixin` for class views.
2. Ownership: which records may this user see?
   -> `FarmerOwnedQuerysetMixin` limits every query to the signed-in farmer's own data.

Not signed in  -> redirected to the login page.
Wrong role     -> HTTP 403 Forbidden.
"""

from functools import wraps

from django.contrib.auth.mixins import AccessMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .models import Role


def role_required(*roles):
    """Decorator: allow only signed-in, active users whose role is in `roles`."""
    allowed = set(roles)

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not user.is_active or user.role not in allowed:
                raise PermissionDenied("Your account type cannot use this page.")
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


farmer_required = role_required(Role.FARMER)
buyer_required = role_required(Role.BUYER)
admin_required = role_required(Role.ADMIN)


class RoleRequiredMixin(AccessMixin):
    """Class-based-view version of `role_required`. Set `allowed_roles`."""

    allowed_roles = ()

    def dispatch(self, request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return self.handle_no_permission()  # redirects to LOGIN_URL
        if not user.is_active or user.role not in self.allowed_roles:
            raise PermissionDenied("Your account type cannot use this page.")
        return super().dispatch(request, *args, **kwargs)


class FarmerRequiredMixin(RoleRequiredMixin):
    allowed_roles = (Role.FARMER,)


class BuyerRequiredMixin(RoleRequiredMixin):
    allowed_roles = (Role.BUYER,)


class FarmerOwnedQuerysetMixin(FarmerRequiredMixin):
    """
    Restricts a class-based view's queryset to records owned by the signed-in farmer.

    `owner_lookup` is the path from the model to the owning farmer's id, for example
    "farmer_id" for farms, or "farm__farmer_id" for production cycles.
    """

    owner_lookup = "farmer_id"

    def get_queryset(self):
        profile = getattr(self.request.user, "farmer_profile", None)
        if profile is None:  # a FARMER without a profile must not see anything
            raise PermissionDenied("Your farmer profile is missing. Contact the administrator.")
        return super().get_queryset().filter(**{self.owner_lookup: profile.pk})
