"""Moteur de juridiction : quelle loi, langue, délai et autorité pour un couple
(utilisateur, courtier). Les valeurs viennent des fiches `Loi` du registre."""
from __future__ import annotations

from dataclasses import dataclass

from libroubli.profil import PAYS_UE, Profil
from libroubli.registre import Courtier, Registre

PAYS_RGPD = PAYS_UE | {"IS", "LI", "NO"}
_PAYS_FRANCOPHONES = frozenset({"FR", "BE", "CH", "LU"})


@dataclass(frozen=True)
class Choix:
    loi_id: str
    langue: str
    delai_jours: int
    autorite_id: str | None
    retrait_volontaire: bool


def _regle(profil: Profil, pays_courtier: str) -> tuple[str, bool]:
    """Renvoie (loi_id, retrait_volontaire)."""
    residence = profil.pays_residence
    if residence in PAYS_RGPD:
        return "rgpd", pays_courtier not in PAYS_RGPD
    if residence in ("GB", "CH"):
        return "volontaire", True
    if residence == "US":
        if profil.etat_residence == "CA" and pays_courtier == "US":
            return "ccpa", False
        return "volontaire", True
    raise ValueError(
        f"aucune règle de juridiction pour résidence {residence} / courtier {pays_courtier}")


def choisir(profil: Profil, courtier: Courtier, registre: Registre) -> Choix:
    pays_courtier = courtier.pays.split("-")[0]  # US-XX (État) vaut US
    loi_id, volontaire = _regle(profil, pays_courtier)
    loi = registre.lois[loi_id]
    langue = "fr" if pays_courtier in _PAYS_FRANCOPHONES and "fr" in loi.langues else "en"
    autorite = loi.autorite_par_defaut
    if loi_id == "rgpd" and profil.pays_residence != "FR":
        autorite = None  # v0.1 : seule la CNIL est nommée ; les autres résidents, formule générique
    return Choix(loi_id, langue, loi.delai_jours, autorite, volontaire)
