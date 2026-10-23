"""What captcha says in the log when the product cannot be protected as it
asks: a provider from before captcha, and forms the product does not have.

Neither stops the app. Both used to go unnoticed: a provider from before
captcha made every protected form answer 500, and a form the product does
not have was left unchecked with nothing in the log.
"""

import logging

import pytest
from flask import Flask
from markupsafe import Markup

from splent_framework.services.service_locator import register_service
from splent_io.splent_feature_captcha import inject_context_vars, services, signals
from splent_io.splent_feature_captcha.hooks import signup_captcha
from splent_io.splent_feature_captcha.services import (
    KNOWN_FORMS,
    SERVICE_NAME,
    captcha_provider,
    report_forms,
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


# ── Forms the product does not have ─────────────────────────────────────────


@pytest.fixture
def product(monkeypatch):
    """A product whose installed features send the signals of ``forms``."""

    def make(protected, forms):
        monkeypatch.setattr(
            services,
            "get_signal",
            lambda name: (
                object() if name.removesuffix("-submitting") in forms else None
            ),
        )
        app = Flask(__name__)
        app.config["CAPTCHA_PROTECTED_FORMS"] = list(protected)
        return app

    return make


def _report(app):
    with app.test_request_context():
        report_forms()


def test_nothing_is_said_when_every_form_named_is_there(product, caplog):
    app = product(["signup", "reset"], {"signup", "reset", "contact"})

    with caplog.at_level(logging.WARNING):
        _report(app)

    assert caplog.text == ""


def test_a_form_the_product_lacks_is_named(product, caplog):
    """A reset older than the one that sends reset-submitting, say."""
    app = product(["signup", "reset"], {"signup"})

    with caplog.at_level(logging.WARNING):
        _report(app)

    assert "names reset, but nothing in this product sends reset-submitting" in (
        caplog.text
    )
    assert "protects no form" not in caplog.text


def test_protecting_no_form_is_an_error_that_names_the_forms_there(product, caplog):
    """A cms with contact, comments and careers and no sign-up, that kept
    captcha's default when its provider stopped checking those forms."""
    app = product(["signup"], {"contact", "comment", "careers"})

    with caplog.at_level(logging.ERROR):
        _report(app)

    assert "captcha protects no form" in caplog.text
    assert "signup-submitting" in caplog.text
    assert "contact, comment, careers" in caplog.text


def test_a_product_with_no_form_to_protect_is_told_so(product, caplog):
    app = product(["signup"], set())

    with caplog.at_level(logging.ERROR):
        _report(app)

    assert "no form it can protect" in caplog.text


def test_the_report_is_made_once(product, caplog):
    app = product(["signup"], set())

    with caplog.at_level(logging.ERROR):
        _report(app)
        _report(app)

    assert caplog.text.count("captcha protects no form") == 1


def test_a_name_captcha_does_not_know_is_left_to_config(product, caplog):
    """config.py already warns about it when the product starts."""
    app = product(["signup", "newsletter"], {"signup"})

    with caplog.at_level(logging.WARNING):
        _report(app)

    assert caplog.text == ""
