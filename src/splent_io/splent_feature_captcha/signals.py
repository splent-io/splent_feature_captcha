"""Anti-spam: check the captcha on the forms that ask for one.

Listens to the ``*-submitting`` signals of signup, auth's login, reset,
contact, comments and careers, once for whichever provider the product
installs. There is NO hard dependency on any of them: a signal whose
producer is not installed is never defined and its handler simply never
runs.

Each handler first reads CAPTCHA_PROTECTED_FORMS. For a form the product
left out it returns None, which lets the submission through, since the
forms only refuse on an explicit False. For a form that is checked it
returns False, which refuses the submission, unless the provider verifies
the posted answer.
"""

from splent_framework.signals.signal_utils import connect_signal

from splent_io.splent_feature_captcha.services import check


@connect_signal("signup-submitting", "splent_feature_captcha")
def check_signup(sender, form=None, remoteip=None, **kwargs):
    return check("signup", form, remoteip)


@connect_signal("login-submitting", "splent_feature_captcha")
def check_login(sender, form=None, remoteip=None, **kwargs):
    return check("login", form, remoteip)


@connect_signal("reset-submitting", "splent_feature_captcha")
def check_reset(sender, form=None, remoteip=None, **kwargs):
    return check("reset", form, remoteip)


@connect_signal("contact-submitting", "splent_feature_captcha")
def check_contact(sender, form=None, remoteip=None, **kwargs):
    return check("contact", form, remoteip)


@connect_signal("comment-submitting", "splent_feature_captcha")
def check_comment(sender, form=None, remoteip=None, **kwargs):
    return check("comment", form, remoteip)


@connect_signal("careers-submitting", "splent_feature_captcha")
def check_careers(sender, form=None, remoteip=None, **kwargs):
    return check("careers", form, remoteip)
