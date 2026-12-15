"""Text of every email the platform sends, in English and French. Each function returns (subject, body).

Only fields meant for the recipient go in. In particular a data request's internal `admin_note` never appears in
anything sent to a requester; only `message_to_requester` does.
"""
from app.services.weblinks import web_base

HUB = {"en": "ECA Food Security Hub", "fr": "Plateforme de sécurité alimentaire de la CEA"}
SIGN = {"en": "ECA Food Security Hub\nUnited Nations Economic Commission for Africa",
        "fr": "Plateforme de sécurité alimentaire de la CEA\nCommission économique des Nations Unies pour l'Afrique"}

RESOLUTION_TEXT = {
    "en": {"fulfilled": "We have provided the data you asked for.",
           "already_available": "The data you asked for is already available on the platform.",
           "unavailable": "Unfortunately the data you asked for is not available to us.",
           "out_of_scope": "Your request falls outside what the platform covers.",
           "withdrawn": "The request has been withdrawn.",
           "duplicate": "This request duplicates another request, which we are handling instead.",
           "spam": ""},
    "fr": {"fulfilled": "Nous vous avons transmis les données demandées.",
           "already_available": "Les données demandées sont déjà disponibles sur la plateforme.",
           "unavailable": "Malheureusement, les données demandées ne sont pas disponibles.",
           "out_of_scope": "Votre demande ne relève pas du champ couvert par la plateforme.",
           "withdrawn": "La demande a été retirée.",
           "duplicate": "Cette demande en double une autre, que nous traitons à sa place.",
           "spam": ""},
}


def _l(lang: str | None) -> str:
    return "fr" if lang == "fr" else "en"


def link(path: str) -> str:
    return f"{web_base()}{path}"


def verify_email(lang, name: str, url: str, hours: int) -> tuple[str, str]:
    if _l(lang) == "fr":
        return (f"Confirmez votre adresse – {HUB['fr']}",
                f"Bonjour {name},\n\nMerci de votre demande d'accès. Confirmez votre adresse électronique en ouvrant ce "
                f"lien (valable {hours} heures) :\n\n{url}\n\nUn administrateur examinera ensuite votre demande ; vous "
                f"recevrez un message quand votre compte sera activé.\n\nSi vous n'avez rien demandé, ignorez ce "
                f"message.\n\n{SIGN['fr']}")
    return (f"Confirm your email address – {HUB['en']}",
            f"Hello {name},\n\nThank you for requesting access. Confirm your email address by opening this link "
            f"(valid for {hours} hours):\n\n{url}\n\nAn administrator will then review your request; you will get "
            f"an email when your account is active.\n\nIf you did not ask for an account, ignore this message.\n\n"
            f"{SIGN['en']}")


def already_registered(lang, name: str, confirm_url: str | None) -> tuple[str, str]:
    signin, reset = link("/signin"), link("/reset-password")
    if _l(lang) == "fr":
        extra = (f"Votre adresse n'est pas encore confirmée ; voici un nouveau lien :\n\n{confirm_url}\n\n"
                 if confirm_url else "")
        return (f"Vous avez déjà un compte – {HUB['fr']}",
                f"Bonjour {name},\n\nQuelqu'un (sans doute vous) a demandé un compte avec cette adresse, qui en a "
                f"déjà un.\n\n{extra}Se connecter : {signin}\nMot de passe oublié : {reset}\n\nSi ce n'était pas "
                f"vous, ignorez ce message ; rien n'a été modifié.\n\n{SIGN['fr']}")
    extra = f"Your address is not confirmed yet; here is a new link:\n\n{confirm_url}\n\n" if confirm_url else ""
    return (f"You already have an account – {HUB['en']}",
            f"Hello {name},\n\nSomeone (probably you) asked for an account with this address, which already has "
            f"one.\n\n{extra}Sign in: {signin}\nForgotten password: {reset}\n\nIf this was not you, ignore this "
            f"message; nothing was changed.\n\n{SIGN['en']}")


def admin_new_account(name: str, email: str, organization: str | None) -> tuple[str, str]:
    return (f"Account awaiting approval: {name}",
            f"{name} <{email}>{f' ({organization})' if organization else ''} confirmed their email address and is "
            f"waiting for approval.\n\nReview it in the administration console: {link('/admin?tab=users')}\n")


def account_approved(lang, name: str) -> tuple[str, str]:
    if _l(lang) == "fr":
        return (f"Votre compte est activé – {HUB['fr']}",
                f"Bonjour {name},\n\nVotre compte a été approuvé. Connectez-vous : {link('/signin')}\n\n{SIGN['fr']}")
    return (f"Your account is active – {HUB['en']}",
            f"Hello {name},\n\nYour account has been approved. Sign in: {link('/signin')}\n\n{SIGN['en']}")


def invitation(subject: str | None, message: str | None, url: str, inviter: str, days: int) -> tuple[str, str]:
    body = (f"{message.strip()}\n\n" if message and message.strip() else
            f"{inviter} has invited you to the {HUB['en']}.\n\n")
    return (subject or f"Invitation to the {HUB['en']}",
            f"{body}Create your account with this link (valid for {days} days, for this email address only):\n\n"
            f"{url}\n\n-----\n{inviter} vous invite sur la {HUB['fr']}. Créez votre compte avec le lien ci-dessus "
            f"(valable {days} jours, pour cette adresse uniquement).\n\n{SIGN['en']}")


def password_reset(lang, name: str, url: str, minutes: int) -> tuple[str, str]:
    if _l(lang) == "fr":
        return (f"Réinitialisation du mot de passe – {HUB['fr']}",
                f"Bonjour {name},\n\nPour choisir un nouveau mot de passe, ouvrez ce lien (valable {minutes} minutes, "
                f"une seule fois) :\n\n{url}\n\nToutes vos sessions ouvertes seront fermées. Si vous n'avez rien "
                f"demandé, ignorez ce message ; votre mot de passe reste inchangé.\n\n{SIGN['fr']}")
    return (f"Reset your password – {HUB['en']}",
            f"Hello {name},\n\nTo choose a new password, open this link (valid for {minutes} minutes, once):\n\n{url}"
            f"\n\nEvery open session will be signed out. If you did not ask for this, ignore this message; your "
            f"password is unchanged.\n\n{SIGN['en']}")


def _request_summary(r: dict, lang: str) -> str:
    fr = lang == "fr"
    rows = [("Indicateurs" if fr else "Indicators", ", ".join(r.get("indicator_names") or r.get("indicator_ids") or [])),
            ("Pays" if fr else "Countries", ", ".join(r.get("country_codes") or [])),
            ("Période" if fr else "Period", r.get("time_period") or ""),
            ("Échéance" if fr else "Needed by", r.get("needed_by") or ""),
            ("Description" if fr else "Description", r.get("description") or "")]
    return "\n".join(f"{k}: {v}" for k, v in rows if v)


def data_request_receipt(r: dict) -> tuple[str, str]:
    lang = _l(r.get("language"))
    if lang == "fr":
        return (f"Demande reçue {r['reference']} – {HUB['fr']}",
                f"Bonjour {r['name']},\n\nNous avons bien reçu votre demande de données. Sa référence est "
                f"{r['reference']} ; indiquez-la si vous nous écrivez.\n\n{_request_summary(r, 'fr')}\n\nNous vous "
                f"répondrons dès que possible.\n\n{SIGN['fr']}")
    return (f"Request received {r['reference']} – {HUB['en']}",
            f"Hello {r['name']},\n\nWe have received your data request. Its reference is {r['reference']}; please "
            f"quote it if you write to us.\n\n{_request_summary(r, 'en')}\n\nWe will reply as soon as we can.\n\n"
            f"{SIGN['en']}")


def data_request_admin(r: dict) -> tuple[str, str]:
    fields = "\n".join(f"{k}: {r.get(k) or '-'}" for k in (
        "name", "email", "organization", "role_title", "country", "contact_ok", "language", "topic", "spatial_scope",
        "time_period", "format_preferred", "seen_on_platform", "seen_link", "reason", "needed_by"))
    return (f"New data request {r['reference']}: {r['name']}",
            f"{fields}\nindicators: {', '.join(r.get('indicator_ids') or []) or '-'}\n"
            f"countries: {', '.join(r.get('country_codes') or []) or '- (not stated)'}\n\n{r.get('description')}\n\n"
            f"Triage it in the administration console: {link('/admin?tab=requests')}\n")


def data_request_closed(r: dict, resolution: str, message_to_requester: str | None) -> tuple[str, str]:
    lang = _l(r.get("language"))
    text = RESOLUTION_TEXT[lang].get(resolution, "")
    msg = f"\n\n{message_to_requester.strip()}" if message_to_requester and message_to_requester.strip() else ""
    if lang == "fr":
        return (f"Demande {r['reference']} clôturée – {HUB['fr']}",
                f"Bonjour {r['name']},\n\nNous avons clôturé votre demande {r['reference']}. {text}{msg}\n\n{SIGN['fr']}")
    return (f"Request {r['reference']} closed – {HUB['en']}",
            f"Hello {r['name']},\n\nWe have closed your request {r['reference']}. {text}{msg}\n\n{SIGN['en']}")


def fulfilment(r: dict, files: list[dict], withheld: list[dict], message: str | None,
               test_for: str | None = None) -> tuple[str, str]:
    """Covering message for the files, described as they are on disk."""
    lang = _l(r.get("language"))
    fr = lang == "fr"
    lines = [f"- {f['name']}: {f['rows']} {'lignes' if fr else 'rows'}"
             f"{(' · ' + f['indicator_name']) if f.get('indicator_name') else ''}"
             f"{(' · ' + ', '.join(f['countries'])) if f.get('countries') else ''}"
             f"{(' · ' + f['period']) if f.get('period') else ''}" for f in files]
    held = ""
    if withheld:
        held = ("\n\nNon inclus (conditions de réutilisation de la source) :\n" if fr else
                "\n\nNot included (the source's reuse terms do not allow redistribution):\n") + \
            "\n".join(f"- {w['indicator_id']} ({w['dataset_id']}): {w['rows']}" for w in withheld)
    msg = f"{message.strip()}\n\n" if message and message.strip() else ""
    banner = (f"[TEST – sent to {test_for} for checking. The real recipient would be {r['email']}.]\n\n"
              if test_for else "")
    if fr:
        subject = f"Données pour votre demande {r['reference']} – {HUB['fr']}"
        body = (f"{banner}Bonjour {r['name']},\n\n{msg}Vous trouverez ci-joint les données de votre demande "
                f"{r['reference']} :\n\n" + "\n".join(lines) + held +
                "\n\nUne cellule vide signifie une valeur manquante, jamais zéro. Chaque fichier indique la source, "
                f"le jeu de données et la version de chaque valeur ; citez la source d'origine.\n\n{SIGN['fr']}")
    else:
        subject = f"Data for your request {r['reference']} – {HUB['en']}"
        body = (f"{banner}Hello {r['name']},\n\n{msg}Attached is the data for your request {r['reference']}:\n\n"
                + "\n".join(lines) + held +
                "\n\nAn empty cell is a missing value, never zero. Every file names the source, dataset and release "
                f"of each value; please cite the original source.\n\n{SIGN['en']}")
    return (f"[TEST] {subject}" if test_for else subject, body)
