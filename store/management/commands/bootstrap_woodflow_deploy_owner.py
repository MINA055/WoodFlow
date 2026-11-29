import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from store.models import AccountProfile


class Command(BaseCommand):
    help = "Create the first WoodFlow owner from deployment environment variables, without resetting existing accounts."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        existing_admins = list(User.objects.select_for_update().filter(is_superuser=True).order_by("date_joined", "pk"))
        if existing_admins:
            for admin in existing_admins:
                AccountProfile.objects.get_or_create(user=admin)
            self.stdout.write(self.style.SUCCESS(
                f"Found {len(existing_admins)} existing full administrator(s); no account or password was changed."
            ))
            return

        username = os.environ.get("WOODFLOW_OWNER_USERNAME", "woodflow").strip()
        password = os.environ.get("WOODFLOW_OWNER_PASSWORD", "")
        email = os.environ.get("WOODFLOW_OWNER_EMAIL", "").strip()
        if not username or not password:
            raise CommandError(
                "Set WOODFLOW_OWNER_USERNAME and WOODFLOW_OWNER_PASSWORD in the hosting environment before deployment."
            )
        if User.objects.filter(username__iexact=username).exists():
            raise CommandError(
                f"Username '{username}' already belongs to a non-admin account. Choose a different initial owner username."
            )

        user = User(username=username, email=email, is_active=True, is_staff=True, is_superuser=True)
        try:
            validate_password(password, user=user)
        except ValidationError as exc:
            raise CommandError(f"The initial owner password does not meet Django's password policy: {exc}") from exc

        user.set_password(password)
        user.save()
        AccountProfile.objects.get_or_create(user=user)
        self.stdout.write(self.style.SUCCESS(f"Created the first WoodFlow owner account '{username}'."))
        self.stdout.write(self.style.WARNING(
            "The password is stored as a Django hash. Remove WOODFLOW_OWNER_PASSWORD from deployment variables after the first successful deploy if preferred."
        ))
