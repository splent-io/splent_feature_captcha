"""Template hooks for splent_feature_captcha.

The widget in the slots of the forms that open one, whose answer the
checks in signals.py read, unless the product left the form out of
CAPTCHA_PROTECTED_FORMS:

- signup.form_fields: the sign-up page.
- reset.form_fields: the page that asks for a reset link.
- auth.login.form_fields: the login page.

The contact, comment and careers forms draw it themselves through
captcha_widget(). A slot whose form is not installed is never rendered.
"""

from splent_framework.hooks.template_hooks import register_template_hook
from splent_io.splent_feature_captcha.services import draw

# Late in each slot, so the check sits last, right above the button, after
# any field another feature adds.
ORDER = 900


def signup_captcha():
    return draw("signup")


def reset_captcha():
    return draw("reset")


def login_captcha():
    return draw("login")


register_template_hook("signup.form_fields", signup_captcha, order=ORDER)
register_template_hook("reset.form_fields", reset_captcha, order=ORDER)
register_template_hook("auth.login.form_fields", login_captcha, order=ORDER)
