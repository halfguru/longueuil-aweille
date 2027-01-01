from unittest.mock import AsyncMock, MagicMock

from longueuil_aweille.navigation import CHROME_LAUNCH_ARGS, launch_browser


async def test_launch_browser_passes_cloudflare_compatible_args():
    playwright = MagicMock()
    browser = MagicMock()
    playwright.chromium.launch = AsyncMock(return_value=browser)

    result = await launch_browser(playwright, headless=False)

    assert result is browser
    playwright.chromium.launch.assert_awaited_once_with(
        headless=False,
        args=CHROME_LAUNCH_ARGS,
    )
    assert "--disable-blink-features=AutomationControlled" in CHROME_LAUNCH_ARGS
