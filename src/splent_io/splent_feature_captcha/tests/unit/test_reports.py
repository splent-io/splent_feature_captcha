"""What captcha does with a provider from before it, and what it says in
the log.

It does not stop the app. It used to make every protected form answer 500:
captcha asked the class for a token_from it does not have.
"""

import logging

import pytest
from flask import Flask
from markupsafe import Markup

from splent_framework.services.service_locator import register_service
from splent_io.splent_feature_captcha import inject_context_vars, signals
from splent_io.splent_feature_captcha.hooks import signup_captcha
from splent_io.splent_feature_captcha.services import (
    KNOWN_FORMS,
    SERVICE_NAME,
    captcha_provider,
)


class _Context:
    def __init__(self, name):
        self.name = name


# ── A provider from before captcha ──────────────────────────────────────────


class BeforeCaptcha:
    """What captcha_image 0.1, cloudflare 0.2 and recaptcha 0.3 registered:
    a class with the provider's methods but not the interface, and no
    token_from. It connected its own checks and filled its own slots."""

    asked = []

    def enabled(self):
        return True

    def widget(self):
        return Markup('<input name="old" data-test-old-widget>')

    def script_tag(self):
        return Markup("<script data-test-old-script></script>")

    def verify(self, token, remoteip=None):
        BeforeCaptcha.asked.append(token)
        return False


@pytest.fixture
def older():
    BeforeCaptcha.asked = []
    app = Flask(__name__)
    app.config["CAPTCHA_PROTECTED_FORMS"] = list(KNOWN_FORMS)
    # Registered directly, as those releases did: register_captcha_provider
    # would refuse it.
    register_service(app, SERVICE_NAME, BeforeCaptcha)
    with app.test_request_context():
        yield app


def test_a_provider_from_before_captcha_is_not_asked(older):
    """It checks its forms itself. Asking it too would call a token_from
    it does not have, and the form would answer 500."""
    assert signals.check_signup(None, form={"old": "x"}) is None
    assert signals.check_contact(None, form={"old": "x"}) is None
    assert BeforeCaptcha.asked == []
    assert captcha_provider() is None


def test_its_slots_stay_empty_since_it_fills_its_own(older):
    assert str(signup_captcha()) == ""


def test_the_helpers_draw_its_widget_as_its_own_helpers_did(older):
    """Whichever helpers win, the form shows the widget its check reads."""
    helpers = inject_context_vars(older)

    widget = str(helpers["captcha_widget"](_Context("contact/index.html")))
    script = str(helpers["captcha_script"](_Context("contact/index.html")))

    assert "data-test-old-widget" in widget
    assert "data-test-old-script" in script


def test_the_log_says_once_which_provider_to_upgrade(older, caplog):
    with caplog.at_level(logging.ERROR):
        signals.check_signup(None, form={})
        signals.check_reset(None, form={})
        inject_context_vars(older)["captcha_widget"](_Context("contact/x.html"))

    assert caplog.text.count("from before captcha") == 1
    assert "BeforeCaptcha" in caplog.text
    assert "captcha_image 0.1, cloudflare 0.2 or recaptcha 0.3" in caplog.text
    assert "has no provider" not in caplog.text
