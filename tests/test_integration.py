import re

import pytest
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

from longueuil_aweille.config import Settings
from longueuil_aweille.registration import RegistrationBot, RegistrationStatus
from longueuil_aweille.selectors import DEFAULT_CART_SELECTORS, DEFAULT_VERIFY_SELECTORS

SUCCESS_HTML = "<html><body><p>Place r&eacute;serv&eacute;e</p></body></html>"

ALREADY_ENROLLED_HTML = (
    "<html><body><p>Vous &ecirc;tes d&eacute;j&agrave; inscrit</p></body></html>"
)

VERIFY_VALID_HTML = """<html><body>
<input name="numero" type="text">
<input name="telephone" type="text">
<input name="action" type="submit">
<p>Voici les informations de votre dossier</p>
</body></html>"""

VERIFY_INVALID_HTML = """<html><body>
<input name="numero" type="text">
<input name="telephone" type="text">
<input name="action" type="submit">
<p>Le num&eacute;ro n'est pas valide</p>
</body></html>"""

VERIFY_ERROR_HTML = """<html><body>
<input name="numero" type="text">
<input name="telephone" type="text">
<input name="action" type="submit">
<p>Some unknown response</p>
</body></html>"""


async def test_verify_bot_invalid():
    from longueuil_aweille.verify import VerificationBot, VerificationStatus

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(
                body=VERIFY_INVALID_HTML, content_type="text/html; charset=utf-8"
            ),
        )
        await page.goto("http://mock-test.local/verify")

        bot = VerificationBot(
            carte_acces="01234567890123",
            telephone="5145551234",
            headless=True,
        )
        result = await bot._check_result(page)
        assert result == VerificationStatus.INVALID
        await browser.close()


async def test_verify_bot_valid():
    from longueuil_aweille.verify import VerificationBot, VerificationStatus

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(
                body=VERIFY_VALID_HTML, content_type="text/html; charset=utf-8"
            ),
        )
        await page.goto("http://mock-test.local/verify")

        bot = VerificationBot(
            carte_acces="01234567890123",
            telephone="5145551234",
            headless=True,
        )
        result = await bot._check_result(page)
        assert result == VerificationStatus.VALID
        await browser.close()


async def test_verify_bot_error_unknown():
    from longueuil_aweille.verify import VerificationBot, VerificationStatus

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(
                body=VERIFY_ERROR_HTML, content_type="text/html; charset=utf-8"
            ),
        )
        await page.goto("http://mock-test.local/verify")

        bot = VerificationBot(
            carte_acces="01234567890123",
            telephone="5145551234",
            headless=True,
        )
        result = await bot._check_result(page)
        assert result == VerificationStatus.ERROR
        await browser.close()


async def test_verify_fill_form():
    from longueuil_aweille.verify import VerificationBot

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(
                body=VERIFY_VALID_HTML, content_type="text/html; charset=utf-8"
            ),
        )
        await page.goto("http://mock-test.local/verify")

        bot = VerificationBot(
            carte_acces="01234567890123",
            telephone="5145551234",
            headless=True,
            selectors=DEFAULT_VERIFY_SELECTORS,
        )
        await bot._fill_form(page)

        carte_val = await page.locator("input[name='numero']").input_value()
        tel_val = await page.locator("input[name='telephone']").input_value()
        assert carte_val == "01234567890123"
        assert tel_val == "5145551234"
        await browser.close()


async def test_submit_detects_success():
    from longueuil_aweille.registration import RegistrationBot

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=SUCCESS_HTML, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/success")

        bot = RegistrationBot.__new__(RegistrationBot)
        bot.selectors = DEFAULT_CART_SELECTORS

        result = await bot._wait_for_result(page, timeout_ms=2000)
        assert "Place" in result and "serv" in result
        await browser.close()


async def test_submit_detects_already_enrolled():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(
                body=ALREADY_ENROLLED_HTML, content_type="text/html; charset=utf-8"
            ),
        )
        await page.goto("http://mock-test.local/enrolled")

        from longueuil_aweille.registration import RegistrationBot

        bot = RegistrationBot.__new__(RegistrationBot)
        bot.selectors = DEFAULT_CART_SELECTORS

        result = await bot._wait_for_result(page, timeout_ms=2000)
        assert "inscrit" in result
        await browser.close()


async def test_submit_returns_failed_on_unknown():
    unknown_html = """<html><body>
<button id="ctlMenuActionBas_ctlAppelPanierConfirm">Validate</button>
<p>Something unexpected</p>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=unknown_html, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/unknown")

        from longueuil_aweille.registration import RegistrationBot, RegistrationStatus

        bot = RegistrationBot.__new__(RegistrationBot)
        bot.selectors = DEFAULT_CART_SELECTORS

        status = await bot._submit(page)
        assert status == RegistrationStatus.FAILED
        await browser.close()


async def test_browse_scrapes_activities():
    from longueuil_aweille.browse import ActivityScraper
    from longueuil_aweille.status import ActivityStatus

    table_html = """<html><body>
<table>
<tr>
<td><img id="GrilleSelecteur" src="InscrDispo.png" alt="Disponible"></td>
<td>info</td>
<td>Swim Kids</td>
<td>Aquatics</td><td>5</td><td>12</td><td>Jan</td><td>Mar</td>
<td>City</td><td>10</td><td>50$</td><td>Lundi</td><td>18:00</td><td>Pool</td>
<td>Extra</td>
</tr>
</table>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=table_html, content_type="text/html; charset=utf-8"),
        )

        scraper = ActivityScraper(headless=True)
        await page.goto("http://mock-test.local/browse")
        await scraper._scrape_current_page(page)

        assert len(scraper.activities) == 1
        assert scraper.activities[0].name == "Swim Kids"
        assert scraper.activities[0].status == ActivityStatus.AVAILABLE
        await browser.close()


async def test_browse_scrapes_full_activity():
    from longueuil_aweille.browse import ActivityScraper
    from longueuil_aweille.status import ActivityStatus

    table_html = """<html><body>
<table>
<tr>
<td><img id="GrilleSelecteur" src="Complet.png" alt="Complet"></td>
<td>info</td>
<td>Yoga</td>
<td>Fitness</td><td>18</td><td>65</td><td>Feb</td><td>Apr</td>
<td>Studio</td><td>0</td><td>30$</td><td>Mercredi</td><td>19:00</td><td>Gym</td>
<td>Extra</td>
</tr>
</table>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=table_html, content_type="text/html; charset=utf-8"),
        )

        scraper = ActivityScraper(headless=True)
        await page.goto("http://mock-test.local/browse")
        await scraper._scrape_current_page(page)

        assert len(scraper.activities) == 1
        assert scraper.activities[0].status == ActivityStatus.FULL
        assert scraper.activities[0].spots == 0
        await browser.close()


async def test_browse_skips_short_rows():
    table_html = """<html><body>
<table>
<tr><td>header1</td><td>header2</td></tr>
</table>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=table_html, content_type="text/html; charset=utf-8"),
        )

        from longueuil_aweille.browse import ActivityScraper

        scraper = ActivityScraper(headless=True)
        await page.goto("http://mock-test.local/browse")
        await scraper._scrape_current_page(page)

        assert len(scraper.activities) == 0
        await browser.close()


async def test_retry_goto_succeeds_first_try():
    from longueuil_aweille.navigation import retry_goto

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        call_count = 0

        async def handle(route):
            nonlocal call_count
            call_count += 1
            await route.fulfill(body="<html><body>ok</body></html>", content_type="text/html")

        await page.route(re.compile(r".*"), handle)
        await retry_goto(page, "http://mock-test.local/page")
        assert call_count == 1
        await browser.close()


async def test_retry_goto_retries_on_failure():
    from longueuil_aweille.navigation import retry_goto

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        call_count = 0

        async def handle(route):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                await route.abort()
            else:
                await route.fulfill(body="<html><body>ok</body></html>", content_type="text/html")

        await page.route(re.compile(r".*"), handle)
        await retry_goto(page, "http://mock-test.local/page", max_retries=3)
        assert call_count == 3
        await browser.close()


async def test_retry_goto_raises_after_max_retries():
    from longueuil_aweille.navigation import retry_goto

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(re.compile(r".*"), lambda route: route.abort())

        with pytest.raises(PlaywrightError):
            await retry_goto(page, "http://mock-test.local/page", max_retries=2)
        await browser.close()


async def test_registration_fill_credentials():
    from longueuil_aweille.config import Participant, Settings
    from longueuil_aweille.registration import RegistrationBot

    cart_html = """<html><body>
<input id="ctlPanierActivites_ctlActivites_ctl00_ctlRow_ctlListeIdentification_ctlListe_itm0_ctlBloc_ctlDossier" type="text">
<input id="ctlPanierActivites_ctlActivites_ctl00_ctlRow_ctlListeIdentification_ctlListe_itm0_ctlBloc_ctlNip" type="text">
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=cart_html, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/cart")

        settings = Settings(
            activity_name="Test",
            participants=[
                Participant(
                    name="Test", age=10, carte_acces="01234567890123", telephone="5145551234"
                )
            ],
        )
        bot = RegistrationBot(settings)
        await bot._fill_credentials(page)

        dossier_val = await page.locator(
            "#ctlPanierActivites_ctlActivites_ctl00_ctlRow_ctlListeIdentification_ctlListe_itm0_ctlBloc_ctlDossier"
        ).input_value()
        nip_val = await page.locator(
            "#ctlPanierActivites_ctlActivites_ctl00_ctlRow_ctlListeIdentification_ctlListe_itm0_ctlBloc_ctlNip"
        ).input_value()
        assert dossier_val == "01234567890123"
        assert nip_val == "5145551234"
        await browser.close()


async def test_try_select_on_page_no_activity():
    from longueuil_aweille.config import Settings
    from longueuil_aweille.registration import RegistrationBot

    no_match_html = """<html><body>
<table><tr><td>Some other activity</td></tr></table>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(
                body=no_match_html, content_type="text/html; charset=utf-8"
            ),
        )
        await page.goto("http://mock-test.local/search")

        settings = Settings(activity_name="Nonexistent Activity")
        bot = RegistrationBot(settings)
        result = await bot._try_select_on_page(page)
        assert result is None
        await browser.close()


async def test_try_select_activity_full():
    from longueuil_aweille.config import Settings
    from longueuil_aweille.registration import RegistrationBot, RegistrationStatus

    full_html = """<html><body>
<table><tr>
<td><input type="image" id="SomeSelecteur" src="InscrDispo.png"></td>
<td>Test Activity</td><td>COMPLET</td>
</tr></table>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=full_html, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/search")

        settings = Settings(activity_name="Test Activity")
        bot = RegistrationBot(settings)
        result = await bot._try_select_on_page(page)
        assert result == RegistrationStatus.ACTIVITY_FULL
        await browser.close()


async def test_try_select_activity_cancelled():
    from longueuil_aweille.config import Settings
    from longueuil_aweille.registration import RegistrationBot, RegistrationStatus

    cancelled_html = """<html><body>
<table><tr>
<td><input type="image" id="SomeSelecteur" src="InscrDispo.png"></td>
<td>Test Activity</td><td>ANNUL&Eacute;E</td>
</tr></table>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(
                body=cancelled_html, content_type="text/html; charset=utf-8"
            ),
        )
        await page.goto("http://mock-test.local/search")

        settings = Settings(activity_name="Test Activity")
        bot = RegistrationBot(settings)
        result = await bot._try_select_on_page(page)
        assert result == RegistrationStatus.ACTIVITY_CANCELLED
        await browser.close()


async def test_try_select_never_available():
    from longueuil_aweille.config import Settings
    from longueuil_aweille.registration import RegistrationBot, RegistrationStatus

    never_html = """<html><body>
<table><tr>
<td><input type="image" id="SomeSelecteur" src="JamaisDispo.png"></td>
<td>Test Activity</td>
</tr></table>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=never_html, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/search")

        settings = Settings(activity_name="Test Activity")
        bot = RegistrationBot(settings)
        result = await bot._try_select_on_page(page)
        assert result == RegistrationStatus.REGISTRATION_NEVER_AVAILABLE
        await browser.close()


async def test_try_select_not_yet():
    from longueuil_aweille.config import Settings
    from longueuil_aweille.registration import RegistrationBot, RegistrationStatus

    not_yet_html = """<html><body>
<table><tr>
<td><input type="image" id="SomeSelecteur" src="NotNow.png"></td>
<td>Test Activity</td>
</tr></table>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=not_yet_html, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/search")

        settings = Settings(activity_name="Test Activity")
        bot = RegistrationBot(settings)
        result = await bot._try_select_on_page(page)
        assert result == RegistrationStatus.NOT_YET_OPEN
        await browser.close()


async def test_submit_invalid_credentials():
    invalid_html = """<html><body>
<button id="ctlMenuActionBas_ctlAppelPanierConfirm">Validate</button>
<p>Aucun dossier n'a &eacute;t&eacute; retrouv&eacute;</p>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=invalid_html, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/submit")

        from longueuil_aweille.registration import RegistrationBot, RegistrationStatus

        bot = RegistrationBot.__new__(RegistrationBot)
        bot.selectors = DEFAULT_CART_SELECTORS

        status = await bot._submit(page)
        assert status == RegistrationStatus.INVALID_CREDENTIALS
        await browser.close()


async def test_submit_age_criteria_not_met():
    age_html = """<html><body>
<button id="ctlMenuActionBas_ctlAppelPanierConfirm">Validate</button>
<p>ne r&eacute;pond pas au crit&egrave;re d'&acirc;ge</p>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=age_html, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/submit")

        from longueuil_aweille.registration import RegistrationBot, RegistrationStatus

        bot = RegistrationBot.__new__(RegistrationBot)
        bot.selectors = DEFAULT_CART_SELECTORS

        status = await bot._submit(page)
        assert status == RegistrationStatus.AGE_CRITERIA_NOT_MET
        await browser.close()


async def test_submit_error_on_page():
    error_html = """<html><body>
<button id="ctlMenuActionBas_ctlAppelPanierConfirm">Validate</button>
<p>Erreur du syst&egrave;me</p>
</body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=error_html, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/submit")

        from longueuil_aweille.registration import RegistrationBot, RegistrationStatus

        bot = RegistrationBot.__new__(RegistrationBot)
        bot.selectors = DEFAULT_CART_SELECTORS

        status = await bot._submit(page)
        assert status == RegistrationStatus.FAILED
        await browser.close()


async def test_verify_run_valid():
    from longueuil_aweille.verify import VerificationBot, VerificationStatus

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(
                body=VERIFY_VALID_HTML, content_type="text/html; charset=utf-8"
            ),
        )

        bot = VerificationBot(
            carte_acces="01234567890123",
            telephone="5145551234",
            headless=True,
            selectors=DEFAULT_VERIFY_SELECTORS,
        )
        bot.verification_url = "http://mock-test.local/verify"

        async def mock_run():
            page_obj = await context.new_page()
            await page_obj.route(
                re.compile(r".*"),
                lambda route: route.fulfill(
                    body=VERIFY_VALID_HTML, content_type="text/html; charset=utf-8"
                ),
            )
            await page_obj.goto("http://mock-test.local/verify")
            await bot._fill_form(page_obj)
            await page_obj.locator(DEFAULT_VERIFY_SELECTORS.submit_button).first.click()
            result = await bot._check_result(page_obj)
            return result

        result = await mock_run()
        assert result == VerificationStatus.VALID
        await browser.close()


async def test_fetch_registration_window():
    from datetime import datetime

    from longueuil_aweille.dates import fetch_registration_window

    dates_html = """<html><body>
    <table><tr>
    <td>
      <input type="image" id="infoBtn" title="dates d'inscription" onclick="document.getElementById('datesModal').style.display='block';">
    </td>
    </tr></table>
    <div id="datesModal">
      <table class="DatesInscriptions">
        <tr>
          <td class="Lieu">Internet</td>
          <td class="Clientele">Résident</td>
          <td class="Dates">16 Septembre 2026, 18:30</td>
          <td class="Dates">30 Septembre 2026, 08:00</td>
        </tr>
      </table>
      <a id="ctlFermer" onclick="document.getElementById('datesModal').style.display='none';">Fermer</a>
    </div>
    </body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=dates_html, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/dates")

        container = page.locator("table tr td").first
        window = await fetch_registration_window(container, page)

        assert window is not None
        assert window.raw_resident_start == "16 Septembre 2026, 18:30"
        assert window.resident_start == datetime(2026, 9, 16, 18, 30)
        assert window.resident_end == datetime(2026, 9, 30, 8, 0)
        await browser.close()


async def test_try_select_not_yet_no_selecteur():
    html = """<html><body>
    <table>
      <tr>
        <td>Parent et enfant 3</td>
        <td>VLNAEPE3</td>
        <td>Sam. 10:25-10:55</td>
        <td><input type="image" id="infoBtn" title="dates d'inscription"></td>
        <td>Inscription non disponible actuellement</td>
      </tr>
    </table>
    </body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=html, content_type="text/html; charset=utf-8"),
        )
        await page.goto("http://mock-test.local/search")

        settings = Settings(activity_name="Parent et enfant 3")
        bot = RegistrationBot(settings)
        result = await bot._try_select_on_page(page)
        assert result == RegistrationStatus.NOT_YET_OPEN
        await browser.close()


async def test_try_select_with_schedule_filter():
    html = """<html><body>
    <table>
      <tr>
        <td>Parent et enfant 3</td>
        <td>Sam. 12:10-12:40</td>
        <td><input type="image" id="Selecteur1" src="Selecteur.gif"></td>
      </tr>
      <tr>
        <td>Parent et enfant 3</td>
        <td>Sam. 10:25-10:55</td>
        <td><input type="image" id="Selecteur2" src="Selecteur.gif"></td>
      </tr>
    </table>
    <button id="ctlGrille_ctlMenuActionsBas_ctlAppelPanierIdent" onclick="window.location.href='/PagePanier.fr.aspx'">Cart</button>
    </body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        async def route_handler(route):
            if "PagePanier" in route.request.url:
                await route.fulfill(
                    body="<html><head><title>Panier</title></head><body>Panier Content</body></html>",
                    content_type="text/html; charset=utf-8",
                )
            else:
                await route.fulfill(body=html, content_type="text/html; charset=utf-8")

        await page.route(re.compile(r".*"), route_handler)
        await page.goto("http://mock-test.local/search")

        # Looking specifically for 10:25
        settings = Settings(activity_name="Parent et enfant 3", schedule="10:25")
        bot = RegistrationBot(settings)
        result = await bot._try_select_on_page(page)
        assert result == RegistrationStatus.SUCCESS
        await browser.close()


async def test_navigate_to_search_full():
    from longueuil_aweille.navigation import navigate_to_search

    search_html = """<html><body>
    <button id="c-p-bn">Accepter cookies</button>
    <a href="#domaines">Domaines</a>
    <a href="#dispos">Disponibilités</a>
    <li class="rtLI">
        <span>Activités aquatiques</span>
        <input type="checkbox" class="rtChk">
    </li>
    <input type="radio" name="ctlSelDisponibilite" value="ctlDispoSeulement">
    <input type="text" id="ctlBlocRecherche_ctlMotsCles_ctlMotsCle">
    <button id="ctlBlocRecherche_ctlRechercher" onclick="const t = document.createElement('table'); t.className = 'tabDonnees'; t.innerHTML = '<tr><td>result</td></tr>'; document.body.appendChild(t);">Rechercher</button>
    </body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=search_html, content_type="text/html; charset=utf-8"),
        )

        await navigate_to_search(
            page,
            registration_url="http://mock-test.local/portal",
            activity_name="Parent et enfant 3",
            domain="Activités aquatiques",
            available_only=True,
        )

        # Verify input was filled and table was populated
        input_val = await page.locator("#ctlBlocRecherche_ctlMotsCles_ctlMotsCle").input_value()
        assert input_val == "Parent et enfant 3"
        table_count = await page.locator("table").count()
        assert table_count > 0
        await browser.close()


async def test_navigate_to_search_unknown_domain_raises():
    from longueuil_aweille.navigation import DomainNotFoundError, navigate_to_search

    html = """<html><body>
    <li class="rtLI"><span>Activit&eacute;s aquatiques</span><input type="checkbox" class="rtChk"></li>
    <li class="rtLI"><span>Sports</span><input type="checkbox" class="rtChk"></li>
    <a href="#domaines">Domaines</a>
    </body></html>"""

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(body=html, content_type="text/html; charset=utf-8"),
        )

        with pytest.raises(DomainNotFoundError) as exc_info:
            await navigate_to_search(
                page,
                registration_url="http://mock-test.local/portal",
                domain="Bad Domain",
            )

        assert exc_info.value.domain == "Bad Domain"
        assert "Activités aquatiques" in exc_info.value.available_domains
        assert "Sports" in exc_info.value.available_domains
        await browser.close()


LIVE_RESULTS_HTML = """<html><body>
<table class="tabDonnees">
  <tr><td>header</td><td>only</td></tr>
  <tr>
    <td><input type="image" id="ctlGrille_ctlGrilleActivite_ctlListeAct_ctl01_ctlLigneAct_ctlSelectionPanier_ctlImageButtonSelecteur" src="../../../Img/BT_Panier_IN.gif"></td>
    <td>
      <img id="ctlGrille_ctlGrilleActivite_ctlListeAct_ctl01_ctlLigneAct_ctlInfoInscription_ctlListeClientele_ctl00_ctlImg" src="../../../DepotFichier/SituationInsc/04.gif" alt="Inscription Internet permise pour les r&eacute;sidents">
      <input type="image" id="ctlGrille_ctlGrilleActivite_ctlListeAct_ctl01_ctlLigneAct_ctlInfoInscription_ctlInfoInscr" title="Cliquer pour voir les dates d'inscription">
    </td>
    <td>Natation adulte 1<br>VLNAAA1<br>COMPLET</td>
    <td>Activit&eacute;s aquatiques (Vieux-Longueuil)</td>
    <td>13</td><td>99</td>
    <td>11 Janvier 2027</td><td>8 Mars 2027</td>
    <td>R&eacute;gie Aquatique</td><td>0</td><td>55 $</td>
    <td>Lun.</td><td>20:45-21:30</td><td>Centre Olympia</td>
  </tr>
  <tr>
    <td><input type="image" id="ctlGrille_ctlGrilleActivite_ctlListeAct_ctl06_ctlLigneAct_ctlSelectionPanier_ctlImageButtonSelecteur" src="../../../Img/BT_Panier_IN.gif"></td>
    <td>
      <img id="ctlGrille_ctlGrilleActivite_ctlListeAct_ctl06_ctlLigneAct_ctlInfoInscription_ctlListeClientele_ctl00_ctlImg" src="../../../DepotFichier/SituationInsc/04.gif" alt="Inscription Internet permise pour les r&eacute;sidents">
      <input type="image" id="ctlGrille_ctlGrilleActivite_ctlListeAct_ctl06_ctlLigneAct_ctlInfoInscription_ctlInfoInscr" title="Cliquer pour voir les dates d'inscription">
    </td>
    <td>Natation adulte 2<br>VLNAAA2</td>
    <td>Activit&eacute;s aquatiques (Vieux-Longueuil)</td>
    <td>13</td><td>99</td>
    <td>14 Janvier 2027</td><td>11 Mars 2027</td>
    <td>R&eacute;gie Aquatique</td><td>3</td><td>55 $</td>
    <td>Jeu.</td><td>09:00-09:45</td><td>Centre Olympia</td>
  </tr>
  <tr>
    <td></td>
    <td>
      <input type="image" id="ctlGrille_ctlGrilleActivite_ctlListeAct_ctl07_ctlLigneAct_ctlInfoInscription_ctlInfoInscr" title="Cliquer pour voir les dates d'inscription">
    </td>
    <td>Parent-b&eacute;b&eacute;<br>VLNPB1</td>
    <td>Activit&eacute;s aquatiques (Vieux-Longueuil)</td>
    <td>1</td><td>3</td>
    <td>14 Janvier 2027</td><td>11 Mars 2027</td>
    <td>R&eacute;gie Aquatique</td><td>0</td><td>55 $</td>
    <td>Sam.</td><td>10:25-10:55</td><td>Centre Olympia</td>
  </tr>
</table>
<table class="DatesInscriptions">
  <tr><td class="Lieu"><strong>Internet</strong></td><td class="Clientele"><strong>R&eacute;sident</strong></td><td class="Dates">1 D&eacute;cembre 2026, 18:30</td><td class="Dates">11 Janvier 2027, 08:00</td></tr>
  <tr><td class="Clientele"><strong>Non-r&eacute;sident</strong></td><td class="Dates">7 D&eacute;cembre 2026, 19:00</td><td class="Dates">11 Janvier 2027, 08:00</td></tr>
</table>
<a id="ctlGrille_ctlBulleDates_ctlFermer">Fermer</a>
</body></html>"""


async def test_browse_parses_live_dom_structure():
    from longueuil_aweille.browse import ActivityScraper
    from longueuil_aweille.status import ActivityStatus

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()
        await page.route(
            re.compile(r".*"),
            lambda route: route.fulfill(
                body=LIVE_RESULTS_HTML, content_type="text/html; charset=utf-8"
            ),
        )
        await page.goto("http://mock-test.local/browse")

        scraper = ActivityScraper(headless=True)
        await scraper._scrape_current_page(page)

        assert len(scraper.activities) == 3

        full, available, not_open = scraper.activities
        assert full.name == "Natation adulte 1"
        assert full.code == "VLNAAA1"
        assert full.status == ActivityStatus.FULL
        assert full.spots == 0
        assert full.registration_dates is not None
        assert full.registration_dates.resident_start == "1 Décembre 2026, 18:30"

        assert available.name == "Natation adulte 2"
        assert available.code == "VLNAAA2"
        assert available.status == ActivityStatus.AVAILABLE
        assert available.spots == 3
        assert available.days == "Jeu."
        assert available.times == "09:00-09:45"
        assert available.location == "Centre Olympia"

        assert not_open.name == "Parent-bébé"
        assert not_open.status == ActivityStatus.NOT_YET
        await browser.close()


async def test_retry_goto_raises_cloudflare_challenge_error():
    from longueuil_aweille.navigation import CloudflareChallengeError, retry_goto

    calls = 0

    async def handle(route):
        nonlocal calls
        calls += 1
        await route.fulfill(
            body="<html><head><title>Just a moment...</title></head><body>Verifying</body></html>",
            content_type="text/html; charset=utf-8",
        )

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()
        await page.route(re.compile(r".*"), handle)

        with pytest.raises(CloudflareChallengeError, match="headed mode"):
            await retry_goto(page, "http://mock-test.local/portal")

        assert calls == 1
        await browser.close()
