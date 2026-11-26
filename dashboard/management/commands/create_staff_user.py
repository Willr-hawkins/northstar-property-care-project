import getpass
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from dashboard.permissions import ensure_staff_group


class Command(BaseCommand):
    help = (
        "Create or update a staff dashboard account. Prompts for the password, "
        "or reads DJANGO_STAFF_PASSWORD when run non-interactively."
    )

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--email", default="")
        parser.add_argument("--first-name", default="")
        parser.add_argument("--last-name", default="")

    def handle(self, *args, **options):
        User = get_user_model()
        username = options["username"]
        user = User.objects.filter(username=username).first() or User(username=username)
        created = user.pk is None

        for field in ("email", "first_name", "last_name"):
            if options[field]:
                setattr(user, field, options[field])

        password = os.environ.get("DJANGO_STAFF_PASSWORD") or self.prompt_password()
        try:
            validate_password(password, user)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages))

        user.set_password(password)
        user.is_active = True
        user.save()
        user.groups.add(ensure_staff_group())

        verb = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{verb} staff account '{username}'."))

    def prompt_password(self):
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Password (again): "):
            raise CommandError("Passwords don't match.")
        return password