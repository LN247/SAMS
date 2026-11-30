"""
Account services used by registration (UC-01) and by other modules.

A farmer or buyer account and its profile are always created together, in one
database transaction, so a FARMER user can never exist without a farmer
profile (and the same for buyers) (BR-01).
"""

from django.db import transaction

from .models import BuyerProfile, BuyerType, FarmerProfile, Role, User


@transaction.atomic
def register_farmer(*, email, password, first_name, last_name, display_name,
                    phone_number=None, region=None, town=None, bio=None):
    user = User.objects.create_user(email=email, password=password, role=Role.FARMER,
                                    first_name=first_name, last_name=last_name, phone_number=phone_number)
    profile = FarmerProfile(user=user, display_name=display_name, region=region, town=town, bio=bio)
    profile.full_clean()
    profile.save()
    return user


@transaction.atomic
def register_buyer(*, email, password, first_name, last_name, buyer_type=BuyerType.INDIVIDUAL,
                   business_name=None, phone_number=None, town=None, default_delivery_address=None):
    user = User.objects.create_user(email=email, password=password, role=Role.BUYER,
                                    first_name=first_name, last_name=last_name, phone_number=phone_number)
    profile = BuyerProfile(user=user, buyer_type=buyer_type, business_name=business_name,
                           town=town, default_delivery_address=default_delivery_address)
    profile.full_clean()
    profile.save()
    return user
