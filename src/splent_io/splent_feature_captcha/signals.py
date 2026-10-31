"""Anti-spam: check the captcha on the forms that ask for one.

Listens to the ``*-submitting`` signal of every form in KNOWN_FORMS
(signup, auth's login, reset, contact, comments and careers), once for
whichever provider the product installs. There is NO hard dependency on any of them: a signal whose
producer is not installed is never defined and its handler simply never
runs.

Each handler first reads CAPTCHA_PROTECTED_FORMS. For a form the product
left out it returns None, which lets the submission through, since the
forms only refuse on an explicit False. For a form that is checked it
returns False, which refuses the submission, unless the provider verifies
the posted answer.
"""

from splent_framework.signals.signal_utils import connect_signal

from splent_io.splent_feature_captcha.services import KNOWN_FORMS, check


def _listener(name: str):
    def listener(sender, form=None, remoteip=None, **kwargs):
        return check(name, form, remoteip)

    listener.__name__ = listener.__qualname__ = f"check_{name}"
    return listener


# One listener per form captcha knows (check_signup, check_login...), kept
# here so the signal's weak reference to it lives as long as the module.
for _name in KNOWN_FORMS:
    globals()[f"check_{_name}"] = connect_signal(
        f"{_name}-submitting", "splent_feature_captcha"
    )(_listener(_name))
