from flask import request
from jinja2 import pass_context
from markupsafe import Markup
from splent_framework.blueprints.base_blueprint import create_blueprint
from splent_framework.services.service_locator import register_service

from splent_io.splent_feature_captcha.services import (
    CaptchaService,
    accept_provider,
    older_provider,
    report_forms,
    script_markup,
    wanted_here,
    widget_markup,
)

__all__ = ["CaptchaService", "register_captcha_provider"]

captcha_bp = create_blueprint(__name__)


def register_captcha_provider(app, provider):
    """Make ``provider``, a subclass of CaptchaService, the captcha of
    every protected form. A provider calls it from its ``init_feature``.

    It is registered under the generic ``CaptchaService`` name, which this
    feature owns, so a route that checks an answer itself
    (``service_proxy("CaptchaService")``) works with any provider, and a
    refinement can still replace it with ``refine_service``. Raises
    TypeError for a class that does not implement the interface and
    RuntimeError for a second provider (see services.accept_provider).
    """
    accept_provider(app, provider)
    register_service(app, "CaptchaService", provider)


def init_feature(app):
    # config.py puts CAPTCHA_PROTECTED_FORMS in app.config, signals.py and
    # hooks.py wire the forms, and the provider the product installs
    # registers itself with register_captcha_provider.
    #
    # Whether the product has the forms the setting names is only known once
    # every feature has loaded and defined its signals, so the first request
    # asks, and the log says which ones never ask for an answer.
    app.before_request(report_forms)


def _page_blueprint() -> str | None:
    """The blueprint of the page being answered, None outside a request."""
    return request.blueprint if request else None


def inject_context_vars(app):
    # The captcha helpers for the forms that draw the widget themselves, the
    # same whichever provider is installed:
    #   {{ captcha_script() }}  (once on the page)
    #   {{ captcha_widget() }}  (inside the form)
    # Jinja passes the context of the template that calls them, whose name
    # tells the comment thread apart from the page it is drawn on. Both draw
    # nothing for a form the product left out of CAPTCHA_PROTECTED_FORMS,
    # whose answer would never be checked, so a third party's script is not
    # loaded for a widget nobody draws.
    #
    # A provider from before captcha checks its forms itself, whatever the
    # setting says, so they draw its widget as its own helpers did.
    @pass_context
    def captcha_widget(context=None):
        older = older_provider()
        if older is not None:
            return Markup(older().widget())
        if not wanted_here(getattr(context, "name", None), _page_blueprint()):
            return Markup("")
        return widget_markup()

    @pass_context
    def captcha_script(context=None):
        older = older_provider()
        if older is not None:
            return Markup(older().script_tag())
        if not wanted_here(getattr(context, "name", None), _page_blueprint()):
            return Markup("")
        return script_markup()

    return {"captcha_widget": captcha_widget, "captcha_script": captcha_script}
