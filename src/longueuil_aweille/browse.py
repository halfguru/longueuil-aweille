import logging
from dataclasses import dataclass

from playwright.async_api import Locator, Page, async_playwright

from .dates import fetch_registration_window
from .navigation import BrowseError as BrowseError
from .navigation import DomainNotFoundError as DomainNotFoundError
from .navigation import ScrapeError, launch_browser, navigate_to_search
from .selectors import (
    DEFAULT_BROWSE_SELECTORS,
    INFO_BUTTON_SELECTOR,
    SELECT_BUTTON_SELECTOR,
    BrowseSelectors,
)
from .status import (
    ActivityStatus,
    get_status_from_image_src,
    iterate_pagination,
)

logger = logging.getLogger(__name__)


@dataclass
class RegistrationDates:
    resident_start: str = ""
    resident_end: str = ""


@dataclass
class Activity:
    name: str
    code: str
    domain: str
    age_min: int
    age_max: int
    start_date: str
    end_date: str
    promoter: str
    spots: int
    price: str
    days: str
    times: str
    location: str
    status: ActivityStatus
    page_url: str = ""
    registration_dates: RegistrationDates | None = None


class ActivityScraper:
    def __init__(
        self,
        domain: str = "",
        available_only: bool = False,
        headless: bool = True,
        timeout: int = 60,
        registration_url: str = "https://loisir.longueuil.quebec/inscription/Pages/Anonyme/Resultat/Page.fr.aspx?m=1",
        selectors: BrowseSelectors = DEFAULT_BROWSE_SELECTORS,
        keyword: str = "",
    ):
        self.domain = domain
        self.available_only = available_only
        self.headless = headless
        self.timeout = timeout
        self.registration_url = registration_url
        self.selectors = selectors
        self.keyword = keyword
        self.activities: list[Activity] = []

    async def run(self) -> list[Activity]:
        logger.info("Starting activity scraper...")
        async with async_playwright() as pw:
            browser = await launch_browser(pw, headless=self.headless)
            context = await browser.new_context()
            page = await context.new_page()

            try:
                await navigate_to_search(
                    page,
                    registration_url=self.registration_url,
                    activity_name=self.keyword,
                    domain=self.domain,
                    available_only=self.available_only,
                )
                await self._scrape_all_pages(page)
                return self.activities
            except DomainNotFoundError:
                raise
            except Exception as e:
                logger.debug(f"Scraping failed: {e}")
                raise ScrapeError(f"Scraping failed: {e}") from e
            finally:
                await browser.close()

    async def _scrape_all_pages(self, page: Page) -> None:
        async def scrape_page(p: Page) -> None:
            await self._scrape_current_page(p)
            return None

        await iterate_pagination(
            page,
            scrape_page,
            pagination_selector=self.selectors.pagination_links,
        )

    async def _scrape_current_page(self, page: Page) -> None:
        rows = await page.locator("table tr").all()
        count = len(rows)
        logger.info(f"Found {count} rows on current page")

        for row in rows:
            activity = await self._parse_row(row, page)
            if activity and activity.name:
                self.activities.append(activity)

    async def _parse_row(self, row: Locator, page: Page) -> Activity | None:
        try:
            cells = row.locator("td")
            cell_count = await cells.count()

            if cell_count < 14:
                return None

            status = ActivityStatus.AVAILABLE
            row_text_upper = (await row.inner_text()).upper()

            # Live rows put the status icons and info button in the second cell,
            # while older fixtures used the first cell.
            status_img = row.locator("img[id*='Grille'], img[src*='Inscr']").first
            if await status_img.count() > 0:
                src = await status_img.get_attribute("src") or ""
                alt = await status_img.get_attribute("alt") or ""
                status = get_status_from_image_src(src, alt)

            select_btn = row.locator(SELECT_BUTTON_SELECTOR)
            if await select_btn.count() > 0:
                src = await select_btn.first.get_attribute("src") or ""
                alt = await select_btn.first.get_attribute("alt") or ""
                btn_status = get_status_from_image_src(src, alt)
                if btn_status != ActivityStatus.AVAILABLE:
                    status = btn_status
            elif (
                await row.locator(INFO_BUTTON_SELECTOR).count() > 0
                or "INSCRIPTION NON DISPONIBLE" in row_text_upper
            ):
                status = ActivityStatus.NOT_YET

            if "COMPLET" in row_text_upper:
                status = ActivityStatus.FULL
            if "ANNULÉE" in row_text_upper:
                status = ActivityStatus.CANCELLED

            name_cell = await cells.nth(2).inner_text()
            name_lines = name_cell.strip().split("\n")
            name = name_lines[0].strip() if name_lines else ""
            code = name_lines[1].strip() if len(name_lines) > 1 else ""

            if not name or len(name) < 3:
                return None

            domain = (await cells.nth(3).inner_text()).strip()

            age_min_str = (await cells.nth(4).inner_text()).strip()
            age_max_str = (await cells.nth(5).inner_text()).strip()

            try:
                age_min = int(age_min_str) if age_min_str else 0
            except ValueError:
                age_min = 0
            try:
                age_max = int(age_max_str) if age_max_str else 150
            except ValueError:
                age_max = 150

            start_date = (await cells.nth(6).inner_text()).strip()
            end_date = (await cells.nth(7).inner_text()).strip()
            promoter = (await cells.nth(8).inner_text()).strip()

            spots_str = (await cells.nth(9).inner_text()).strip()
            try:
                spots = int(spots_str) if spots_str else 0
            except ValueError:
                spots = 0

            price = (await cells.nth(10).inner_text()).strip()
            days = (await cells.nth(11).inner_text()).strip()
            times = (await cells.nth(12).inner_text()).strip()
            location = (await cells.nth(13).inner_text()).strip()

            registration_dates = await self._get_registration_dates(cells.nth(1), page)

            return Activity(
                name=name,
                code=code,
                domain=domain,
                age_min=age_min,
                age_max=age_max,
                start_date=start_date,
                end_date=end_date,
                promoter=promoter,
                spots=spots,
                price=price,
                days=days,
                times=times,
                location=location,
                status=status,
                page_url=page.url,
                registration_dates=registration_dates,
            )

        except Exception as e:
            logger.debug(f"Error parsing row: {e}")
            return None

    async def _get_registration_dates(
        self, info_cell: Locator, page: Page
    ) -> RegistrationDates | None:
        window = await fetch_registration_window(info_cell, page)
        if window and window.raw_resident_start:
            return RegistrationDates(
                resident_start=window.raw_resident_start,
                resident_end=window.raw_resident_end,
            )
        return None

    def filter_activities(
        self,
        name_contains: str = "",
        location_contains: str = "",
        day: str = "",
        age: int = 0,
    ) -> list[Activity]:
        filtered = self.activities

        if name_contains:
            filtered = [a for a in filtered if name_contains.lower() in a.name.lower()]

        if location_contains:
            filtered = [a for a in filtered if location_contains.lower() in a.location.lower()]

        if day:
            day_map = {
                "mon": ["lun", "monday", "lundi"],
                "tue": ["mar", "tuesday", "mardi"],
                "wed": ["mer", "wednesday", "mercredi"],
                "thu": ["jeu", "thursday", "jeudi"],
                "fri": ["ven", "friday", "vendredi"],
                "sat": ["sam", "saturday", "samedi"],
                "sun": ["dim", "sunday", "dimanche"],
            }
            day_lower = day.lower()[:3]
            day_variants = day_map.get(day_lower, [day_lower])

            def matches_day(activity: Activity) -> bool:
                days_lower = activity.days.lower()
                return any(v in days_lower for v in day_variants)

            filtered = [a for a in filtered if matches_day(a)]

        if age > 0:
            filtered = [a for a in filtered if a.age_min <= age <= a.age_max]

        return filtered
