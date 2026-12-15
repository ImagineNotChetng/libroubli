"""Reprise des fichiers du prototype (identite.json, sites.json, suivi.json)."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from libroubli.domaines import domaine_de
from libroubli.juridiction import choisir
from libroubli.profil import Profil, ProfilInvalide, sauver_profil
from libroubli.registre import Courtier, Registre
from libroubli.stockage import Stockage

_STATUTS = {"envoyé": "envoyee", "relancé": "relancee",
            "effacé": "confirmee", "effacé (vérifié)": "confirmee"}


def _lire(chemin: Path):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise ProfilInvalide(f"{Path(chemin).name} : JSON illisible") from None


def _liste(valeur) -> list[str]:
    return [valeur] if isinstance(valeur, str) and valeur.strip() else []


def _profil(identite: dict, pays: str) -> Profil:
    return Profil(
        prenom=identite.get("prenom", ""), nom=identite.get("nom", ""),
        emails=_liste(identite.get("email")), pays_residence=pays,
        alias=list(identite.get("autres_noms") or []),
        telephones=_liste(identite.get("telephone")),
        adresses=_liste(identite.get("adresse")),
        ville=identite.get("ville") or None,
        conserver_domaines=list(identite.get("conserver_domaines") or []))


def _hote(valeur: str) -> str:
    brut = valeur.strip().lower()
    if "@" in brut:
        brut = brut.rsplit("@", 1)[1]
    brut = urlsplit(brut if "//" in brut else "//" + brut).hostname or brut
    return brut.removeprefix("www.")


def _courtier_du_site(site: dict, courtiers) -> Courtier | None:
    """Courtier dont un domaine égale l'hôte du site, sinon son domaine enregistrable
    (accepté s'il désigne un seul courtier)."""
    brut = next((site[c] for c in ("email", "formulaire", "domaine") if site.get(c)), None)
    if brut is None:
        return None
    hote = _hote(brut)
    exacts = [c for c in courtiers if any(_hote(d) == hote for d in c.domaines)]
    if exacts:
        return exacts[0]
    base = domaine_de(brut)
    proches = [c for c in courtiers if any(domaine_de(d) == base for d in c.domaines)]
    return proches[0] if len(proches) == 1 else None


def migrer(identite: Path, suivi: Path, sites: Path, registre: Registre,
           donnees: Path, pays: str) -> list[str]:
    """Écrit profil.json et l'historique dans `donnees`.
    Renvoie les noms des sites suivis absents du registre."""
    profil = _profil(_lire(identite), pays)
    courtiers = list(registre.courtiers.values())
    sites_par_nom = {s["nom"]: s for s in _lire(sites)}
    inconnus = []
    historique = []
    for nom, entree in _lire(suivi).items():
        statut = _STATUTS.get(entree.get("statut"))
        if statut is None or not entree.get("envoi"):
            continue
        courtier = _courtier_du_site(sites_par_nom.get(nom, {}), courtiers)
        if courtier is None:
            inconnus.append(nom)
            continue
        envoi = date.fromisoformat(entree["envoi"])
        relance = date.fromisoformat(entree["relance"]) if entree.get("relance") else None
        choix = choisir(profil, courtier, registre)
        historique.append((courtier.id, choix.loi_id, statut, envoi,
                           envoi + timedelta(days=choix.delai_jours), relance))
    donnees.mkdir(parents=True, exist_ok=True)
    sauver_profil(profil, donnees / "profil.json")
    with Stockage(donnees / "libroubli.sqlite") as st:
        for h in historique:
            st.importer_demande(*h)
    return inconnus
