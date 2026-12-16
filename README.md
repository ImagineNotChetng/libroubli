# Libroubli

Libroubli prépare vos demandes d'effacement RGPD et CCPA aux courtiers en données. Le registre ouvert recense près de 500 courtiers, leur contact et la loi applicable. L'outil rédige une lettre par courtier, dans la bonne langue, avec le bon article de loi.

Vous envoyez chaque lettre depuis votre propre messagerie. Libroubli n'envoie rien tout seul et ne possède aucun serveur SMTP.

## Installation

Python 3.11 ou plus récent est requis. Depuis ce dépôt :

```
python3 -m venv .venv
.venv/bin/pip install ./outil
```

Vous pouvez aussi utiliser `pipx install ./outil`. La commande `libroubli` lit le registre dans `./registre`. Changez ce dossier avec `--registre DIR` ou `LIBROUBLI_REGISTRE`. Vos données vivent dans `~/.local/share/libroubli`, ou dans `--donnees DIR` ou `LIBROUBLI_DONNEES`.

## Démarrage rapide

1. `libroubli init` crée votre profil : nom, adresses email, pays de résidence. L'outil vous demande aussi quelles catégories de courtiers vous acceptez de contacter sans détection préalable. Sans consentement, il ne prépare aucune lettre.
2. `libroubli apercu` affiche les lettres sans rien envoyer. Ajoutez `--courtier ID` pour un seul courtier.
3. `libroubli envoyer` simule l'envoi et liste les lettres prévues.
4. `libroubli envoyer --confirmer` ouvre un brouillon dans votre messagerie par lettre. Vous relisez, vous envoyez, puis vous confirmez dans le terminal les lettres réellement parties.
5. `libroubli relancer` prépare les relances quand le délai légal est dépassé. Ajoutez `--confirmer` pour ouvrir les brouillons.
6. `libroubli statut` liste toutes les demandes avec leur échéance.
7. `libroubli marquer ID confirmee` change le statut d'une demande (`envoyee`, `relancee`, `confirmee`, `refusee`, `action_requise`).

Vous venez du prototype ? `libroubli migrer --depuis DIR --pays FR` reprend votre identité et votre suivi. `DIR` est le dossier qui contient vos `identite.json`, `suivi.json` et `sites.json` (le prototype les écrivait à la racine du dépôt). Pour un profil américain, ajoutez `--etat XX`. La migration ne consent à aucune catégorie : ajoutez les catégories de votre choix à `consentement_categories` dans `profil.json` (par défaut `~/.local/share/libroubli/profil.json`). La commande liste les catégories disponibles. `libroubli init --force` remplace tout le profil.

## Comment l'envoi fonctionne

- Chaque lettre s'ouvre comme brouillon `mailto:` dans votre messagerie par défaut. Vous la relisez et vous l'envoyez vous-même.
- L'outil enregistre une demande seulement après votre confirmation.
- Il envoie au plus 50 lettres par jour. Changez ce plafond avec `--max N`.
- Quand une lettre dépasse la taille d'un lien `mailto:`, l'outil copie le corps dans le presse-papiers et vous le collez dans le brouillon. Il faut `pbcopy` (macOS), `clip` (Windows), `wl-copy` ou `xclip` (Linux). La limite est de 1800 caractères sous Windows, où les clients mail tronquent les liens vers 2000, et de 8000 ailleurs. Réglez-la avec la variable `LIBROUBLI_MAILTO_MAX`. Vérifiez que le premier brouillon contient la lettre en entier.
- Les courtiers qui partagent une adresse reçoivent une seule lettre.
- Une liste blanche protège vos domaines à conserver (LinkedIn, GitHub, vos sites). Ajoutez les vôtres dans `conserver_domaines`.
- Le moteur de juridiction choisit la loi, la langue et le délai selon votre pays et celui du courtier.

L'historique reste sur votre machine, dans une base SQLite. Les adresses des destinataires n'y figurent que sous forme de hachage.

## Ce qui reste manuel

- Les courtiers qui n'acceptent que des formulaires. `libroubli apercu` affiche l'URL et le texte à coller.
- Les captchas.
- Les vérifications d'identité demandées par certains courtiers.
- Les sites de fuites de données. Libroubli ne les traite pas.

## Licences

Tout le projet, code, registre et modèles de lettres, est sous la licence publique de l'Union européenne, EUPL v. 1.2. La Commission européenne publie cette licence libre et copyleft dans les 23 langues officielles de l'Union, avec la même valeur juridique : https://interoperable-europe.ec.europa.eu/collection/eupl/eupl-text-eupl-12

Le texte officiel se trouve dans `LICENSE`. L'EUPL reste compatible avec la GPL, l'AGPL, la MPL, la LGPL et la CeCILL.

Crédits :

- Fiches importées du jeu de données Persprotect, sous licence CC BY 4.0.
- Modèles dérivés de Scrubbr (jamessk22, MIT) et de digital-footprint (Marc Shade, MIT).

Le détail se trouve dans `registre/CREDITS.md` et `registre/modeles/NOTICE`.

## Contribuer au registre

Ajoutez ou corrigez une fiche dans `registre/courtiers/`. Citez une source officielle et la date de vérification. Lancez ensuite le validateur :

```
python registre/outils/valider.py registre/
```

Le code de sortie 0 signifie que le registre est valide. Dans le cas contraire, le validateur nomme le fichier et le champ en cause. Le dossier `registre/tests` contient les tests du registre.
