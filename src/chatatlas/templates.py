"""Shared autoescaping templates for the viewer and offline rendering tests."""

from flask import has_app_context, render_template
from jinja2 import Environment, PackageLoader, select_autoescape
from markupsafe import Markup

from . import language

offline = Environment(loader=PackageLoader("chatatlas"), autoescape=select_autoescape())


def trusted(renderer):
    """Adapt an HTML renderer that already escapes all archive fields."""
    return lambda *args, **kwargs: Markup(renderer(*args, **kwargs))


def render(name, **context):
    context.update(
        tr=language.tr,
        locale=language.language.get(),
        count_label=language.count,
        labels=language.browser_labels(),
        bundle=name,
    )
    filename = name + ".html"
    if has_app_context():
        return render_template(filename, **context)
    return offline.get_template(filename).render(**context)
