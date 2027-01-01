import asyncio
import logging
from contextlib import suppress
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from playwright.async_api import Browser, Page, Playwright

    from .selectors import SearchSelectors

logger = logging.getLogger(__name__)

# Disables the CDP automation flag that sets navigator.webdriver = true.
# Without this, Cloudflare's managed challenge blocks form submissions.
CHROME_LAUNCH_ARGS = ["--disable-blink-features=AutomationControlled"]


class BrowseError(Exception):
    pass


class ScrapeError(BrowseError):
    """Raised when browsing/scraping the portal fails unexpectedly."""


class CloudflareChallengeError(BrowseError):
    """Raised when Cloudflare bot verification blocks the browser."""


async def launch_browser(playwright: Playwright, *, headless: bool) -> Browser:
    """Launch Chromium configured to pass Cloudflare's browser verification."""
    return await playwright.chromium.launch(headless=headless, args=CHROME_LAUNCH_ARGS)


async def raise_if_challenged(page: Page) -> None:
    """Raise a helpful error if Cloudflare is showing its bot-verification page."""
    try:
        title = await page.title()
    except Exception:
        return
    if "just a moment" in title.lower():
        raise CloudflareChallengeError(
            "Cloudflare bot verification blocked the browser. "
            "Run in headed mode (omit --headless) to pass verification."
        )


class DomainNotFoundError(BrowseError):
    def __init__(self, domain: str, available_domains: list[str]) -> None:
        self.domain = domain
        self.available_domains = available_domains
        super().__init__(f"Domain '{domain}' not found. Available: {', '.join(available_domains)}")


async def retry_goto(
    page: Page,
    url: str,
    *,
    max_retries: int = 3,
    wait_until: Literal["commit", "domcontentloaded", "load", "networkidle"] = "networkidle",
) -> None:
    for attempt in range(max_retries):
        try:
            await page.goto(url, wait_until=wait_until)
            await raise_if_challenged(page)
            return
        except CloudflareChallengeError:
            raise
        except Exception as e:
            await raise_if_challenged(page)
            if attempt == max_retries - 1:
                raise
            backoff = 2**attempt
            logger.warning(
                f"page.goto() failed (attempt {attempt + 1}/{max_retries}): {e}. "
                f"Retrying in {backoff}s..."
            )
            await asyncio.sleep(backoff)


async def navigate_to_search(
    page: Page,
    registration_url: str,
    activity_name: str = "",
    domain: str = "",
    available_only: bool = True,
    selectors: SearchSelectors | None = None,
) -> None:
    if selectors is None:
        from .selectors import DEFAULT_SEARCH_SELECTORS

        selectors = DEFAULT_SEARCH_SELECTORS

    logger.info("Opening registration website...")
    await retry_goto(page, registration_url, wait_until="networkidle")

    cookie_btn = page.locator(selectors.cookie_button)
    try:
        await cookie_btn.wait_for(state="visible", timeout=2000)
        await cookie_btn.click()
        logger.info("Dismissed cookie consent dialog")
        await page.wait_for_load_state("networkidle")
    except Exception:
        logger.debug("No cookie dialog found, continuing...")

    # Domaines tab is the default active tab on initial page load.
    if domain:
        logger.info(f"Selecting domain: {domain}")
        domain_options = page.locator(selectors.domain_option)
        cb = domain_options.filter(has_text=domain).locator(selectors.domain_checkbox).first
        if await cb.count() == 0:
            logger.info("Opening Domaines tab...")
            domaines_tab = page.get_by_role("link", name="Domaines")
            if await domaines_tab.count() > 0:
                await domaines_tab.first.click()
                await page.wait_for_load_state("networkidle")
            cb = domain_options.filter(has_text=domain).locator(selectors.domain_checkbox).first
        if await cb.count() == 0:
            available_domains = [
                text.strip() for text in await domain_options.all_inner_texts() if text.strip()
            ]
            raise DomainNotFoundError(domain, available_domains)
        await cb.click()
        await asyncio.sleep(0.3)

    if available_only:
        logger.info("Selecting 'available only' filter...")
        await page.get_by_role("link", name="Disponibilités").click()
        await page.wait_for_load_state("networkidle")
        await page.wait_for_selector(selectors.available_only_radio, state="visible")
        await page.locator(selectors.available_only_radio).click()

    if activity_name:
        logger.info(f"Filling search keyword: {activity_name}")
        await page.locator(selectors.keyword_search).fill(activity_name)

    logger.info("Clicking search button...")
    await page.locator(selectors.search_button).click()
    await page.wait_for_load_state("networkidle")
    try:
        await page.wait_for_selector(selectors.results_table, state="visible", timeout=15000)
    except Exception:
        await raise_if_challenged(page)
        with suppress(Exception):
            title = await page.title()
            logger.debug(f"Search results missing: title={title!r} url={page.url}")
        raise
