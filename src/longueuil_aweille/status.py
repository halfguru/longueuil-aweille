import logging
from collections.abc import Awaitable, Callable
from enum import Enum
from typing import TYPE_CHECKING

from .selectors import RESULTS_TABLE_SELECTOR

if TYPE_CHECKING:
    from playwright.async_api import Page

logger = logging.getLogger(__name__)

DEFAULT_REGISTRATION_URL = (
    "https://loisir.longueuil.quebec/inscription/Pages/Anonyme/Resultat/Page.fr.aspx?m=1"
)


class ActivityStatus(Enum):
    AVAILABLE = "available"
    FULL = "full"
    CANCELLED = "cancelled"
    NEVER_AVAILABLE = "never_available"
    NOT_YET = "not_yet"


class RegistrationStatus(Enum):
    SUCCESS = "success"
    UNREGISTERED = "unregistered"
    ALREADY_ENROLLED = "already_enrolled"
    INVALID_CREDENTIALS = "invalid_credentials"
    AGE_CRITERIA_NOT_MET = "age_criteria_not_met"
    ACTIVITY_FULL = "activity_full"
    ACTIVITY_CANCELLED = "activity_cancelled"
    REGISTRATION_NEVER_AVAILABLE = "registration_never_available"
    NOT_YET_OPEN = "not_yet_open"
    DRY_RUN = "dry_run"
    FAILED = "failed"
    TIMEOUT = "timeout"


def classify_submit_result(page_content: str) -> RegistrationStatus:
    """Classify the page text shown after submitting the registration form.

    Failure states are checked before success so an error page mentioning
    "confirmation" or similar wording is not misclassified as SUCCESS.
    """
    page_lower = page_content.lower()

    if "aucun dossier" in page_lower or "n'a été retrouvé" in page_lower:
        return RegistrationStatus.INVALID_CREDENTIALS

    if "critère d'âge" in page_lower or "ne répond pas au critère" in page_lower:
        return RegistrationStatus.AGE_CRITERIA_NOT_MET

    if "déjà inscrit" in page_lower:
        return RegistrationStatus.ALREADY_ENROLLED

    if "erreur" in page_lower or "error" in page_lower:
        return RegistrationStatus.FAILED

    if any(
        phrase in page_lower
        for phrase in ("place réservée", "liste d'attente", "confirmée", "confirmation")
    ):
        return RegistrationStatus.SUCCESS

    return RegistrationStatus.FAILED


def get_status_from_image_src(src: str, alt: str = "") -> ActivityStatus:
    src_lower = src.lower()
    alt_lower = alt.lower()

    if "notnow" in src_lower:
        return ActivityStatus.NOT_YET
    if "jamaisdispo" in src_lower or "jamais disponible" in alt_lower:
        return ActivityStatus.NEVER_AVAILABLE
    if "complet" in src_lower:
        return ActivityStatus.FULL
    if "annule" in src_lower:
        return ActivityStatus.CANCELLED
    return ActivityStatus.AVAILABLE


type PageCallback[T] = Callable[[Page], Awaitable[T | None]]


async def iterate_pagination[T](
    page: Page,
    callback: PageCallback[T],
    pagination_selector: str = "a[id*='ctlLienPage']",
) -> T | None:
    result = await callback(page)
    if result is not None:
        return result

    page_links = page.locator(pagination_selector)
    num_pages = await page_links.count()

    for i in range(num_pages):
        page_links = page.locator(pagination_selector)
        if i >= await page_links.count():
            break

        await page_links.nth(i).click()
        await page.wait_for_load_state("networkidle")
        await page.wait_for_selector(RESULTS_TABLE_SELECTOR, state="visible")

        result = await callback(page)
        if result is not None:
            return result

    return None
