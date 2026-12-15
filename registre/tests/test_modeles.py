from pathlib import Path
from types import SimpleNamespace as NS

import pytest
import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

REGISTRE = Path(__file__).resolve().parent.parent
MODELES = REGISTRE / "modeles"
CAS = sorted(
    (p.parent.parent.name, p.parent.name, p.name.split(".")[0])
    for p in MODELES.glob("*/*/*.txt.j2")
)
TOUS = ["adresse", "telephone", "alias", "ville"]


def _contexte(loi_id, langue, requis, volontaire, etat):
    loi = yaml.safe_load((REGISTRE / "lois" / f"{loi_id}.yaml").read_text(encoding="utf-8"))
    courtier = NS(nom="Courtier Exemple")
    return {
        "profil": NS(
            prenom="Élodie", nom="O'Brien", emails=["elodie@example.org"],
            alias=["Elo O'Brien"], telephones=["+33 6 12 34 56 78"],
            adresses=["1 rue de l'Église, 75001 Paris"], ville="Paris",
            pays_residence="FR", etat_residence=etat,
        ),
        "courtiers": [courtier],
        "noms_courtiers": "Courtier Exemple",
        "urls": ["https://exemple.com/profil/elodie"],
        "date_envoi": "01/12/2026" if langue == "fr" else "2026-12-01",
        "loi": NS(id=loi["id"], nom=loi["nom"], articles=loi["articles"],
                  delai_jours=loi["delai_jours"], prolongation_jours=loi["prolongation_jours"]),
        "choix": NS(loi_id=loi_id, langue=langue, delai_jours=loi["delai_jours"],
                    autorite_id=loi["autorite_par_defaut"], retrait_volontaire=volontaire),
        "ref": "a1b2c3d4",
        "identifiants_requis": requis,
    }


def test_modeles_decouverts():
    assert len(CAS) == 8


@pytest.mark.parametrize("loi_id,langue,type_", CAS)
@pytest.mark.parametrize("requis", [[], TOUS])
@pytest.mark.parametrize("volontaire", [False, True])
@pytest.mark.parametrize("etat", [None, "Texas"])
def test_modele_se_rend_sans_variable_indefinie(loi_id, langue, type_, requis, volontaire, etat):
    env = Environment(loader=FileSystemLoader(MODELES), undefined=StrictUndefined)
    texte = env.get_template(f"{loi_id}/{langue}/{type_}.txt.j2").render(
        **_contexte(loi_id, langue, requis, volontaire, etat)
    )
    assert "Élodie O'Brien" in texte
    assert "Subject:" not in texte
    assert ("1 rue de l'Église" in texte) == bool(requis)
    assert ("+33 6 12" in texte) == bool(requis)
    assert "elodie@example.org" in texte
    assert "https://exemple.com/profil/elodie" in texte


def test_volontaire_n_invoque_pas_de_droit_hors_etat():
    env = Environment(loader=FileSystemLoader(MODELES), undefined=StrictUndefined)
    texte = env.get_template("volontaire/en/demande.txt.j2").render(
        **_contexte("volontaire", "en", [], True, None)
    )
    assert "outside the United States" in texte
    assert "California" not in texte
    assert "I invoke" not in texte


def test_rgpd_volontaire_ne_revendique_pas_l_article_3_2():
    env = Environment(loader=FileSystemLoader(MODELES), undefined=StrictUndefined)
    texte = env.get_template("rgpd/en/demande.txt.j2").render(
        **_contexte("rgpd", "en", [], True, None)
    )
    assert "Article 3.2" not in texte
    assert "courtesy" in texte
