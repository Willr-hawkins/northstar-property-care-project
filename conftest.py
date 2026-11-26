import pytest
from django.contrib.auth import get_user_model

@pytest.fixture
def user(db):
    """ An ordinary logged-out-style user with no staff access. """
    return get_user_model().objects.create_user(
        username="visitor", email="visitor@example.com", password="test-pass-123"
    )

@pytest.fixture
def staff_user(db):
    """A dashboard staff member: in the Staff group, no Django admin access."""
    from dashboard.permissions import ensure_staff_group

    user = get_user_model().objects.create_user(
        username="staff", email="staff@example.com", password="test-pass-123"
    )
    user.groups.add(ensure_staff_group())
    return user

@pytest.fixture
def staff_client(client, staff_user):
    """ Django test client aleady logged in as staff. """
    client.force_login(staff_user)
    return client