"""
Beta access: a feature that isn't public yet is open to admins and to the
people in its reviewer group, so others can evaluate it without being
made admins. Add someone in Django admin: Users -> the user -> Groups.
"""

from rest_framework.permissions import BasePermission


def reviewer_group(feature: str) -> str:
    return f"Reviewers: {feature}"


def beta_access(feature: str) -> type[BasePermission]:
    """Permission class: staff, or a member of the feature's reviewer group."""
    group = reviewer_group(feature)

    class BetaAccess(BasePermission):
        message = "This feature is in private beta."

        def has_permission(self, request, view) -> bool:
            user = request.user
            if not (user and user.is_authenticated):
                return False
            return user.is_staff or user.groups.filter(name=group).exists()

    BetaAccess.__name__ = f"BetaAccess[{feature}]"
    return BetaAccess
