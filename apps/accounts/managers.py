from django.contrib.auth.base_user import BaseUserManager


class UserManager(BaseUserManager):
    """Creates users that sign in with e-mail. A role is always required."""

    use_in_migrations = True

    def _create_user(self, email, password, role, **extra_fields):
        from .models import Role  # avoid circular import

        if not email:
            raise ValueError("An e-mail address is required.")
        if role not in Role.values:
            raise ValueError(f"Role must be one of {', '.join(Role.values)}.")
        email = self.normalize_email(email).strip().lower()
        user = self.model(email=email, role=role, **extra_fields)
        user.set_password(password)  # stores a salted hash, never the plain password
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, role=None, **extra_fields):
        return self._create_user(email, password, role, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        """Used by `manage.py createsuperuser`: always creates an ADMIN."""
        from .models import Role

        extra_fields.setdefault("is_active", True)
        extra_fields.pop("role", None)
        return self._create_user(email, password, Role.ADMIN, **extra_fields)
