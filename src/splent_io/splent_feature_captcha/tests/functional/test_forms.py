"""captcha inside a product: the forms it protects ask the provider the
product installs, through one check and one widget per form.

The product installs one provider, or none in a test product, so each test
puts a provider of its own in its place and puts the product's back
afterwards. Every form is optional for captcha, so a test whose form the
product does not install is skipped.
"""

import pytest
from markupsafe import Markup

from splent_framework.db import db
from splent_framework.services.service_locator import get_all_services
from splent_io.splent_feature_captcha import signals as captcha_signals
from splent_io.splent_feature_captcha.services import (
    SERVICE_NAME,
    CaptchaService,
    report_forms,
)

EMAIL = "ada@example.com"
PASSWORD = "analytical-engine"


class Answered(CaptchaService):
    """A provider whose answer is "right"."""

    field_name = "test-captcha"

    def widget(self):
        return Markup('<input name="test-captcha" data-test-captcha>')

    def verify(self, token, remoteip=None):
        return token == "right"


@pytest.fixture
def provider(test_app, monkeypatch):
    monkeypatch.setitem(test_app.splent_services, SERVICE_NAME, Answered)
    return Answered


@pytest.fixture
def protects(test_app, monkeypatch):
    """Protect exactly the forms named."""

    def protect(*forms):
        monkeypatch.setitem(test_app.config, "CAPTCHA_PROTECTED_FORMS", list(forms))

    return protect


def _receivers(module, signal_name):
    signal = getattr(pytest.importorskip(module), signal_name)
    return list(signal.receivers_for(None))


def test_the_installed_provider_implements_the_interface(test_app):
    provider = get_all_services(test_app).get(SERVICE_NAME)
    if provider is None:
        pytest.skip("the product installs no captcha provider")

    assert issubclass(provider, CaptchaService)


def test_the_checks_listen_to_the_forms_signals(test_app):
    assert captcha_signals.check_signup in _receivers(
        "splent_io.splent_feature_signup.signals", "signup_submitting"
    )


def test_the_reset_check_listens_to_reset_submitting(test_app):
    signals = pytest.importorskip("splent_io.splent_feature_reset.signals")
    if not hasattr(signals, "reset_submitting"):
        pytest.skip("the product's reset sends no reset-submitting")

    assert captcha_signals.check_reset in list(
        signals.reset_submitting.receivers_for(None)
    )


def test_the_first_request_reports_the_forms_the_product_lacks(test_app):
    """Only then has every feature loaded and defined its signals."""
    assert report_forms in test_app.before_request_funcs.get(None, [])


# ── The sign-up ─────────────────────────────────────────────────────────────


@pytest.fixture
def bare_signup(test_app, monkeypatch, provider, protects):
    """The bare sign-up: no field another feature registers, no
    confirmation step, auth's default password policy, and captcha's check
    alone on signup-submitting."""
    if "signup" not in test_app.blueprints:
        pytest.skip("the product does not install signup")
    forms = pytest.importorskip("splent_io.splent_feature_signup.forms")
    signup_submitting = pytest.importorskip(
        "splent_io.splent_feature_signup.signals"
    ).signup_submitting
    auth_services = pytest.importorskip("splent_io.splent_feature_auth.services")

    monkeypatch.setattr(forms, "_registered", {})
    monkeypatch.delitem(
        test_app.splent_services,
        auth_services.EMAIL_CONFIRMATION_SERVICE,
        raising=False,
    )
    monkeypatch.setitem(test_app.config, "AUTH_PASSWORD_MIN_LENGTH", 8)
    monkeypatch.setitem(test_app.config, "AUTH_PASSWORD_CONFIRM", False)
    protects("signup")

    others = [
        receiver
        for receiver in signup_submitting.receivers_for(None)
        if receiver is not captcha_signals.check_signup
    ]
    for receiver in others:
        signup_submitting.disconnect(receiver)
    try:
        yield
    finally:
        for receiver in others:
            signup_submitting.connect(receiver)


def _account(test_client, email=EMAIL):
    from splent_io.splent_feature_auth.models import User

    with test_client.application.app_context():
        return db.session.query(User).filter_by(email=email).first()


def test_the_sign_up_draws_the_providers_widget_above_the_button(
    test_client, bare_signup
):
    html = test_client.get("/signup/").get_data(as_text=True)

    widget = html.index("data-test-captcha")
    assert html.index('name="password"') < widget < html.index('name="submit"')


def test_the_right_answer_opens_the_account(test_client, bare_signup):
    response = test_client.post(
        "/signup/", data={"email": EMAIL, "password": PASSWORD, "test-captcha": "right"}
    )

    assert response.status_code == 302
    assert _account(test_client) is not None


def test_a_wrong_answer_is_refused(test_client, bare_signup):
    response = test_client.post(
        "/signup/", data={"email": EMAIL, "password": PASSWORD, "test-captcha": "wrong"}
    )

    assert response.status_code == 200
    assert _account(test_client) is None
    assert "data-test-captcha" in response.get_data(as_text=True)


def test_without_the_answer_the_sign_up_is_refused(test_client, bare_signup):
    test_client.post("/signup/", data={"email": EMAIL, "password": PASSWORD})

    assert _account(test_client) is None


def test_a_sign_up_left_out_draws_no_widget_and_needs_no_answer(
    test_client, bare_signup, protects
):
    protects("contact")

    html = test_client.get("/signup/").get_data(as_text=True)
    response = test_client.post("/signup/", data={"email": EMAIL, "password": PASSWORD})

    assert "data-test-captcha" not in html
    assert response.status_code == 302
    assert _account(test_client) is not None


# ── The request for a reset link ────────────────────────────────────────────


@pytest.fixture
def reset_form(test_app, provider, protects):
    if "reset" not in test_app.blueprints:
        pytest.skip("the product does not install reset")
    signals = pytest.importorskip("splent_io.splent_feature_reset.signals")
    if not hasattr(signals, "reset_submitting"):
        pytest.skip("the product's reset sends no reset-submitting")
    protects("reset")


def test_the_reset_form_draws_the_providers_widget(test_client, reset_form):
    html = test_client.get("/reset/forgot").get_data(as_text=True)

    assert html.index('name="email"') < html.index("data-test-captcha")


def test_a_reset_without_the_answer_sends_nothing(test_client, reset_form, monkeypatch):
    from splent_io.splent_feature_reset import routes

    asked = []
    monkeypatch.setattr(
        routes.reset_service,
        "send_reset_password_mail",
        lambda email: asked.append(email),
    )

    response = test_client.post("/reset/forgot", data={"email": EMAIL})

    assert response.status_code == 200
    assert asked == []


def test_a_reset_with_the_answer_goes_on(test_client, reset_form, monkeypatch):
    from splent_io.splent_feature_reset import routes

    asked = []
    monkeypatch.setattr(
        routes.reset_service,
        "send_reset_password_mail",
        lambda email: asked.append(email),
    )

    response = test_client.post(
        "/reset/forgot", data={"email": EMAIL, "test-captcha": "right"}
    )

    assert response.status_code == 302
    assert asked == [EMAIL]
