"""Chargement du registre ouvert (courtiers, lois, autorités, modèles)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Courtier:
    id: str
    nom: str
    domaines: tuple[str, ...]
    pays: str
    categorie: str
    methode: str
    email: str | None
    formulaire_url: str | None
    groupe: str | None
    notes: str | None
    vise_ue: str = "inconnu"
    identifiants_requis: tuple[str, ...] = ()


@dataclass(frozen=True)
class Loi:
    id: str
    nom: str
    articles: tuple[str, ...]
    delai_jours: int
    prolongation_jours: int
    autorite_par_defaut: str | None
    langues: tuple[str, ...]


@dataclass(frozen=True)
class Autorite:
    id: str
    nom: str
    pays: str
    plainte_url: str


class Registre:
    def __init__(self, racine: Path, courtiers: dict[str, Courtier],
                 lois: dict[str, Loi], autorites: dict[str, Autorite]):
        self.racine = racine
        self.courtiers = courtiers
        self.lois = lois
        self.autorites = autorites

    def chemin_modele(self, loi_id: str, langue: str, type_: str) -> Path:
        return self.racine / "modeles" / loi_id / langue / f"{type_}.txt.j2"


def _fiches(dossier: Path):
    for chemin in sorted(dossier.glob("*.yaml")):
        yield yaml.safe_load(chemin.read_text(encoding="utf-8"))


def _vise_ue(valeur) -> str:
    if valeur is None:
        return "inconnu"
    return str(valeur).lower()


def _courtier(d: dict) -> Courtier:
    return Courtier(
        id=d["id"], nom=d["nom"], domaines=tuple(d["domaines"]), pays=d["pays"],
        categorie=d["categorie"], methode=d["methode"], email=d.get("email"),
        formulaire_url=d.get("formulaire_url"), groupe=d.get("groupe"),
        notes=d.get("notes"), vise_ue=_vise_ue(d.get("vise_ue")),
        identifiants_requis=tuple(d.get("identifiants_requis") or ()),
    )


def _loi(d: dict) -> Loi:
    return Loi(
        id=d["id"], nom=d["nom"], articles=tuple(d["articles"]),
        delai_jours=d["delai_jours"], prolongation_jours=d["prolongation_jours"],
        autorite_par_defaut=d["autorite_par_defaut"], langues=tuple(d["langues"]),
    )


def _autorite(d: dict) -> Autorite:
    return Autorite(id=d["id"], nom=d["nom"], pays=d["pays"], plainte_url=d["plainte_url"])


def charger_registre(racine: Path) -> Registre:
    racine = Path(racine)
    if not racine.is_dir():
        raise FileNotFoundError(f"Registre introuvable : {racine}")
    courtiers = {c.id: c for c in map(_courtier, _fiches(racine / "courtiers"))}
    lois = {x.id: x for x in map(_loi, _fiches(racine / "lois"))}
    autorites = {a.id: a for a in map(_autorite, _fiches(racine / "autorites"))}
    return Registre(racine, courtiers, lois, autorites)
