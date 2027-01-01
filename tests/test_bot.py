"""Tests for RegistrationBot."""

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from longueuil_aweille.config import Participant, Settings
from longueuil_aweille.dates import RegistrationWindow
from longueuil_aweille.registration import RegistrationBot
from longueuil_aweille.selectors import DEFAULT_CART_SELECTORS, CartSelectors
from longueuil_aweille.status import RegistrationStatus


class _FakePlaywrightContext:
    def __init__(self, playwright: MagicMock) -> None:
        self._playwright = playwright

    async def __aenter__(self) -> MagicMock:
        return self._playwright

    async def __aexit__(self, *_args: object) -> None:
        return None


class _FakeLocator:
    def __init__(self, page: _FakePage) -> None:
        self._page = page

    @property
    def first(self) -> _FakeLocator:
        return self

    async def count(self) -> int:
        return self._page.counts.get("count", 0)

    async def click(self) -> None:
        return None

    async def inner_text(self) -> str:
        return self._page.text

    async def wait_for(self, state: str, timeout: int) -> None:
        _ = (state, timeout)


class _FakePage:
    def __init__(self, text: str = "", counts: dict[str, int] | None = None) -> None:
        self.text = text
        self.counts = counts or {}

    def locator(self, _selector: str) -> _FakeLocator:
        return _FakeLocator(self)

    async def wait_for_load_state(self, _state: str) -> None:
        return None


def _make_bot() -> RegistrationBot:
    return RegistrationBot(
        Settings(
            domain="Test Domain",
            activity_name="Test Activity",
            participants=[
                Participant(
                    name="Test", age=10, carte_acces="01234567890123", telephone="5145551234"
                )
            ],
        )
    )


def test_bot_creation():
    """Test that RegistrationBot can be instantiated with Settings."""
    settings = Settings(
        domain="Test Domain",
        activity_name="Test Activity",
        participants=[
            Participant(name="Test", age=10, carte_acces="01234567890123", telephone="5145551234")
        ],
    )
    bot = RegistrationBot(settings)
    assert bot.settings == settings
    assert bot.selectors == DEFAULT_CART_SELECTORS
    assert bot.last_activity_status is None


def test_bot_with_custom_selectors():
    """Test that RegistrationBot accepts custom selectors."""

    custom_selectors = CartSelectors(
        cart_button="#custom-cart",
        dossier_input_template="#custom-dossier-{i:02d}",
        nip_input_template="#custom-nip-{i:02d}",
        unregister_button_template="#custom-unregister-{i:02d}",
        validate_button="#custom-validate",
    )

    settings = Settings(
        domain="Test Domain",
        activity_name="Test Activity",
        participants=[
            Participant(name="Test", age=10, carte_acces="01234567890123", telephone="5145551234")
        ],
    )

    bot = RegistrationBot(settings, selectors=custom_selectors)
    assert bot.selectors == custom_selectors


def test_registration_status_enum():
    """Test that all RegistrationStatus values are accessible."""
    assert RegistrationStatus.SUCCESS.value == "success"
    assert RegistrationStatus.ALREADY_ENROLLED.value == "already_enrolled"
    assert RegistrationStatus.INVALID_CREDENTIALS.value == "invalid_credentials"
    assert RegistrationStatus.AGE_CRITERIA_NOT_MET.value == "age_criteria_not_met"
    assert RegistrationStatus.ACTIVITY_FULL.value == "activity_full"
    assert RegistrationStatus.ACTIVITY_CANCELLED.value == "activity_cancelled"
    assert RegistrationStatus.REGISTRATION_NEVER_AVAILABLE.value == "registration_never_available"
    assert RegistrationStatus.NOT_YET_OPEN.value == "not_yet_open"
    assert RegistrationStatus.DRY_RUN.value == "dry_run"
    assert RegistrationStatus.FAILED.value == "failed"
    assert RegistrationStatus.TIMEOUT.value == "timeout"


def test_default_selectors():
    """Test that DEFAULT_CART_SELECTORS has all required fields."""
    assert DEFAULT_CART_SELECTORS.cart_button == "#ctlGrille_ctlMenuActionsBas_ctlAppelPanierIdent"
    assert DEFAULT_CART_SELECTORS.validate_button == "#ctlMenuActionBas_ctlAppelPanierConfirm"
    assert "{i:02d}" in DEFAULT_CART_SELECTORS.dossier_input_template
    assert "{i:02d}" in DEFAULT_CART_SELECTORS.nip_input_template


def test_selector_template_formatting():
    """Test that selector templates format correctly."""
    result = DEFAULT_CART_SELECTORS.dossier_input_template.format(i=0)
    assert "ctl00" in result

    result = DEFAULT_CART_SELECTORS.dossier_input_template.format(i=5)
    assert "ctl05" in result

    result = DEFAULT_CART_SELECTORS.dossier_input_template.format(i=10)
    assert "ctl10" in result


async def test_submit_success_place_reservee():
    bot = _make_bot()
    page = _FakePage(text="Place réservée - confirmation envoyée")
    assert await bot._submit(page) == RegistrationStatus.SUCCESS


async def test_submit_error_takes_priority_over_confirmation_wording():
    bot = _make_bot()
    page = _FakePage(text="Erreur lors de la confirmation de votre inscription")
    assert await bot._submit(page) == RegistrationStatus.FAILED


async def test_submit_already_enrolled():
    bot = _make_bot()
    page = _FakePage(text="Vous êtes déjà inscrit à cette activité")
    assert await bot._submit(page) == RegistrationStatus.ALREADY_ENROLLED


async def test_submit_invalid_credentials():
    bot = _make_bot()
    page = _FakePage(text="Aucun dossier n'a été retrouvé")
    assert await bot._submit(page) == RegistrationStatus.INVALID_CREDENTIALS


async def test_submit_age_criteria():
    bot = _make_bot()
    page = _FakePage(text="Ne répond pas au critère d'âge")
    assert await bot._submit(page) == RegistrationStatus.AGE_CRITERIA_NOT_MET


async def test_unregister_returns_false_when_no_buttons_found():
    bot = _make_bot()
    page = _FakePage(text="Votre panier est vide", counts={"count": 0})
    assert await bot._unregister_participants(page) is False


async def test_unregister_returns_false_when_not_confirmed():
    bot = _make_bot()
    page = _FakePage(text="Page inattendue", counts={"count": 1})
    assert await bot._unregister_participants(page) is False


async def test_unregister_returns_true_when_confirmed():
    bot = _make_bot()
    page = _FakePage(text="Nouveau tarif ajusté : N/A - 0,00 $", counts={"count": 1})
    assert await bot._unregister_participants(page) is True


def _make_fake_playwright() -> tuple[MagicMock, MagicMock]:
    pw = MagicMock()
    browser = MagicMock()
    context = MagicMock()
    page = MagicMock()
    browser.close = AsyncMock()
    browser.new_context = AsyncMock(return_value=context)
    context.new_page = AsyncMock(return_value=page)
    pw.chromium.launch = AsyncMock(return_value=browser)
    return pw, browser


async def test_run_single_session_dry_run_skips_submit():
    bot = _make_bot()
    bot.settings.dry_run = True
    pw, browser = _make_fake_playwright()
    bot._wait_and_select_activity = AsyncMock(return_value=RegistrationStatus.SUCCESS)
    bot._fill_credentials = AsyncMock()
    bot._submit = AsyncMock()

    with (
        patch(
            "longueuil_aweille.registration.async_playwright",
            return_value=_FakePlaywrightContext(pw),
        ),
        patch("longueuil_aweille.registration.navigate_to_search", new=AsyncMock()),
    ):
        result = await bot._run_single_session()

    assert result == RegistrationStatus.DRY_RUN
    bot._fill_credentials.assert_awaited_once()
    bot._submit.assert_not_awaited()
    browser.close.assert_awaited_once()


async def test_run_single_session_submits_when_not_dry_run():
    bot = _make_bot()
    bot.settings.headless = True
    pw, browser = _make_fake_playwright()
    bot._wait_and_select_activity = AsyncMock(return_value=RegistrationStatus.SUCCESS)
    bot._fill_credentials = AsyncMock()
    bot._submit = AsyncMock(return_value=RegistrationStatus.SUCCESS)

    with (
        patch(
            "longueuil_aweille.registration.async_playwright",
            return_value=_FakePlaywrightContext(pw),
        ),
        patch("longueuil_aweille.registration.navigate_to_search", new=AsyncMock()),
    ):
        result = await bot._run_single_session()

    assert result == RegistrationStatus.SUCCESS
    bot._fill_credentials.assert_awaited_once()
    bot._submit.assert_awaited_once()
    browser.close.assert_awaited_once()


async def test_wait_and_select_activity_survives_transient_refresh_error():
    bot = _make_bot()
    bot.settings.timeout = 5
    bot.settings.refresh_interval = 0.01
    page = MagicMock()
    page.reload = AsyncMock(side_effect=RuntimeError("network blip"))
    page.wait_for_selector = AsyncMock()
    bot._find_and_select_activity = AsyncMock(side_effect=[None, RegistrationStatus.SUCCESS])

    result = await bot._wait_and_select_activity(page)

    assert result == RegistrationStatus.SUCCESS
    page.reload.assert_awaited_once()


async def test_wait_and_select_activity_survives_transient_find_error():
    bot = _make_bot()
    bot.settings.timeout = 5
    bot.settings.refresh_interval = 0.01
    page = MagicMock()
    page.reload = AsyncMock()
    page.wait_for_selector = AsyncMock()
    bot._find_and_select_activity = AsyncMock(
        side_effect=[RuntimeError("DOM blip"), RegistrationStatus.SUCCESS]
    )

    result = await bot._wait_and_select_activity(page)

    assert result == RegistrationStatus.SUCCESS
    page.reload.assert_awaited_once()


async def test_wait_and_select_activity_sleeps_until_fifteen_seconds_before_open():
    bot = _make_bot()
    bot.settings.refresh_interval = 0.01
    bot.registration_window = RegistrationWindow(
        resident_start=datetime.now() + timedelta(seconds=100),
        raw_resident_start="16 Septembre 2026, 18:30",
    )
    page = MagicMock()
    page.reload = AsyncMock()
    page.wait_for_selector = AsyncMock()
    bot._find_and_select_activity = AsyncMock(
        side_effect=[RegistrationStatus.NOT_YET_OPEN, RegistrationStatus.SUCCESS]
    )

    with patch("longueuil_aweille.registration.countdown_sleep", new=AsyncMock()) as sleep_mock:
        result = await bot._wait_and_select_activity(page)

    assert result == RegistrationStatus.SUCCESS
    sleep_mock.assert_awaited_once()
    slept = sleep_mock.await_args.args[0]
    assert 80 <= slept <= 85


async def test_run_lifecycle_enters_distant_standby_then_retries():
    bot = _make_bot()
    bot.registration_window = RegistrationWindow(
        resident_start=datetime.now() + timedelta(seconds=400),
        raw_resident_start="16 Septembre 2026, 18:30",
    )
    bot._run_single_session = AsyncMock(
        side_effect=[RegistrationStatus.NOT_YET_OPEN, RegistrationStatus.SUCCESS]
    )

    with patch("longueuil_aweille.registration.countdown_sleep", new=AsyncMock()) as sleep_mock:
        result = await bot._run_lifecycle()

    assert result == RegistrationStatus.SUCCESS
    assert bot._run_single_session.await_count == 2
    sleep_mock.assert_awaited_once()
    slept = sleep_mock.await_args.args[0]
    assert 90 <= slept <= 105


async def test_run_lifecycle_returns_not_yet_open_when_wait_disabled():
    bot = _make_bot()
    bot.settings.wait_until_open = False
    bot.registration_window = RegistrationWindow(
        resident_start=datetime.now() + timedelta(seconds=400),
        raw_resident_start="16 Septembre 2026, 18:30",
    )
    bot._run_single_session = AsyncMock(return_value=RegistrationStatus.NOT_YET_OPEN)

    with patch("longueuil_aweille.registration.countdown_sleep", new=AsyncMock()) as sleep_mock:
        result = await bot._run_lifecycle()

    assert result == RegistrationStatus.NOT_YET_OPEN
    assert bot._run_single_session.await_count == 1
    sleep_mock.assert_not_awaited()
