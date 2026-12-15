import json
import stat

import pytest

from libroubli.profil import Profil, ProfilInvalide, charger_profil, sauver_profil


def _profil(**kw):
    base = dict(prenom="Ada", nom="Lovelace", emails=["a@x.fr"], pays_residence="FR")
    return Profil(**{**base, **kw})


def test_profil_aller_retour(tmp_path):
    p = _profil(alias=["Ada L."], ville="Paris", telephones=["+33100000000"],
                conserver_domaines=["pappers.fr"])
    chemin = tmp_path / "profil.json"
    sauver_profil(p, chemin)
    assert charger_profil(chemin) == p
    assert stat.S_IMODE(chemin.stat().st_mode) == 0o600


def test_sauver_ecrase_et_garde_0600(tmp_path):
    chemin = tmp_path / "profil.json"
    sauver_profil(_profil(), chemin)
    sauver_profil(_profil(prenom="Éloïse"), chemin)
    assert "Éloïse" in chemin.read_text(encoding="utf-8")
    assert stat.S_IMODE(chemin.stat().st_mode) == 0o600


def test_profil_sans_pays(tmp_path):
    chemin = tmp_path / "p.json"
    chemin.write_text(json.dumps({"prenom": "A", "nom": "B", "emails": ["a@x.fr"]}))
    with pytest.raises(ProfilInvalide, match="pays_residence"):
        charger_profil(chemin)


def test_profil_pays_inconnu():
    with pytest.raises(ProfilInvalide, match="pays_residence"):
        _profil(pays_residence="ZZ")


@pytest.mark.parametrize("pays", ["FR", "DE", "IS", "LI", "NO", "GB", "CH"])
def test_pays_pris_en_charge(pays):
    assert _profil(pays_residence=pays).pays_residence == pays


def test_email_contact():
    assert _profil(emails=["a@x.fr", "b@y.fr"]).email_contact == "a@x.fr"
    with pytest.raises(ProfilInvalide, match="email_contact"):
        _profil(emails=["a@x.fr", "b@y.fr"], email_contact="c@z.fr")


def test_emails_non_vides():
    with pytest.raises(ProfilInvalide, match="emails"):
        _profil(emails=[])


def test_profil_etat_requis_us():
    with pytest.raises(ProfilInvalide, match="etat_residence"):
        _profil(pays_residence="US")
    with pytest.raises(ProfilInvalide, match="etat_residence"):
        _profil(pays_residence="US", etat_residence="California")
    assert _profil(pays_residence="US", etat_residence="CA").etat_residence == "CA"


def test_message_sans_donnee_personnelle():
    with pytest.raises(ProfilInvalide) as e:
        _profil(emails=["a@x.fr"], email_contact="secret@z.fr")
    assert "secret" not in str(e.value)


def test_champ_inconnu_ou_json_invalide(tmp_path):
    chemin = tmp_path / "p.json"
    chemin.write_text("{pas du json")
    with pytest.raises(ProfilInvalide):
        charger_profil(chemin)
