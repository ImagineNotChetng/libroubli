import hashlib
import os
import stat
from datetime import date

import pytest

from libroubli.juridiction import Choix
from libroubli.lettres import Lettre
from libroubli.stockage import Stockage

J0 = date(2026, 12, 15)


def lettre(ids=("a", "b"), dest="Privacy@Example.com", ref="REF-1", delai=30):
    choix = Choix(loi_id="rgpd", langue="fr", delai_jours=delai,
                  autorite_id=None, retrait_volontaire=False)
    return Lettre(destinataire=dest, objet="o", corps="c",
                  courtier_ids=tuple(ids), choix=choix, ref=ref)


@pytest.fixture
def st(tmp_path):
    with Stockage(tmp_path / "h.db") as s:
        yield s


def par_id(st):
    return {d["courtier_id"]: d for d in st.demandes()}


def test_envoi_cree_demandes_du_groupe(st):
    st.enregistrer_envoi(lettre(), J0)
    d = par_id(st)
    assert set(d) == {"a", "b"}
    assert all(x["statut"] == "envoyee" for x in d.values())
    assert d["a"]["loi_id"] == "rgpd" and d["a"]["ref"] == "REF-1"
    assert d["a"]["envoyee_le"] == "2026-12-15"
    assert st.deja_demande("a") and not st.deja_demande("z")


def test_echeance_rgpd(st):
    st.enregistrer_envoi(lettre(), J0)
    assert par_id(st)["a"]["echeance"] == "2027-01-14"


def test_envois_du_jour_compte_les_lettres(st):
    st.enregistrer_envoi(lettre(), J0)
    st.enregistrer_envoi(lettre(ids=("c",), dest="x@y.fr"), J0)
    st.enregistrer_envoi(lettre(ids=("d",), dest="z@y.fr"), date(2026, 12, 16))
    assert st.envois_du_jour(J0) == 2
    assert st.envois_du_jour(date(2026, 12, 16)) == 1
    assert st.envois_du_jour(date(2026, 12, 17)) == 0


def test_a_relancer(st):
    st.enregistrer_envoi(lettre(), J0)
    assert st.a_relancer(date(2027, 1, 14)) == []
    assert st.a_relancer(date(2027, 1, 15)) == ["a", "b"]
    st.changer_statut("a", "confirmee")
    assert st.a_relancer(date(2027, 1, 15)) == ["b"]


def test_relance_change_statut(st):
    st.enregistrer_envoi(lettre(), J0)
    j1 = date(2027, 1, 20)
    st.enregistrer_envoi(lettre(ref="REF-2", delai=15), j1)
    a = par_id(st)["a"]
    assert a["statut"] == "relancee"
    assert a["envoyee_le"] == "2026-12-15"
    assert a["relancee_le"] == "2027-01-20"
    assert a["echeance"] == "2027-02-04"
    assert a["ref"] == "REF-1"
    assert st.a_relancer(date(2027, 3, 1)) == []


def test_statut_invalide(st):
    st.enregistrer_envoi(lettre(), J0)
    with pytest.raises(ValueError):
        st.changer_statut("a", "inconnu")


def test_changer_statut_courtier_inconnu(st):
    with pytest.raises(KeyError):
        st.changer_statut("zz", "refusee")


def test_destinataire_non_stocke_en_clair(tmp_path):
    chemin = tmp_path / "h.db"
    with Stockage(chemin) as s:
        s.enregistrer_envoi(lettre(), J0)
        h = s._cx.execute("SELECT destinataire_hash FROM envois").fetchone()[0]
    assert h == hashlib.sha256(b"privacy@example.com").hexdigest()
    brut = chemin.read_bytes().lower()
    assert b"privacy@example.com" not in brut


def test_fichier_cree_en_0600(tmp_path):
    chemin = tmp_path / "h.db"
    Stockage(chemin).fermer()
    assert stat.S_IMODE(os.stat(chemin).st_mode) == 0o600


def test_persistance(tmp_path):
    chemin = tmp_path / "h.db"
    with Stockage(chemin) as s:
        s.enregistrer_envoi(lettre(), J0)
    with Stockage(chemin) as s:
        assert s.deja_demande("a")


@pytest.mark.parametrize("statut", ["relancee", "confirmee", "refusee", "action_requise"])
def test_autre_statut_laisse_intact(st, statut):
    st.enregistrer_envoi(lettre(ids=("a",)), J0)
    if statut == "relancee":
        st.enregistrer_envoi(lettre(ids=("a",), ref="REF-2"), date(2027, 1, 20))
    else:
        st.changer_statut("a", statut)
    avant = par_id(st)["a"]
    st.enregistrer_envoi(lettre(ids=("a", "n"), ref="REF-3", delai=7), date(2027, 3, 1))
    assert par_id(st)["a"] == avant
    assert par_id(st)["n"]["statut"] == "envoyee"


def test_ids_dupliques_dans_une_lettre(st):
    st.enregistrer_envoi(lettre(ids=("a", "a")), J0)
    assert par_id(st)["a"]["statut"] == "envoyee"
    assert len(st.demandes()) == 1


def test_adresse_normalisee_avant_hachage(st):
    st.enregistrer_envoi(lettre(dest="  Privacy@Example.com "), J0)
    h = st._cx.execute("SELECT destinataire_hash FROM envois").fetchone()[0]
    assert h == hashlib.sha256(b"privacy@example.com").hexdigest()


def test_importer_demande_historique(st):
    st.importer_demande("a", "rgpd", "relancee", date(2026, 10, 1), date(2026, 10, 31),
                        date(2026, 11, 5))
    d = par_id(st)["a"]
    assert (d["statut"], d["loi_id"], d["envoyee_le"], d["echeance"], d["relancee_le"]) == (
        "relancee", "rgpd", "2026-10-01", "2026-10-31", "2026-11-05")
    assert st.deja_demande("a")
    with pytest.raises(ValueError):
        st.importer_demande("b", "rgpd", "inconnu", date(2026, 10, 1), date(2026, 10, 31))
    # une demande existante n'est pas écrasée
    st.importer_demande("a", "ccpa", "envoyee", date(2026, 1, 1), date(2026, 2, 1))
    assert par_id(st)["a"]["loi_id"] == "rgpd"


def test_relance_garde_la_reference_d_origine(st):
    st.enregistrer_envoi(lettre(ids=("a",), ref="ORIGINE"), J0)
    st.enregistrer_envoi(lettre(ids=("a",), ref="NOUVELLE"), date(2027, 2, 1))
    d = par_id(st)["a"]
    assert d["statut"] == "relancee" and d["ref"] == "ORIGINE"


def test_relance_renseigne_une_reference_absente(st):
    st.importer_demande("a", "rgpd", "envoyee", J0, date(2027, 1, 14))
    assert par_id(st)["a"]["ref"] is None
    st.enregistrer_envoi(lettre(ids=("a",), ref="NOUVELLE"), date(2027, 2, 1))
    assert par_id(st)["a"]["ref"] == "NOUVELLE"
