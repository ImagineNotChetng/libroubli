import shutil
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
REGISTRE_REEL = REPO / "registre"

_BASE = {"categorie": "people_search", "methode": "email",
         "source_url": "https://exemple.invalid/optout", "verifie_le": "2026-12-15"}

COURTIERS = [
    {"id": "fr-exemple", "nom": "FR Exemple", "domaines": ["fr.example"], "pays": "FR",
     "email": "dpo@fr.example"},
    {"id": "us-exemple", "nom": "US Exemple", "domaines": ["us.example"], "pays": "US",
     "email": "privacy@us.example"},
    {"id": "us-reseau-a", "nom": "Réseau A", "domaines": ["reseau-a.example"], "pays": "US",
     "email": "privacy@reseau.example", "groupe": "reseau"},
    {"id": "us-reseau-b", "nom": "Réseau B", "domaines": ["reseau-b.example"], "pays": "US",
     "email": "privacy@reseau.example", "groupe": "reseau"},
]


@pytest.fixture
def registre_test(tmp_path: Path) -> Path:
    racine = tmp_path / "registre"
    for dossier in ("lois", "autorites", "modeles"):
        shutil.copytree(REGISTRE_REEL / dossier, racine / dossier)
    (racine / "courtiers").mkdir()
    for c in COURTIERS:
        fiche = {**_BASE, **c}
        (racine / "courtiers" / f"{c['id']}.yaml").write_text(
            yaml.safe_dump(fiche, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (racine / "groupes").mkdir()
    (racine / "groupes" / "reseau.yaml").write_text(
        "id: reseau\nnom: Réseau\nemail: privacy@reseau.example\n", encoding="utf-8")
    return racine
