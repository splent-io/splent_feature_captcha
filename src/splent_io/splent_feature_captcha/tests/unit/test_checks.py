"""The checks captcha connects to the forms it protects, once for every
provider.

Each one reads CAPTCHA_PROTECTED_FORMS, takes the answer from the posted
form under the provider's field name and asks the provider. A form left out
gets None, which lets it through without asking the provider anything.
"""

import logging

import pytest
from flask import Flask
from markupsafe import Markup

from splent_io.splent_feature_captcha import (
    inject_context_vars,
    register_captcha_provider,
    signals,
)
from splent_io.splent_feature_captcha.hooks import (
    login_captcha,
    reset_captcha,
    signup_captcha,
)
from splent_io.splent_feature_captcha.services import (
    KNOWN_FORMS,
    CaptchaService,
    draw,
)

# Each check, by the name CAPTCHA_PROTECTED_FORMS gives its form.
CHECKS = {
    "signup": signals.check_signup,
    "login": signals.check_login,
    "reset": signals.check_reset,
    "contact": signals.check_contact,
    "comment": signals.check_comment,
    "careers": signals.check_careers,
}

# Each slot captcha fills, by its form.
SLOTS = {"signup": signup_captcha, "reset": reset_captcha, "login": login_captcha}


class Recorded(CaptchaService):
    """A provider that accepts "right" and remembers what it was asked."""

    field_name = "answer"
    asked = []

    def widget(self):
        return Markup('<input name="answer" data-test-widget>')

    def script_tag(self):
        return Markup("<script data-test-script></script>")

    def verify(self, token, remoteip=None):
        Recorded.asked.append((token, remoteip))
        return token == "right"


@pytest.fixture(autouse=True)
def app():
    Recorded.asked = []
    app = Flask(__name__)
    app.config["CAPTCHA_PROTECTED_FORMS"] = list(KNOWN_FORMS)
    register_captcha_provider(app, Recorded)
    with app.test_request_context():
        yield app


def test_every_form_it_knows_has_a_check():
    assert sorted(CHECKS) == sorted(KNOWN_FORMS)


@pytest.mark.parametrize("form", sorted(CHECKS))
def test_the_right_answer_lets_the_submission_through(form):
    assert CHECKS[form](None, form={"answer": "right"}, remoteip="203.0.113.9")
    assert Recorded.asked == [("right", "203.0.113.9")]


@pytest.mark.parametrize("form", sorted(CHECKS))
def test_a_wrong_answer_refuses_it_with_an_explicit_false(form):
    """The forms only refuse on False. None would let a bot through."""
    assert CHECKS[form](None, form={"answer": "wrong"}) is False


@pytest.mark.parametrize("form", sorted(CHECKS))
def test_a_form_without_the_answer_is_refused(form):
    assert CHECKS[form](None, form={"email": "ada@example.com"}) is False
    assert CHECKS[form](None) is False


def test_extra_keyword_arguments_are_accepted():
    """comment-submitting also sends the post_id."""
    assert signals.check_comment(None, post_id=7, form={"answer": "right"})


# ── CAPTCHA_PROTECTED_FORMS ─────────────────────────────────────────────────


@pytest.mark.parametrize("form", sorted(CHECKS))
def test_a_form_left_out_goes_through_without_asking_the_provider(app, form):
    """None, not True: the form only refuses on False, and a check with
    nothing to say should say nothing. The provider is not asked, so an
    answer drawn for another form stays answerable."""
    app.config["CAPTCHA_PROTECTED_FORMS"] = [name for name in CHECKS if name != form]

    assert CHECKS[form](None, form={}) is None
    assert Recorded.asked == []


@pytest.mark.parametrize("form", sorted(CHECKS))
def test_a_form_named_in_the_setting_is_checked(app, form):
    app.config["CAPTCHA_PROTECTED_FORMS"] = [form]

    assert CHECKS[form](None, form={}) is False


def test_the_setting_may_be_the_text_an_env_file_holds(app):
    app.config["CAPTCHA_PROTECTED_FORMS"] = "contact, Signup"

    assert signals.check_signup(None, form={}) is False
    assert signals.check_reset(None, form={}) is None


# ── Without a provider ──────────────────────────────────────────────────────


def test_without_a_provider_nothing_is_asked_and_the_log_says_so_once(caplog):
    bare = Flask(__name__)
    bare.config["CAPTCHA_PROTECTED_FORMS"] = ["signup"]
    with bare.test_request_context(), caplog.at_level(logging.ERROR):
        assert signals.check_signup(None, form={}) is None
        assert signals.check_signup(None, form={}) is None
        assert draw("signup") == Markup("")

    assert caplog.text.count("captcha has no provider") == 1


# ── The slots of the sign-up, the reset and the login ───────────────────────


@pytest.mark.parametrize("form", sorted(SLOTS))
def test_a_protected_forms_slot_gets_the_script_and_the_widget(form):
    html = str(SLOTS[form]())

    assert "data-test-script" in html
    assert "data-test-widget" in html
    assert html.index("data-test-script") < html.index("data-test-widget")


@pytest.mark.parametrize("form", sorted(SLOTS))
def test_a_form_left_out_gets_nothing_in_its_slot(app, form):
    app.config["CAPTCHA_PROTECTED_FORMS"] = [name for name in CHECKS if name != form]

    assert str(SLOTS[form]()) == ""


# ── The helpers of the forms that draw the widget themselves ────────────────


class _Context:
    def __init__(self, name):
        self.name = name


def _helpers(app):
    return inject_context_vars(app)


@pytest.mark.parametrize(
    "template, form",
    [
        ("comments/thread.html", "comment"),
        ("contact/index.html", "contact"),
        ("careers/index.html", "careers"),
    ],
)
def test_a_form_left_out_draws_nothing(app, template, form):
    app.config["CAPTCHA_PROTECTED_FORMS"] = [name for name in CHECKS if name != form]
    helpers = _helpers(app)

    assert str(helpers["captcha_widget"](_Context(template))) == ""
    assert str(helpers["captcha_script"](_Context(template))) == ""


@pytest.mark.parametrize(
    "template", ["comments/thread.html", "contact/index.html", "careers/index.html"]
)
def test_a_protected_form_draws_the_providers_widget_and_script(app, template):
    helpers = _helpers(app)

    assert "data-test-widget" in str(helpers["captcha_widget"](_Context(template)))
    assert "data-test-script" in str(helpers["captcha_script"](_Context(template)))


def test_a_form_of_the_products_own_draws_the_widget(app):
    app.config["CAPTCHA_PROTECTED_FORMS"] = ["signup"]

    widget = _helpers(app)["captcha_widget"](_Context("home/index.html"))

    assert "data-test-widget" in str(widget)
