from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from store.models import AccountProfile


class Command(BaseCommand):
    help = "Create the initial WoodFlow owner account (woodflow / woodflow) once, without resetting existing credentials."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        user = User.objects.select_for_update().filter(username__iexact="woodflow").first()
        admin_count = User.objects.filter(is_superuser=True).count()
        if user is None:
            # Do not recreate a renamed owner account on every startup. The default
            # credentials are created only on a genuinely fresh installation.
            if admin_count:
                self.stdout.write(self.style.WARNING(
                    "A full administrator already exists. No default account was added; manage the second administrator from the website."
                ))
                return
            user = User(username="woodflow", is_active=True, is_staff=True, is_superuser=True)
            user.set_password("woodflow")
            user.save()
            self.stdout.write(self.style.SUCCESS("Created the initial WoodFlow owner account."))
            self.stdout.write(self.style.WARNING("Default sign-in: username woodflow / password woodflow. Change this password immediately after first login."))
        else:
            if not user.is_superuser:
                if admin_count:
                    self.stdout.write(self.style.WARNING(
                        "The username woodflow is already assigned to a non-owner account and another full administrator exists; no permissions were changed."
                    ))
                    AccountProfile.objects.get_or_create(user=user)
                    return
                user.is_staff = True
                user.is_superuser = True
                user.is_active = True
                user.save(update_fields=["is_staff", "is_superuser", "is_active"])
                self.stdout.write(self.style.SUCCESS("Promoted the existing woodflow account to the initial owner account."))
            else:
                self.stdout.write(self.style.SUCCESS("The WoodFlow owner account already exists; its password was not changed."))
        AccountProfile.objects.get_or_create(user=user)
