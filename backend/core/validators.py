"""Custom password validators for the hotel management system."""

import re
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


class ComplexityPasswordValidator:
    """
    Require passwords to contain:
    - at least 8 characters (also enforced by MinimumLengthValidator)
    - at least one uppercase letter
    - at least one lowercase letter
    - at least one digit
    - at least one special character
    """

    def validate(self, password, user=None):
        errors = []
        if len(password or '') < 8:
            errors.append(_("Password must be at least 8 characters long."))
        if not re.search(r'[A-Z]', password or ''):
            errors.append(_("Password must contain at least one uppercase letter."))
        if not re.search(r'[a-z]', password or ''):
            errors.append(_("Password must contain at least one lowercase letter."))
        if not re.search(r'\d', password or ''):
            errors.append(_("Password must contain at least one number."))
        if not re.search(r'[^A-Za-z0-9]', password or ''):
            errors.append(_("Password must contain at least one special character."))
        if errors:
            raise ValidationError(errors, code='password_too_weak')

    def get_help_text(self):
        return _(
            "Your password must be at least 8 characters long and contain "
            "uppercase and lowercase letters, a number and a special character."
        )
