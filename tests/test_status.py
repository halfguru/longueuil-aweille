from longueuil_aweille.status import (
    ActivityStatus,
    RegistrationStatus,
    classify_submit_result,
    get_status_from_image_src,
)


def test_available_default():
    assert get_status_from_image_src("some-random-image.png") == ActivityStatus.AVAILABLE


def test_available_empty_strings():
    assert get_status_from_image_src("") == ActivityStatus.AVAILABLE


def test_not_yet():
    assert get_status_from_image_src("NotNow.png") == ActivityStatus.NOT_YET


def test_not_yet_case_insensitive():
    assert get_status_from_image_src("notnow_something.gif") == ActivityStatus.NOT_YET


def test_never_available_src():
    assert get_status_from_image_src("JamaisDispo.png") == ActivityStatus.NEVER_AVAILABLE


def test_never_available_alt():
    assert (
        get_status_from_image_src("img.png", "jamais disponible") == ActivityStatus.NEVER_AVAILABLE
    )


def test_never_available_alt_case_insensitive():
    assert get_status_from_image_src("x.png", "Jamais Disponible") == ActivityStatus.NEVER_AVAILABLE


def test_full():
    assert get_status_from_image_src("Complet.png") == ActivityStatus.FULL


def test_full_case_insensitive():
    assert get_status_from_image_src("complet_icon.png") == ActivityStatus.FULL


def test_cancelled():
    assert get_status_from_image_src("Annule.png") == ActivityStatus.CANCELLED


def test_cancelled_case_insensitive():
    assert get_status_from_image_src("annule_badge.png") == ActivityStatus.CANCELLED


def test_alt_text_unused_for_non_never():
    assert get_status_from_image_src("NotNow.png", "complet") == ActivityStatus.NOT_YET


def test_priority_notnow_over_complet_in_alt():
    result = get_status_from_image_src("notnow.png", "complet")
    assert result == ActivityStatus.NOT_YET


def test_classify_success_place_reservee():
    assert classify_submit_result("Place réservée") == RegistrationStatus.SUCCESS


def test_classify_success_waitlist():
    assert classify_submit_result("Inscrit sur la liste d'attente") == RegistrationStatus.SUCCESS


def test_classify_error_beats_confirmation_wording():
    text = "Erreur lors de la confirmation de votre inscription"
    assert classify_submit_result(text) == RegistrationStatus.FAILED


def test_classify_already_enrolled():
    assert classify_submit_result("Vous êtes déjà inscrit") == RegistrationStatus.ALREADY_ENROLLED


def test_classify_invalid_credentials():
    assert classify_submit_result("Aucun dossier n'a été retrouvé") == (
        RegistrationStatus.INVALID_CREDENTIALS
    )


def test_classify_age_criteria():
    assert classify_submit_result("Ne répond pas au critère d'âge") == (
        RegistrationStatus.AGE_CRITERIA_NOT_MET
    )


def test_classify_unknown_is_failed():
    assert classify_submit_result("Page sans indication connue") == RegistrationStatus.FAILED


def test_classify_bare_attente_is_not_success():
    assert classify_submit_result("Vous êtes en attente de traitement") == RegistrationStatus.FAILED
