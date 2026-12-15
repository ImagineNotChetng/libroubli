"""Ouverture des brouillons dans la messagerie de l'utilisateur.

Rien n'est envoyé par l'outil : chaque lettre devient un lien mailto: ouvert
dans le client mail, l'utilisateur clique sur Envoyer puis indique ce qui est parti."""
from __future__ import annotations

import subprocess
import webbrowser
from dataclasses import dataclass
from datetime import date
from typing import Callable, Protocol
from urllib.parse import quote

from libroubli.lettres import Lettre
from libroubli.stockage import Stockage

LONGUEUR_MAX_MAILTO = 1800

_COMMANDES_PRESSE_PAPIERS = (
    ["pbcopy"],
    ["clip"],
    ["wl-copy"],
    ["xclip", "-selection", "clipboard"],
)


class PressePapiersIndisponible(RuntimeError):
    pass


class MessagerieIndisponible(RuntimeError):
    pass


def lien_mailto(lettre: Lettre, avec_corps: bool = True) -> str:
    lien = (f"mailto:{quote(lettre.destinataire, safe='@')}"
            f"?subject={quote(lettre.objet, safe='')}")
    if avec_corps:
        corps = lettre.corps.replace("\r\n", "\n").replace("\n", "\r\n")
        lien += f"&body={quote(corps, safe='')}"
    return lien


@dataclass(frozen=True)
class Ouverture:
    lettre: Lettre
    lien: str
    corps_copie: bool


class Messagerie(Protocol):
    def ouvrir(self, lien: str) -> None: ...
    def copier(self, texte: str) -> None: ...


class MessagerieSysteme:
    def ouvrir(self, lien: str) -> None:
        if not webbrowser.open(lien):
            raise MessagerieIndisponible(
                "Aucun client de messagerie n'a pu être ouvert.")

    def copier(self, texte: str) -> None:
        donnees = texte.encode("utf-8")
        for commande in _COMMANDES_PRESSE_PAPIERS:
            try:
                subprocess.run(commande, input=donnees, check=True)
                return
            except (FileNotFoundError, subprocess.CalledProcessError):
                continue
        raise PressePapiersIndisponible(
            "Aucune commande de presse-papiers disponible "
            "(pbcopy, clip, wl-copy, xclip).")


def preparer(lettre: Lettre) -> Ouverture:
    complet = lien_mailto(lettre)
    if len(complet) <= LONGUEUR_MAX_MAILTO:
        return Ouverture(lettre, complet, False)
    return Ouverture(lettre, lien_mailto(lettre, avec_corps=False), True)


@dataclass
class Bilan:
    confirmees: int
    non_confirmees: int
    restantes: int


def traiter_lot(lettres: list[Lettre], stockage: Stockage, messagerie: Messagerie,
                confirmer: Callable[[list[Ouverture]], set[int]], aujourdhui: date,
                max_par_jour: int = 50, taille_lot: int = 10,
                relance: bool = False) -> Bilan:
    """Ouvre les brouillons par lots, puis n'enregistre que les lettres confirmées.

    Hors relance, les lettres dont tous les courtiers ont déjà une demande sont
    ignorées. Les lettres trop longues pour un lien sont ouvertes une à une."""
    if not relance:
        lettres = [l for l in lettres
                   if not all(stockage.deja_demande(c) for c in l.courtier_ids)]
    marge = max(0, max_par_jour - stockage.envois_du_jour(aujourdhui))
    a_ouvrir = lettres[:marge]
    bilan = Bilan(0, 0, len(lettres) - len(a_ouvrir))

    def valider(lot: list[Ouverture]) -> None:
        partis = {i for i in confirmer(lot) if 0 <= i < len(lot)}
        for i in sorted(partis):
            stockage.enregistrer_envoi(lot[i].lettre, aujourdhui)
        bilan.confirmees += len(partis)
        bilan.non_confirmees += len(lot) - len(partis)

    lot: list[Ouverture] = []
    for lettre in a_ouvrir:
        o = preparer(lettre)
        if o.corps_copie:
            if lot:
                valider(lot)
                lot = []
            messagerie.copier(lettre.corps)
            messagerie.ouvrir(o.lien)
            valider([o])
            continue
        messagerie.ouvrir(o.lien)
        lot.append(o)
        if len(lot) >= taille_lot:
            valider(lot)
            lot = []
    if lot:
        valider(lot)
    return bilan
