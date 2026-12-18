"""Request-local language selection for the CLI and the loopback viewer."""

from contextvars import ContextVar
from http.cookies import CookieError, SimpleCookie

language = ContextVar("language", default="de")


def tr(de, en):
    return en if language.get() == "en" else de


def count(n, de, en):
    """Format regular count nouns used by the viewer."""
    value = f"{n:,}"
    if language.get() == "de":
        value = value.replace(",", ".")
    return value + " " + tr(de[0] if n == 1 else de[1], en if n == 1 else en + "s")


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


def switch():
    target = tr("English", "Deutsch")
    return f'<button type="button" class="language" lang="{tr("en", "de")}" aria-label="{target}">{target}</button>'


JS = """
const tr=(de,en)=>document.documentElement.lang==='en'?en:de;
const countLabel=(n,singular,plural)=>n===1?singular:plural;
const languageButton=document.querySelector('.language');
languageButton.onclick=()=>{
 document.cookie='chatatlas_language='+languageButton.lang+'; Path=/; Max-Age=31536000; SameSite=Strict';
 location.reload();
};
"""
CSS = """
button.language{background:transparent;color:inherit;border:1px solid currentColor;border-radius:20px;font:500 12px/1.5 system-ui;padding:4px 10px;margin:0 0 0 auto;cursor:pointer}
button.language:hover{opacity:.75}
"""
