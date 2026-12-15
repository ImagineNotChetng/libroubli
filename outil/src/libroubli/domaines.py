"""Domaine enregistrable (Public Suffix List hors ligne) et liste blanche."""
from __future__ import annotations

from collections.abc import Iterable

import tldextract

from libroubli.registre import Courtier

# Instantané de la PSL fourni avec le paquet : aucun accès réseau, aucun cache disque.
_EXTRACTEUR = tldextract.TLDExtract(
    suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True)

LISTE_BLANCHE_DEFAUT: frozenset[str] = frozenset({
    "linkedin.com", "github.com", "githubusercontent.com", "github.io",
    "wikipedia.org", "wikidata.org", "google.com", "youtube.com",
})


def domaine_de(url_ou_email: str) -> str:
    """Domaine enregistrable en minuscules ; l'hôte tel quel sans suffixe public connu."""
    brut = url_ou_email.strip()
    if "@" in brut:
        brut = brut.rsplit("@", 1)[1]
    resultat = _EXTRACTEUR(brut)
    if resultat.suffix and resultat.domain:
        domaine = f"{resultat.domain}.{resultat.suffix}"
    else:
        domaine = resultat.domain or resultat.suffix or brut
    domaine = domaine.lower()
    return domaine.removeprefix("www.")


def _hote(domaine: str) -> str:
    h = domaine.strip().lower()
    if "@" in h:
        h = h.rsplit("@", 1)[1]
    return h.removeprefix("www.")


def _sous_ensemble(hote: str, entrees: Iterable[str]) -> bool:
    return any(hote == e or hote.endswith("." + e) for e in entrees)


def est_conserve(courtier: Courtier, conserver: Iterable[str]) -> bool:
    """Vrai si un domaine du courtier est en liste blanche ou dans `conserver`."""
    entrees = {_hote(e) for e in (*LISTE_BLANCHE_DEFAUT, *conserver)}
    for d in courtier.domaines:
        if _sous_ensemble(_hote(d), entrees) or domaine_de(d) in entrees:
            return True
    return False
