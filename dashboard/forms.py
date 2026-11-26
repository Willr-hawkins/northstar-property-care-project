from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from .permissions import can_use_dashboard

INPUT_CLASSES = (
    "min-h-12 w-full rounded-xs border border-charcoal/35 bg-offwhite px-3.5 "
    "text-base text-charcoal aria-invalid:border-2 aria-invalid:border-terracotta-deep"
)


class StaffAuthenticationForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Enter a correct username and password. Both are case-sensitive.",
        "no_access": "This account doesn't have access to the staff dashboard.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(class_=INPUT_CLASSES)
        self.fields["password"].widget.attrs.update(class_=INPUT_CLASSES)
        for field in self.fields.values():
            field.widget.attrs["class"] = field.widget.attrs.pop("class_")

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)  # rejects deactivated accounts
        if not can_use_dashboard(user):
            raise ValidationError(self.error_messages["no_access"], code="no_access")