"""Génère les captures de terminal du site et du README.

Chaque capture reproduit la sortie réelle de `libroubli` pour une personne
fictive (Élodie Exemple). Le script n'ouvre aucune messagerie : il remplace
`MessagerieSysteme` par un faux qui ne fait rien, et répond aux questions à la
place de l'utilisateur. Les SVG contiennent du texte, pas des pixels : ils
pèsent quelques kilo-octets et restent nets à toutes les tailles.

Usage, depuis la racine du dépôt :
    .venv/bin/python docs/captures/generer.py
"""
from __future__ import annotations

import builtins
import contextlib
import io
import os
import sys
import tempfile
import textwrap
from html import escape
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
SORTIE = Path(__file__).resolve().parent
COLONNES = 86
LIGNES_MAX = 40


class MessagerieMuette:
    def ouvrir(self, lien: str) -> None:
        pass

    def copier(self, texte: str) -> None:
        pass


def executer(argv: list[str], reponses: list[str]) -> str:
    """Lance la CLI, renvoie l'écran : sorties et réponses tapées."""
    from libroubli import cli

    flux = io.StringIO()
    file_reponses = iter(reponses)

    def saisir(invite: str = "") -> str:
        reponse = next(file_reponses)
        flux.write(f"{invite}{reponse}\n")
        return reponse

    cli.MessagerieSysteme = MessagerieMuette
    ancien_input = builtins.input
    builtins.input = saisir
    try:
        with contextlib.redirect_stdout(flux), contextlib.redirect_stderr(flux):
            cli.main(argv)
    finally:
        builtins.input = ancien_input
    return flux.getvalue()


def couper(texte: str, lignes_max: int) -> list[str]:
    lignes = []
    for ligne in texte.rstrip("\n").split("\n"):
        # Retour à la ligne plutôt que coupure : la lettre reste lisible en entier.
        lignes.extend(textwrap.wrap(ligne, COLONNES, subsequent_indent="  ", drop_whitespace=False) or [""])
    if len(lignes) > lignes_max:
        lignes = lignes[: lignes_max - 1] + ["[…]"]
    return lignes


def svg(commande: str, sortie: str, titre: str, lignes_max: int = LIGNES_MAX) -> str:
    lignes = [f"$ {commande}"] + couper(sortie, lignes_max)
    largeur, hauteur_ligne, marge = 840, 21, 18
    hauteur = 34 + marge + hauteur_ligne * len(lignes) + marge
    texte = []
    for i, ligne in enumerate(lignes):
        y = 34 + marge + hauteur_ligne * (i + 1) - 5
        classe = ' class="c"' if i == 0 else ""
        texte.append(f'<text x="{marge}" y="{y}"{classe} xml:space="preserve">{escape(ligne)}</text>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largeur} {hauteur}" role="img" aria-labelledby="t">
<title id="t">{escape(titre)}</title>
<style>
text{{font:14px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;fill:#DCE3EE}}
.c{{fill:#9DB4FF}}
.b{{fill:#6B7690}}
</style>
<rect width="{largeur}" height="{hauteur}" rx="10" fill="#172036"/>
<rect width="{largeur}" height="34" rx="10" fill="#222C47"/>
<rect y="24" width="{largeur}" height="10" fill="#222C47"/>
<circle cx="20" cy="17" r="5" fill="#6B7690"/><circle cx="38" cy="17" r="5" fill="#6B7690"/><circle cx="56" cy="17" r="5" fill="#6B7690"/>
<text x="{largeur // 2}" y="21" text-anchor="middle" class="b">{escape(titre)}</text>
{chr(10).join(texte)}
</svg>
"""


def main() -> None:
    sys.path.insert(0, str(RACINE / "outil" / "src"))
    with tempfile.TemporaryDirectory() as donnees:
        os.environ["LIBROUBLI_DONNEES"] = donnees
        base = ["--registre", str(RACINE / "registre")]
        captures = [
            ("init.svg", "libroubli init", "Créer son profil",
             base + ["init"],
             ["Élodie", "Exemple", "elodie@example.org, e.exemple@example.net", "",
              "FR", "n", "n", "o"]),
            ("apercu.svg", "libroubli apercu --courtier apollo", "Relire une lettre",
             base + ["apercu", "--courtier", "apollo"], []),
            ("envoyer.svg", "libroubli envoyer --confirmer --max 3", "Ouvrir les brouillons et confirmer",
             base + ["envoyer", "--confirmer", "--max", "3"], ["t"]),
            ("statut.svg", "libroubli statut", "Suivre ses demandes",
             base + ["statut"], []),
        ]
        for fichier, commande, titre, argv, reponses in captures:
            # Le dossier temporaire devient le chemin par défaut que verra l'utilisateur.
            sortie = executer(argv, reponses).replace(donnees, "~/.local/share/libroubli")
            lignes_max = 12 if fichier == "statut.svg" else LIGNES_MAX
            (SORTIE / fichier).write_text(svg(commande, sortie, titre, lignes_max), encoding="utf-8")
            print(f"{fichier} : {len(sortie.splitlines())} lignes")


if __name__ == "__main__":
    main()
