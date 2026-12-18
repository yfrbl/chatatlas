"""Request-local language selection for the CLI and the loopback viewer."""

import json
from contextvars import ContextVar
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

language = ContextVar("language", default="de")


CATALOGS = {
    code: json.loads(
        (Path(__file__).parent / "translations" / f"{code}.json").read_text(
            encoding="utf-8"
        )
    )
    for code in ("de", "en")
}


def tr(key):
    return CATALOGS[language.get()][key]


def browser_labels():
    return {
        key: value
        for key, value in CATALOGS[language.get()].items()
        if key.startswith("js_")
    }


def count(n, noun):
    value = f"{n:,}"
    if language.get() == "de":
        value = value.replace(",", ".")
    return value + " " + tr(noun + ("_one" if n == 1 else "_many"))


def preferred(headers, default=None):
    cookie = SimpleCookie()
    try:
        cookie.load(headers.get("Cookie", ""))
    except CookieError:
        pass
    if "chatatlas_language" in cookie and cookie["chatatlas_language"].value in (
        "de",
        "en",
    ):
        return cookie["chatatlas_language"].value
    if default:
        return default
    choices = []
    for item in headers.get("Accept-Language", "").lower().split(","):
        tag, _, weight = item.strip().partition(";")
        locale = tag.split("-")[0]
        try:
            q = float(weight.strip().removeprefix("q=") or "1")
        except ValueError:
            continue
        if locale in ("de", "en") and 0 < q <= 1:
            choices.append((q, locale))
    return (
        max(choices, key=lambda pair: pair[0])[1]
        if choices
        else ("en" if headers.get("Accept-Language") else "de")
    )
