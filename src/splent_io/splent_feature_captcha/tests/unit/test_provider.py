"""The interface a provider implements, and how it registers.

recaptcha, cloudflare and captcha_image used to register CaptchaService
each on their own, so with two installed the last one to load won without a
word. Now each one registers through captcha, which checks the class and
refuses a second provider.
"""

import pytest
from flask import Flask
from markupsafe import Markup

from splent_framework.services.service_locator import get_service_class
from splent_io.splent_feature_captcha import register_captcha_provider
from splent_io.splent_feature_captcha.services import SERVICE_NAME, CaptchaService


class Answered(CaptchaService):
    field_name = "answer"

    def widget(self):
        return Markup('<input name="answer">')

    def verify(self, token, remoteip=None):
        return token == "right"


class AnsweredToo(Answered):
    field_name = "other"


@pytest.fixture
def app():
    return Flask(__name__)


def test_a_provider_is_registered_as_the_captcha_service(app):
    register_captcha_provider(app, Answered)

    assert get_service_class(app, SERVICE_NAME) is Answered
    assert SERVICE_NAME == "CaptchaService"


def test_the_same_provider_can_register_twice(app):
    """create_app may run more than once in a process (the tests do)."""
    register_captcha_provider(app, Answered)
    register_captcha_provider(app, Answered)

    assert get_service_class(app, SERVICE_NAME) is Answered


def test_a_second_provider_is_refused(app):
    register_captcha_provider(app, Answered)

    with pytest.raises(RuntimeError) as refused:
        register_captcha_provider(app, AnsweredToo)

    assert "Answered" in str(refused.value)
    assert "AnsweredToo" in str(refused.value)
    assert get_service_class(app, SERVICE_NAME) is Answered


def test_a_class_that_is_not_a_captcha_service_is_refused(app):
    class Lookalike:
        field_name = "answer"

        def widget(self):
            return ""

        def verify(self, token, remoteip=None):
            return True

    with pytest.raises(TypeError, match="subclass"):
        register_captcha_provider(app, Lookalike)


def test_a_provider_that_cannot_verify_is_refused(app):
    class DrawsOnly(CaptchaService):
        field_name = "answer"

        def widget(self):
            return ""

    with pytest.raises(TypeError, match="verify"):
        register_captcha_provider(app, DrawsOnly)


@pytest.mark.parametrize("field_name", ["", None, 7])
def test_a_provider_must_name_its_field(app, field_name):
    class Nameless(Answered):
        pass

    Nameless.field_name = field_name

    with pytest.raises(TypeError, match="field_name"):
        register_captcha_provider(app, Nameless)


def test_an_instance_is_not_a_provider(app):
    with pytest.raises(TypeError):
        register_captcha_provider(app, Answered())


# ── What the interface gives a provider for free ────────────────────────────


def test_the_answer_is_read_from_the_providers_field():
    assert Answered().token_from({"answer": "right", "other": "x"}) == "right"


@pytest.mark.parametrize("form", [None, {}, {"other": "right"}])
def test_a_form_without_the_field_has_no_answer(form):
    assert Answered().token_from(form) is None


def test_a_provider_needs_no_script_unless_it_says_so():
    assert Answered().script_tag() == Markup("")


def test_a_provider_is_enabled_unless_it_says_so():
    assert Answered().enabled() is True
