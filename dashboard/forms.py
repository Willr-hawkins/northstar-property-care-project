from django import forms
from django.db.models import Q, Value
from django.db.models.functions import Replace, Upper
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from .permissions import can_use_dashboard
from enquiries.models import Enquiry, EnquiryNote
from services.models import Service
from core.forms import AccessibleErrorsMixin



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
        

FILTER_INPUT_CLASSES = (
    "min-h-11 w-full rounded-xs border border-charcoal/35 bg-white px-3 text-[15px] text-charcoal"
)


class EnquiryFilterForm(forms.Form):
    SORT_ORDERING = {
        "newest": ["-created_at", "-pk"],
        "oldest": ["created_at", "pk"],
        "updated": ["-updated_at", "-pk"],
        "name": ["name", "-created_at"],
    }

    q = forms.CharField(
        label="Search",
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "Name, email or postcode", "autocomplete": "off"}),
    )
    status = forms.ChoiceField(label="Status", required=False, choices=[("", "All statuses"), *Enquiry.Status.choices])
    service = forms.ModelChoiceField(
        label="Service",
        required=False,
        queryset=Service.objects.order_by("title"),  # includes inactive services: old enquiries may use them
        empty_label="All services",
    )
    sort = forms.ChoiceField(
        label="Sort",
        required=False,
        choices=[("newest", "Newest first"), ("oldest", "Oldest first"), ("updated", "Recently updated"), ("name", "Name A–Z")],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = FILTER_INPUT_CLASSES

    def clean_q(self):
        return self.cleaned_data["q"].strip()

    def filter(self, queryset):
        """Apply whichever filters are valid; invalid values (e.g. ?status=banana) are ignored."""
        self.is_valid()
        data = self.cleaned_data  # only contains the fields that passed validation

        if search := data.get("q"):
            compact = search.replace(" ", "").upper()
            queryset = queryset.annotate(
                postcode_compact=Replace(Upper("postcode"), Value(" "), Value(""))
            ).filter(
                Q(name__icontains=search) | Q(email__icontains=search) | Q(postcode_compact__contains=compact)
            )
        if status := data.get("status"):
            queryset = queryset.filter(status=status)
        if service := data.get("service"):
            queryset = queryset.filter(service=service)

        return queryset.order_by(*self.SORT_ORDERING[data.get("sort") or "newest"])

    def is_filtered(self):
        data = getattr(self, "cleaned_data", {})
        return any(data.get(name) for name in ("q", "status", "service"))
    

class EnquiryStatusForm(forms.Form):
    status = forms.ChoiceField(label="Change status", choices=Enquiry.Status.choices)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].widget.attrs["class"] = FILTER_INPUT_CLASSES


NOTE_MAX_LENGTH = 2000


class EnquiryNoteForm(AccessibleErrorsMixin, forms.ModelForm):
    class Meta:
        model = EnquiryNote
        fields = ["body"]  # author and enquiry are set by the view, never by the form
        labels = {"body": "Add a note"}
        widgets = {"body": forms.Textarea(attrs={"rows": 3})}
        error_messages = {"body": {"required": "Write a note before saving it."}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["body"].widget.attrs.update({
            "class": "w-full rounded-xs border border-charcoal/35 bg-offwhite px-3.5 py-3 text-[15px] leading-relaxed text-charcoal aria-invalid:border-2 aria-invalid:border-terracotta-deep",
            "placeholder": "e.g. Called back — site visit booked for Thursday morning.",
        })

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Write a note before saving it.")
        if len(body) > NOTE_MAX_LENGTH:
            raise forms.ValidationError(f"Keep notes under {NOTE_MAX_LENGTH} characters.")
        return body