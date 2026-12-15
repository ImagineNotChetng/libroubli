"""Profil utilisateur : identité et préférences, stocké en JSON (mode 0600)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

PAYS_UE = frozenset({
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU",
    "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE"})
PAYS_PRIS_EN_CHARGE = PAYS_UE | {"IS", "LI", "NO", "GB", "US", "CH"}


class ProfilInvalide(ValueError):
    """Profil incorrect. Le message nomme le champ, jamais sa valeur."""


@dataclass
class Profil:
    prenom: str
    nom: str
    emails: list[str]
    pays_residence: str
    etat_residence: str | None = None
    alias: list[str] = field(default_factory=list)
    telephones: list[str] = field(default_factory=list)
    adresses: list[str] = field(default_factory=list)
    ville: str | None = None
    conserver_domaines: list[str] = field(default_factory=list)
    consentement_categories: list[str] = field(default_factory=list)
    email_contact: str = ""

    def __post_init__(self) -> None:
        if not self.emails:
            raise ProfilInvalide("champ emails : au moins une adresse requise")
        if self.pays_residence not in PAYS_PRIS_EN_CHARGE:
            raise ProfilInvalide("champ pays_residence : pays non pris en charge en v0.1")
        if self.pays_residence == "US" and not (
                isinstance(self.etat_residence, str) and len(self.etat_residence) == 2
                and self.etat_residence.isalpha()):
            raise ProfilInvalide(
                "champ etat_residence : code d'État à 2 lettres requis pour US")
        if not self.email_contact:
            self.email_contact = self.emails[0]
        elif self.email_contact not in self.emails:
            raise ProfilInvalide("champ email_contact : doit figurer dans emails")


def charger_profil(chemin: Path) -> Profil:
    try:
        donnees = json.loads(Path(chemin).read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise ProfilInvalide("profil : JSON illisible") from None
    if not isinstance(donnees, dict):
        raise ProfilInvalide("profil : objet JSON attendu")
    connus = {f.name for f in fields(Profil)}
    inconnus = sorted(set(donnees) - connus)
    if inconnus:
        raise ProfilInvalide(f"champ inconnu : {', '.join(inconnus)}")
    for obligatoire in ("prenom", "nom", "emails", "pays_residence"):
        if obligatoire not in donnees:
            raise ProfilInvalide(f"champ {obligatoire} : manquant")
    return Profil(**donnees)


def sauver_profil(profil: Profil, chemin: Path) -> None:
    """Écrit le JSON ; le fichier naît en 0600 (pas de chmod après coup)."""
    contenu = json.dumps(asdict(profil), ensure_ascii=False, indent=2) + "\n"
    fd = os.open(chemin, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(contenu)
