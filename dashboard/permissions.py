from django.contrib.auth.models import Group, Permission

STAFF_GROUP_NAME = "Staff"
DASHBOARD_PERMISSION = "enquiries.view_enquiry"

# Exactly what a member of staff needs: nothing outside enquiries.
STAFF_PERMISSION_CODENAMES = [
    "view_enquiry",
    "change_enquiry",
    "view_enquirynote",
    "add_enquirynote",
    "view_enquirystatuschange",
]


def ensure_staff_group():
    """ Create the Staff group if needed and give it exactly the enquiry permissions. Safe to call repeatedly. """
    group, _ = Group.objects.get_or_create(name=STAFF_GROUP_NAME)
    permissions = Permission.objects.filter(
        content_type__app_label="enquiries",
        codename__in=STAFF_PERMISSION_CODENAMES,
    )
    group.permissions.set(permissions)
    return group


def can_use_dashboard(user):
    return user.is_active and user.has_perm(DASHBOARD_PERMISSION)