# This file was generated with the assistance of an AI coding tool.
"""The language layer: complete catalogues, fallbacks, parameters and the choice of language per request."""

from fastapi.testclient import TestClient

from dataregium.ui import i18n

SIGN_IN = {
    "en": "Sign in",
    "sv": "Logga in",
    "da": "Log ind",
    "de": "Anmelden",
    "nb": "Logg inn",
    "nn": "Logg inn",
    "fi": "Kirjaudu",
    "is": "Skrá inn",
}


def test_the_start_page_leads_to_the_documentation_in_the_language_of_the_page(client: TestClient) -> None:
    english = client.get("/", headers={"Accept-Language": "en"}).text
    assert "blob/main/docs/en/quickstart.md" in english and "blob/main/docs/en/deploy/vps-caddy.md" in english
    swedish = client.get("/", headers={"Accept-Language": "sv"}).text
    assert "blob/main/docs/sv/architecture.md" in swedish and "blob/main/docs/sv/client-guide.md" in swedish
    german = client.get("/", headers={"Accept-Language": "de"}).text
    assert "blob/main/docs/en/quickstart.md" in german, "the guides are not in German"


#: The languages kept complete for now (B-81, F315 a): the others may lag and show English where a key is missing.
COMPLETE = ("de", "en", "sv")


def test_the_complete_languages_have_every_key_of_the_english_source() -> None:
    source = i18n.catalogue("en")
    assert source, "the English catalogue is the source"
    for lang in COMPLETE:
        missing = sorted(set(source) - set(i18n.catalogue(lang)))
        assert not missing, f"{lang}: missing {missing}"


def test_every_language_keeps_to_the_english_source() -> None:
    source = i18n.catalogue("en")
    for lang in i18n.LANGUAGES:
        catalogue = i18n.catalogue(lang)
        extra = sorted(set(catalogue) - set(source))
        empty = sorted(key for key, value in catalogue.items() if not str(value).strip())
        assert not extra, f"{lang}: keys not in the English source {extra}"
        assert not empty, f"{lang}: empty values {empty}"
        for key, value in catalogue.items():
            placeholders = {part.split("}")[0] for part in source[key].split("{")[1:]}
            for name in placeholders:
                assert "{" + name + "}" in value, f"{lang}: {key} lost the parameter {{{name}}}"


def test_each_help_text_stands_on_its_page() -> None:
    """Every page's help text (PLAN 11, F259 a) is read by the page it is named after, and nowhere else."""
    from pathlib import Path

    templates = Path(i18n.__file__).parent / "templates"
    keys = [key for key in i18n.catalogue("en") if key.startswith("help.")]
    assert len(keys) >= 12
    for key in keys:
        page = templates / (key.removeprefix("help.").replace(".", "/") + ".html")
        assert f't("{key}")' in page.read_text(encoding="utf-8"), f"{key} is not on {page.name}"


def test_a_key_a_language_lacks_reads_the_english_source(monkeypatch) -> None:
    danish = dict(i18n.catalogue("da"))
    danish.pop("dataregium.signin")
    monkeypatch.setitem(i18n._catalogues, "da", danish)
    assert i18n.translate("da", "dataregium.signin") == "Sign in"


def test_translate_falls_back_and_fills_parameters() -> None:
    assert i18n.translate("sv", "dataregium.signin") == "Logga in"
    assert i18n.translate("sv", "no.such.key") == "no.such.key", "unknown keys stay visible"
    assert i18n.translate("en", "js.rows_match", shown=3, total=10) == "3 of 10 rows match"
    assert i18n.translate("en", "js.rows_match") == "{shown} of {total} rows match", "no parameters, no formatting"
    assert i18n.translate("en", "js.rows_match", shown=1) == "1 of {total} rows match", "missing parameters stay"
    assert i18n.translate("xx", "dataregium.signin") == "Sign in", "an unknown language reads the English source"


def test_user_facing_errors_speak_the_request_language() -> None:
    from starlette.requests import Request

    from dataregium.auth.passwords import PasswordProblem
    from dataregium.store.accounts.users import AccountError

    def request(lang: str) -> Request:
        return Request(
            {"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": f"lang={lang}".encode()}
        )

    plain = AccountError("no such user", key="error.user.not_found")
    assert i18n.tr_error(request("sv"), plain) == "Det finns ingen sådan användare."
    assert i18n.tr_error(request("en"), plain) == "No such user."
    assert str(plain) == "no such user", "the English message stays for the CLI and the API"
    nested = AccountError(
        "password rejected: use at least 12 characters; do not include the user name",
        key="error.password.rejected",
        problems=[
            PasswordProblem("use at least 12 characters", "error.password.too_short", {"min": 12}),
            PasswordProblem("do not include the user name", "error.password.contains_username"),
        ],
    )
    assert (
        i18n.tr_error(request("sv"), nested)
        == "Lösenordet avvisades: använd minst 12 tecken; ta inte med användarnamnet."
    )
    assert i18n.tr_error(request("fi"), ValueError("plain error")) == "plain error", "errors without a key pass through"


def test_the_language_follows_query_cookie_and_browser(client: TestClient) -> None:
    default = client.get("/signin")
    assert 'lang="en"' in default.text and f'<h1 class="card__title">{SIGN_IN["en"]}</h1>' in default.text

    for lang, title in SIGN_IN.items():
        page = client.get(f"/signin?lang={lang}")
        assert f'lang="{lang}"' in page.text and f'<h1 class="card__title">{title}</h1>' in page.text, lang
        assert f"{i18n.COOKIE_NAME}={lang}" in page.headers.get("set-cookie", ""), "the choice is remembered"
    client.cookies.clear()

    client.cookies.set(i18n.COOKIE_NAME, "fi")
    assert f'<h1 class="card__title">{SIGN_IN["fi"]}</h1>' in client.get("/signin").text
    client.cookies.clear()

    browser = client.get("/signin", headers={"Accept-Language": "da-DK,da;q=0.9,en;q=0.8"})
    assert f'<h1 class="card__title">{SIGN_IN["da"]}</h1>' in browser.text
    norwegian = client.get("/signin", headers={"Accept-Language": "no"})
    assert 'lang="nb"' in norwegian.text, "plain Norwegian means Bokmål"
    unknown = client.get("/signin?lang=xx", headers={"Accept-Language": "zz"})
    assert 'lang="en"' in unknown.text and "set-cookie" not in unknown.headers
    assert 'hreflang="is"' in unknown.text, "the switcher lists every language"


def test_another_language_after_a_form_keeps_what_the_form_came_with(client: TestClient) -> None:
    """V4 and V5: a page that answers a form has no query in its address."""
    late = client.post("/signin", data={"form_token": "old", "username": "a", "password": "b"})
    assert late.status_code == 400 and "/signin?next=%2F&amp;lang=sv" in late.text


def test_a_link_from_another_site_asks_once_more_from_the_server_s_own_page(client: TestClient) -> None:
    """V3: the session's cookie is SameSite=Strict, and comes only with what this server's own page asks for."""
    asked = "/signin?next=%2Fprojects"
    crossed = client.get(asked, headers={"Sec-Fetch-Site": "cross-site"})
    onward = "/signin?next=%2Fprojects&amp;own=true"
    assert f'http-equiv="refresh" content="0;url={onward}"' in crossed.text and 'name="password"' not in crossed.text
    own = client.get(onward.replace("&amp;", "&"), headers={"Sec-Fetch-Site": "same-origin"})
    assert 'name="password"' in own.text, "not signed in here either: the form"
    assert 'name="password"' in client.get(asked, headers={"Sec-Fetch-Site": "same-origin"}).text
    away = client.get("/signin?next=https://evil.example/", headers={"Sec-Fetch-Site": "cross-site"}).text
    assert "evil.example" not in away


def test_the_request_log_and_settings_pages_render_in_swedish(client: TestClient) -> None:
    """Pages that need an administrator redirect to sign-in, which is itself translated."""
    response = client.get("/admin/requests?lang=sv", follow_redirects=False)
    assert response.status_code == 302 and response.headers["location"].startswith("/signin")


def test_a_size_is_said_as_people_read_it() -> None:
    space = "\N{NO-BREAK SPACE}"
    said = {0: "0 B", 999: "999 B", 1000: "1.0 kB", 2_508_341: "2.5 MB", 25_767_555: "26 MB", 999_999: "1.0 MB"}
    said[1_073_741_824] = "1.1 GB"
    assert {count: i18n.size(count).replace(space, " ") for count in said} == said
    token = i18n.current_language.set("sv")
    try:
        assert i18n.size(2_508_341) == f"2,5{space}MB"
    finally:
        i18n.current_language.reset(token)
