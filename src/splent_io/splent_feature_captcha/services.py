"""The captcha every form shares, and the interface its providers implement.

captcha owns what the providers used to repeat, each its own way:

- ``CaptchaService``, the interface a provider implements (recaptcha,
  cloudflare, captcha_image). A provider registers it with
  ``register_captcha_provider`` and does nothing else: no signal, no slot,
  no template helper.
- ``CAPTCHA_PROTECTED_FORMS``, the forms that ask for an answer.
- The wiring, once: the checks on the forms' ``*-submitting`` signals
  (signals.py), the widget in the slots of the forms that open one
  (hooks.py) and the ``captcha_widget()`` and ``captcha_script()`` helpers
  for the forms that draw it themselves (``__init__.py``).
"""

import inspect
import logging
from abc import ABC, abstractmethod

from flask import current_app
from markupsafe import Markup

from splent_framework.services.service_locator import (
    get_all_services,
    get_service_class,
)
from splent_framework.signals.registry import get_signal

logger = logging.getLogger(__name__)

#: The name the provider is registered under in the service locator, so a
#: route that checks an answer itself (service_proxy("CaptchaService"))
#: works with whichever provider the product installs.
SERVICE_NAME = "CaptchaService"

#: The forms captcha can protect, by the name of their submitting signal
#: (signup-submitting, login-submitting, reset-submitting,
#: contact-submitting, comment-submitting, careers-submitting).
#: CAPTCHA_PROTECTED_FORMS picks among them.
KNOWN_FORMS = ("signup", "login", "reset", "contact", "comment", "careers")

#: The forms checked when the product does not say. The sign-up is the form
#: a bot fills in most, and the one every product with a captcha protects.
DEFAULT_FORMS = ("signup",)

#: The forms that draw the widget with captcha_widget(), by the folder of
#: the template that calls it. The comment thread is comments/thread.html,
#: drawn on other features' pages (a post, a project), so only its template
#: tells it apart from a form of the product's own on the same page. The
#: sign-up, the reset and the login draw it through their slots instead.
FORM_TEMPLATES = {
    "signup": "signup",
    "contact": "contact",
    "careers": "careers",
    "comments": "comment",
}

#: The forms that have a page of their own, by the blueprint that serves
#: it, for a widget drawn from a template not named above (a product's
#: override under another name, a macro).
FORM_PAGES = {"signup": "signup", "contact": "contact", "careers": "careers"}

#: The last releases of each provider that wired the forms on their own,
#: before captcha existed. They register a class under CaptchaService that
#: does not implement the interface.
PROVIDERS_BEFORE_CAPTCHA = "captcha_image 0.1, cloudflare 0.2 or recaptcha 0.3"


class CaptchaService(ABC):
    """What a captcha provider answers.

    A provider subclasses it, names the posted field its widget fills in
    (``field_name``) and implements ``widget`` and ``verify``. captcha
    calls the rest: it draws ``script_tag() + widget()`` in the slot of a
    protected form, and on submit it reads the answer with ``token_from``
    and asks ``verify``.

    The provider is registered as a class and built anew for each call, as
    the service locator does with every service, so it keeps no state of
    its own between requests.
    """

    #: The name of the field the widget posts the visitor's answer in
    #: (``g-recaptcha-response``, ``cf-turnstile-response``, ``captcha``).
    field_name: str = ""

    def enabled(self) -> bool:
        """Whether the provider has what it needs to draw its widget (keys,
        for a third party). One that has not draws nothing."""
        return True

    @abstractmethod
    def widget(self) -> Markup:
        """The markup to put inside the form, which posts the answer as
        ``field_name``."""

    def script_tag(self) -> Markup:
        """What the page loads once for the widget to work, or nothing when
        the layout already loads it."""
        return Markup("")

    @abstractmethod
    def verify(self, token, remoteip=None) -> bool:
        """Whether ``token``, the posted answer, is right. False refuses
        the submission."""

    def token_from(self, form) -> str | None:
        """The answer in a posted form, or None when it carries none."""
        if not form:
            return None
        return form.get(self.field_name)


def accept_provider(app, provider) -> None:
    """Raise unless ``provider`` can be the captcha of ``app``.

    TypeError when the class does not implement the interface, and
    RuntimeError when another provider is registered already: a product
    installs one, and with two the last one to load used to win without a
    word, so the widget and the check could come from different providers.
    The same class registered again is accepted.
    """
    name = _class_name(provider)
    if not (isinstance(provider, type) and issubclass(provider, CaptchaService)):
        raise TypeError(
            f"{name} is not a captcha provider: it has to subclass "
            "splent_io.splent_feature_captcha.services.CaptchaService."
        )
    if inspect.isabstract(provider):
        missing = ", ".join(sorted(provider.__abstractmethods__))
        raise TypeError(f"{name} does not implement {missing} of CaptchaService.")
    if not isinstance(provider.field_name, str) or not provider.field_name:
        raise TypeError(
            f"{name} names no field_name, the posted field its widget's "
            "answer comes in."
        )
    current = get_all_services(app).get(SERVICE_NAME)
    if current is not None and current is not provider:
        raise RuntimeError(
            f"Two captcha providers: {_class_name(current)} and {name}. "
            "A product installs one of recaptcha, cloudflare and captcha_image."
        )


def _registered() -> type | None:
    """Whatever is registered as CaptchaService, provider or not."""
    try:
        return get_service_class(current_app, SERVICE_NAME)
    except KeyError:
        return None


def _implements(registered) -> bool:
    return isinstance(registered, type) and issubclass(registered, CaptchaService)


def _state() -> dict:
    return current_app.extensions.setdefault("splent_feature_captcha", {})


def _say_once(key: str, level: int, message: str, *args) -> None:
    state = _state()
    if not state.get(key):
        state[key] = True
        logger.log(level, message, *args)


def captcha_provider() -> type | None:
    """The registered provider's class, or None when the product installs
    captcha without one, or with a provider from before captcha (see
    older_provider). The log says so once."""
    registered = _registered()
    if registered is None:
        _say_once(
            "said_no_provider",
            logging.ERROR,
            "captcha has no provider, so no form asks for an answer and "
            "every submission goes through. Install one of recaptcha, "
            "cloudflare and captcha_image.",
        )
        return None
    if not _implements(registered):
        older_provider()
        return None
    return registered


def older_provider() -> type | None:
    """The class a provider from before captcha registered as CaptchaService,
    or None when there is none.

    Such a provider (PROVIDERS_BEFORE_CAPTCHA) registered the name on its
    own, without implementing the interface, and still connects its own
    checks and fills its own slots. captcha leaves its forms to it: it asks
    it nothing and draws nothing in the slots, so a form is not checked
    twice nor drawn with two widgets. Only the template helpers draw its
    widget, as its own helpers did. The log says once that the provider has
    to be upgraded.
    """
    registered = _registered()
    if registered is None or _implements(registered):
        return None
    _say_once(
        "said_older_provider",
        logging.ERROR,
        "%s is registered as CaptchaService but does not subclass captcha's "
        "CaptchaService: it is a provider from before captcha (%s or older), "
        "which checks the forms it chose itself. captcha leaves every form to "
        "it, and CAPTCHA_PROTECTED_FORMS changes nothing. Upgrade the provider "
        "in the same change that adds captcha to the product.",
        _class_name(registered),
        PROVIDERS_BEFORE_CAPTCHA,
    )
    return registered


def protected_forms() -> tuple[str, ...]:
    """The forms whose submissions are checked (CAPTCHA_PROTECTED_FORMS)."""
    forms = current_app.config.get("CAPTCHA_PROTECTED_FORMS")
    if forms is None:
        return DEFAULT_FORMS
    if isinstance(forms, str):
        forms = forms.split(",")
    return tuple(str(name).strip().lower() for name in forms)


def is_protected(form: str) -> bool:
    return form in protected_forms()


def in_product(form: str) -> bool:
    """Whether some installed feature sends the form's submitting signal.

    A form whose feature is not installed, or whose release predates the
    signal, never asks captcha anything, so naming it protects nothing.
    """
    return get_signal(f"{form}-submitting") is not None


def report_forms() -> None:
    """Say once, in the log, when CAPTCHA_PROTECTED_FORMS names a form this
    product does not have, since nothing else would: such a form never asks
    captcha anything. An error when that leaves no form protected, naming
    the ones the product has, which is what a product that kept captcha's
    default without a sign-up sees (a cms that protected its contact form
    through its provider before captcha existed).

    Run on the first request, once every feature has loaded and defined
    its signals. Names captcha does not know are config.py's to report.
    """
    state = _state()
    if state.get("reported_forms"):
        return
    state["reported_forms"] = True
    named = [form for form in protected_forms() if form in KNOWN_FORMS]
    missing = [form for form in named if not in_product(form)]
    if not missing:
        return
    here = [form for form in KNOWN_FORMS if in_product(form)]
    if len(missing) == len(named):
        logger.error(
            "captcha protects no form: CAPTCHA_PROTECTED_FORMS names %s, and "
            "nothing in this product sends %s. %s",
            ", ".join(missing),
            ", ".join(f"{form}-submitting" for form in missing),
            (
                "The forms here it can protect are "
                f"{', '.join(here)}: name them in CAPTCHA_PROTECTED_FORMS."
                if here
                else "This product has no form it can protect."
            ),
        )
        return
    logger.warning(
        "CAPTCHA_PROTECTED_FORMS names %s, but nothing in this product sends "
        "%s, so it is not checked. Its feature is not installed, or its "
        "release is older than the one that sends the signal (see captcha's "
        "README).",
        ", ".join(missing),
        ", ".join(f"{form}-submitting" for form in missing),
    )


def form_drawn_for(
    template: str | None = None, blueprint: str | None = None
) -> str | None:
    """The form a widget is drawn for, or None for one captcha does not
    know (a form of the product's own).

    Asked of the template that draws it first, then of the page, by the
    ``blueprint`` that serves it.
    """
    form = FORM_TEMPLATES.get((template or "").partition("/")[0])
    return form or FORM_PAGES.get(blueprint or "")


def wanted_here(template: str | None = None, blueprint: str | None = None) -> bool:
    """False for a form the product left out of CAPTCHA_PROTECTED_FORMS,
    whose answer would never be checked. True for any other, a form of the
    product's own included.

    ``template`` is the name of the template that draws the widget, and
    ``blueprint`` the one that serves its page.
    """
    form = form_drawn_for(template, blueprint)
    return form is None or is_protected(form)


def widget_markup() -> Markup:
    """The provider's widget, or nothing without a provider (or with one
    from before captcha, which draws its own)."""
    provider = captcha_provider()
    if provider is None:
        return Markup("")
    return Markup(provider().widget())


def script_markup() -> Markup:
    """What the provider's widget needs loaded on the page, or nothing."""
    provider = captcha_provider()
    if provider is None:
        return Markup("")
    return Markup(provider().script_tag())


def draw(form: str) -> Markup:
    """Everything a form's slot needs to ask for an answer: the provider's
    script and its widget. Nothing for a form that is not checked."""
    if not is_protected(form):
        return Markup("")
    return script_markup() + widget_markup()


def check(form: str, posted, remoteip=None) -> bool | None:
    """The answer to a form's ``*-submitting`` signal.

    None for a form that is not checked, which lets it through without
    touching the provider, so an answer the visitor drew for another form
    stays answerable. False refuses the submission, unless the provider
    verifies the answer in ``posted``. None as well without a provider, and
    with one from before captcha, which checks its forms itself. The log
    reports both.
    """
    if not is_protected(form):
        return None
    provider = captcha_provider()
    if provider is None:
        return None
    service = provider()
    return bool(service.verify(service.token_from(posted), remoteip))


def _class_name(cls) -> str:
    module = getattr(cls, "__module__", "")
    qualname = getattr(cls, "__qualname__", repr(cls))
    return f"{module}.{qualname}" if module else qualname
