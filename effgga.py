#!/usr/bin/env python3
"""effgga : envoi de demandes d'effacement RGPD (article 17) aux courtiers de données.

Usage :
    python3 effgga.py apercu [--site NOM] [--categorie courtier|reseau_social|marchand|moteur]           affiche les lettres sans rien envoyer
    python3 effgga.py envoyer [--site NOM] [--categorie ...] [--confirmer]
    python3 effgga.py relancer [--confirmer]        relance les sites muets depuis plus de 30 jours
    python3 effgga.py fait NOM                      marque un site comme traité (données effacées)
    python3 effgga.py statut                        tableau de suivi
    python3 effgga.py importer FICHIER.csv          importe une liste de courtiers (format Persprotect)
    python3 effgga.py detecter                      cherche où vos données sont exposées
    python3 effgga.py valider                       ajoute les sites détectés à sites.json (oui/non)
    python3 effgga.py verifier                      vérifie si les pages signalées ont disparu
    python3 effgga.py surveiller [--confirmer]      detecter + verifier + relancer + rapport (hebdomadaire)

Sans --confirmer, « envoyer » et « relancer » n'envoient rien (simulation).

Fichiers :
    identite.json   vos informations (copier identite.exemple.json)
    sites.json      liste des sites ciblés
    suivi.json      historique des envois (créé automatiquement)

SMTP (variables d'environnement) :
    SMTP_USER, SMTP_PASSWORD (mot de passe d'application Gmail), SMTP_HOST, SMTP_PORT
Détection :
    BRAVE_API_KEY (https://brave.com/search/api/), HIBP_API_KEY (https://haveibeenpwned.com/API/Key)
"""

import argparse
import json
import os
import smtplib
import ssl
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from urllib.parse import urlparse

import detection

ICI = Path(__file__).resolve().parent
F_IDENTITE = ICI / "identite.json"
F_SITES = ICI / "sites.json"
F_SUIVI = ICI / "suivi.json"
F_DETECTIONS = ICI / "detections.json"
F_RAPPORT = ICI / "rapport.md"
DELAI_JOURS = 30  # RGPD art. 12.3 : un mois
CATEGORIES = ["courtier", "reseau_social", "marchand", "moteur", "pourriel", "detecte", "fuite"]
PAUSE_SECONDES = 5
MAX_PAR_JOUR = 50  # Gmail bloque au-delà d'environ 500 envois par jour ; on reste très en dessous  # espace les envois pour éviter le filtrage anti-spam

LETTRE_FR = """Madame, Monsieur,

En application de l'article 17 du Règlement (UE) 2016/679 (RGPD), je vous demande d'effacer toutes les données personnelles me concernant que vous détenez, en particulier celles publiées ou traitées via {site}.

Sur le fondement de l'article 21 du RGPD, je m'oppose en outre à tout traitement de ces données, y compris à des fins de prospection commerciale, de profilage ou de revente.

Éléments permettant de m'identifier dans vos fichiers :
{identification}
Je vous demande également, conformément à l'article 19 du RGPD, de notifier cet effacement à tout destinataire à qui ces données ont été communiquées, et de me confirmer l'effacement par écrit.

Vous disposez d'un mois à compter de la réception de cette demande pour y répondre (article 12.3 du RGPD). Sans réponse satisfaisante dans ce délai, je saisirai la Commission nationale de l'informatique et des libertés (CNIL).

Les informations ci-dessus vous sont transmises dans le seul but de traiter cette demande et ne doivent servir à aucune autre fin.

Je vous prie d'agréer, Madame, Monsieur, mes salutations distinguées.

{signature}
"""

LETTRE_EN = """Dear Sir or Madam,

Pursuant to Article 17 of Regulation (EU) 2016/679 (GDPR), I request the erasure of all personal data concerning me that you hold, in particular data published or processed through {site}. As an EU resident, the GDPR applies to your processing of my data (Article 3.2).

Under Article 21 GDPR, I also object to any processing of this data, including for direct marketing, profiling or resale.

Information to identify me in your records:
{identification}
Under Article 19 GDPR, please notify this erasure to every recipient to whom the data was disclosed, and confirm the erasure to me in writing.

You must respond within one month of receipt (Article 12.3 GDPR). Without a satisfactory response, I will file a complaint with the French data protection authority (CNIL).

The information above is provided solely to process this request and must not be used for any other purpose.

Yours faithfully,

{signature}
"""

RELANCE_FR = """Madame, Monsieur,

Le {date_envoi}, je vous ai adressé une demande d'effacement de mes données personnelles au titre de l'article 17 du RGPD. Le délai d'un mois prévu par l'article 12.3 est expiré et je n'ai reçu aucune réponse satisfaisante.

Je vous demande de procéder à l'effacement sans délai et de me le confirmer. À défaut de réponse sous 8 jours, je déposerai une plainte auprès de la CNIL.

Pour rappel, éléments d'identification :
{identification}
{signature}
"""

RELANCE_EN = """Dear Sir or Madam,

On {date_envoi}, I sent you a request for the erasure of my personal data under Article 17 GDPR. The one-month deadline set by Article 12.3 has expired without a satisfactory response.

Please erase my data without further delay and confirm it to me. Without a response within 8 days, I will file a complaint with the CNIL.

Identification details, as a reminder:
{identification}
{signature}
"""

OBJETS = {
    ("fr", False): "Demande d'effacement de données personnelles (article 17 RGPD)",
    ("en", False): "GDPR Article 17 erasure request",
    ("fr", True): "RELANCE : demande d'effacement RGPD restée sans réponse",
    ("en", True): "REMINDER: unanswered GDPR erasure request",
}


def charger(fichier, defaut=None):
    if not fichier.exists():
        if defaut is not None:
            return defaut
        sys.exit(f"Fichier manquant : {fichier.name}")
    return json.loads(fichier.read_text(encoding="utf-8"))


def sauver_suivi(suivi):
    F_SUIVI.write_text(json.dumps(suivi, indent=2, ensure_ascii=False), encoding="utf-8")


def bloc_identification(identite, site, langue):
    libelles = {
        "fr": {"nom": "Nom", "prenom": "Prénom", "autres_noms": "Autres noms utilisés",
               "email": "Adresse électronique", "adresse": "Adresse postale",
               "telephone": "Téléphone", "urls": "Pages me concernant"},
        "en": {"nom": "Last name", "prenom": "First name", "autres_noms": "Other names used",
               "email": "Email", "adresse": "Postal address",
               "telephone": "Phone", "urls": "Pages about me"},
    }[langue]
    lignes = []
    for cle in ("prenom", "nom", "autres_noms", "email", "adresse", "telephone"):
        valeur = identite.get(cle)
        if isinstance(valeur, list):
            valeur = ", ".join(valeur)
        if valeur:
            lignes.append(f"- {libelles[cle]} : {valeur}" if langue == "fr"
                          else f"- {libelles[cle]}: {valeur}")
    urls = site.get("urls") or []
    if urls:
        lignes.append(f"- {libelles['urls']} :" if langue == "fr" else f"- {libelles['urls']}:")
        lignes.extend(f"    {u}" for u in urls)
    return "\n".join(lignes) + "\n"


def rediger(identite, site, relance=False, date_envoi=None):
    langue = site.get("langue", "fr")
    modele = {("fr", False): LETTRE_FR, ("en", False): LETTRE_EN,
              ("fr", True): RELANCE_FR, ("en", True): RELANCE_EN}[(langue, relance)]
    corps = modele.format(
        site=site["nom"],
        identification=bloc_identification(identite, site, langue),
        signature=f"{identite['prenom']} {identite['nom']}",
        date_envoi=date_envoi or "",
    )
    return OBJETS[(langue, relance)], corps


def construire_message(identite, site, objet, corps):
    msg = EmailMessage()
    msg["From"] = f"{identite['prenom']} {identite['nom']} <{identite['email']}>"
    msg["To"] = site["email"]
    msg["Subject"] = objet
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid()
    msg.set_content(corps)
    return msg


def connexion_smtp():
    user = os.environ.get("SMTP_USER")
    mdp = os.environ.get("SMTP_PASSWORD")
    if not user or not mdp:
        sys.exit("Définissez SMTP_USER et SMTP_PASSWORD (mot de passe d'application).")
    hote = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "587"))
    contexte = ssl.create_default_context()  # vérifie le certificat du serveur
    if port == 465:
        serveur = smtplib.SMTP_SSL(hote, port, timeout=30, context=contexte)
    else:
        serveur = smtplib.SMTP(hote, port, timeout=30)
        serveur.starttls(context=contexte)
    serveur.login(user, mdp)
    return serveur


def selection(sites, nom, categorie=None):
    if categorie:
        sites = [s for s in sites if s.get("categorie") == categorie]
    if not nom:
        return sites
    choisis = [s for s in sites if s["nom"].lower() == nom.lower()]
    if not choisis:
        sys.exit(f"Site inconnu : {nom}")
    return choisis


def cmd_apercu(args, identite, sites, suivi):
    for site in selection(sites, args.site, args.categorie):
        print("=" * 72)
        if site.get("note"):
            print(f"Note : {site['note']}")
        if not site.get("email"):
            print(f"{site['nom']} : pas d'adresse email, formulaire manuel : {site.get('formulaire')}")
            print("Texte à coller dans le formulaire :\n")
        else:
            print(f"À : {site['email']}")
        objet, corps = rediger(identite, site)
        print(f"Objet : {objet}\n\n{corps}")


def envoyer_lot(lot, identite, suivi, confirmer, relance):
    if not lot:
        print("Rien à envoyer.")
        return
    serveur = connexion_smtp() if confirmer else None
    try:
        for i, (site, date_envoi) in enumerate(lot):
            objet, corps = rediger(identite, site, relance, date_envoi)
            if not confirmer:
                print(f"[simulation] {site['nom']} <{site['email']}> : {objet}")
                continue
            if i:
                time.sleep(PAUSE_SECONDES)
            serveur.send_message(construire_message(identite, site, objet, corps))
            for membre in site.get("membres", [site["nom"]]):
                entree = suivi.setdefault(membre, {"statut": "envoyé"})
                cle = "relance" if relance else "envoi"
                entree[cle] = date.today().isoformat()
                entree["statut"] = "relancé" if relance else "envoyé"
            sauver_suivi(suivi)
            print(f"Envoyé : {site['nom']} <{site['email']}>")
    finally:
        if serveur:
            serveur.quit()
    if not confirmer:
        print("\nSimulation seulement. Ajoutez --confirmer pour envoyer réellement.")


def a_conserver(site, identite):
    garder = detection.IGNORES_PAR_DEFAUT | set(identite.get("conserver_domaines") or [])
    return domaine_du_site(site) in garder


def regrouper_par_email(lot):
    """Une seule lettre par adresse quand plusieurs sites d'un même groupe la partagent."""
    groupes = {}
    for site, date_envoi in lot:
        groupes.setdefault(site["email"].lower(), []).append((site, date_envoi))
    resultat = []
    for membres in groupes.values():
        premier, date_envoi = membres[0]
        if len(membres) == 1:
            resultat.append((premier, date_envoi))
            continue
        noms = [m["nom"] for m, _ in membres]
        fusion = {**premier, "nom": ", ".join(noms), "membres": noms,
                  "urls": [u for m, _ in membres for u in m.get("urls") or []]}
        resultat.append((fusion, date_envoi))
    return resultat


def cmd_envoyer(args, identite, sites, suivi):
    lot = []
    for site in selection(sites, args.site, args.categorie):
        if a_conserver(site, identite):
            print(f"Conservé (liste blanche) : {site['nom']}")
        elif not site.get("email"):
            print(f"Ignoré (formulaire manuel) : {site['nom']} : {site.get('formulaire')}")
        elif site["nom"] in suivi and not args.site:
            print(f"Ignoré (déjà envoyé le {suivi[site['nom']].get('envoi')}) : {site['nom']}")
        else:
            lot.append((site, None))
    lot = regrouper_par_email(lot)
    if len(lot) > args.max:
        print(f"{len(lot)} demandes en attente : envoi des {args.max} premières, relancez demain pour la suite.")
        lot = lot[:args.max]
    envoyer_lot(lot, identite, suivi, args.confirmer, relance=False)


def cmd_importer(args, identite, sites, suivi):
    import csv
    connus = domaines_connus(sites)
    noms = {s["nom"] for s in sites}
    ajoutes = 0
    with open(args.fichier, encoding="utf-8", newline="") as f:
        for ligne in csv.DictReader(f):
            dom = detection.domaine("https://" + ligne["domain"].strip())
            if not dom or dom in connus:
                continue
            nom = ligne["company"].strip()
            if nom in noms:  # plusieurs sites d'un même réseau : le domaine les distingue
                nom = f"{nom} ({dom})"
            noms.add(nom)
            site = {"nom": nom, "domaine": dom, "categorie": "courtier", "langue": "en",
                    "urls": [], "source": "Persprotect (CC BY 4.0)"}
            if ligne.get("optOutEmail", "").strip():
                site["email"] = ligne["optOutEmail"].strip()
            elif ligne.get("optOutUrl", "").strip():
                site["formulaire"] = ligne["optOutUrl"].strip()
            else:
                continue
            if ligne.get("guide", "").strip():
                site["note"] = ligne["guide"].strip()
            sites.append(site)
            connus.add(dom)
            ajoutes += 1
    F_SITES.write_text(json.dumps(sites, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{ajoutes} courtier(s) ajouté(s), {len(sites)} sites au total.")


def cmd_relancer(args, identite, sites, suivi):
    limite = date.today() - timedelta(days=DELAI_JOURS)
    lot = []
    for site in sites:
        entree = suivi.get(site["nom"])
        if not entree or entree["statut"] != "envoyé" or not site.get("email"):
            continue
        if date.fromisoformat(entree["envoi"]) <= limite:
            date_fr = datetime.fromisoformat(entree["envoi"]).strftime("%d/%m/%Y")
            lot.append((site, date_fr))
    envoyer_lot(regrouper_par_email(lot), identite, suivi, args.confirmer, relance=True)


def cmd_fait(args, identite, sites, suivi):
    selection(sites, args.nom)
    suivi.setdefault(args.nom, {})["statut"] = "effacé"
    suivi[args.nom]["confirme"] = date.today().isoformat()
    sauver_suivi(suivi)
    print(f"{args.nom} marqué comme effacé.")


def cmd_statut(args, identite, sites, suivi):
    print(f"{'Site':<26}{'Catégorie':<16}{'Statut':<12}{'Envoi':<12}{'Échéance':<12}Relance")
    for site in sites:
        e = suivi.get(site["nom"], {})
        statut = e.get("statut") or ("formulaire" if not site.get("email") else "à envoyer")
        echeance = ""
        if e.get("envoi"):
            echeance = (date.fromisoformat(e["envoi"]) + timedelta(days=DELAI_JOURS)).isoformat()
        print(f"{site['nom']:<26}{site.get('categorie', ''):<16}{statut:<12}{e.get('envoi', ''):<12}{echeance:<12}{e.get('relance', '')}")


def domaine_du_site(site):
    """Domaine propre du site : champ "domaine", sinon formulaire, sinon email."""
    if site.get("domaine"):
        return site["domaine"]
    for champ in ("formulaire", "email"):
        if site.get(champ):
            return detection.domaine(site[champ])
    return ""


def domaines_connus(sites):
    return {domaine_du_site(s) for s in sites} - {""}


def site_par_domaine(sites, dom):
    return next((s for s in sites if domaine_du_site(s) == dom), None)


def cles_api():
    return {"brave": os.environ.get("BRAVE_API_KEY"), "hibp": os.environ.get("HIBP_API_KEY")}


def cmd_detecter(args, identite, sites, suivi):
    """Cherche les expositions ; renvoie la liste des domaines nouveaux."""
    connus = charger(F_DETECTIONS, defaut={})
    trouves = detection.detecter(identite, cles_api(), deja_connus=set())
    nouveaux = []
    for dom, info in trouves.items():
        site = site_par_domaine(sites, dom)
        if site is not None:
            # Site déjà suivi : on ajoute les pages trouvées à ses urls.
            urls = site.setdefault("urls", [])
            urls += [u for u in info["urls"] if u not in urls]
            continue
        if dom not in connus:
            info["statut"] = "a_valider"
            info["vu_le"] = date.today().isoformat()
            connus[dom] = info
            nouveaux.append(dom)
        else:
            connus[dom]["urls"] = list(dict.fromkeys(connus[dom].get("urls", []) + info["urls"]))
    F_SITES.write_text(json.dumps(sites, indent=2, ensure_ascii=False), encoding="utf-8")
    F_DETECTIONS.write_text(json.dumps(connus, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{len(nouveaux)} nouveau(x) site(s) à valider : {', '.join(nouveaux) or 'aucun'}")
    if nouveaux:
        print("Lancez : python3 effgga.py valider")
    return nouveaux


def cmd_valider(args, identite, sites, suivi):
    connus = charger(F_DETECTIONS, defaut={})
    for dom, info in connus.items():
        if info.get("statut") != "a_valider":
            continue
        print("=" * 72)
        print(f"{dom}  (source : {info['source']})")
        for u in info.get("urls", [])[:5]:
            print(f"  {u}")
        if info.get("fuite"):
            f = info["fuite"]
            print(f"  Fuite {f['nom']} du {f['date']} : {', '.join(f['donnees'])}")
        print(f"  Contact trouvé : {info.get('email') or 'aucun'}")
        rep = input("Demander l'effacement ? [o]ui / [n]on (homonyme, mon propre site) / [p]lus tard : ").strip().lower()
        if rep == "o":
            email = input(f"Email de contact [{info.get('email') or 'vide = formulaire manuel'}] : ").strip() \
                or info.get("email")
            site = {"nom": dom, "domaine": dom, "categorie": "fuite" if info["source"] == "fuite" else "detecte",
                    "langue": "fr" if dom.endswith((".fr", ".be", ".ch")) else "en",
                    "urls": info.get("urls", [])}
            if email:
                site["email"] = email
            else:
                site["formulaire"] = f"https://{dom}"
            sites.append(site)
            info["statut"] = "ajoute"
        elif rep == "n":
            info["statut"] = "ignore"
    F_SITES.write_text(json.dumps(sites, indent=2, ensure_ascii=False), encoding="utf-8")
    F_DETECTIONS.write_text(json.dumps(connus, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Lancez : python3 effgga.py envoyer   (puis --confirmer)")


def cmd_verifier(args, identite, sites, suivi):
    """Vérifie les pages des sites contactés ; renvoie la liste des sites encore exposés."""
    encore = []
    for site in sites:
        e = suivi.get(site["nom"])
        if not e or not site.get("urls") or e.get("statut") == "effacé (vérifié)":
            continue
        etats = [detection.encore_en_ligne(u, identite) for u in site["urls"]]
        if all(x is False for x in etats):
            e["statut"] = "effacé (vérifié)"
            e["verifie"] = date.today().isoformat()
            print(f"Effacé : {site['nom']}")
        elif any(etats):
            e["toujours_en_ligne"] = date.today().isoformat()
            if e.get("statut") == "effacé":  # le site a confirmé mais la page est toujours là
                e["statut"] = "envoyé"
            encore.append(site["nom"])
            print(f"Toujours en ligne : {site['nom']}")
    sauver_suivi(suivi)
    return encore


def notifier(titre, message):
    if sys.platform == "darwin":
        script = f'display notification {json.dumps(message)} with title {json.dumps(titre)}'
        subprocess.run(["osascript", "-e", script], check=False)


def cmd_surveiller(args, identite, sites, suivi):
    print("== Détection ==")
    nouveaux = cmd_detecter(args, identite, sites, suivi)
    print("\n== Vérification des effacements ==")
    encore = cmd_verifier(args, identite, sites, suivi)
    print("\n== Relances ==")
    cmd_relancer(args, identite, sites, suivi)

    lignes = [f"# Rapport d'exposition du {date.today().isoformat()}", ""]
    lignes.append(f"- Nouveaux sites à valider : {len(nouveaux)} {', '.join(nouveaux)}")
    lignes.append(f"- Pages toujours en ligne malgré la demande : {len(encore)} {', '.join(encore)}")
    comptes = {}
    for site in sites:
        st = suivi.get(site["nom"], {}).get("statut") or "à traiter"
        comptes[st] = comptes.get(st, 0) + 1
    lignes += ["", "| Statut | Sites |", "|---|---|"]
    lignes += [f"| {k} | {v} |" for k, v in sorted(comptes.items())]
    F_RAPPORT.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    print(f"\nRapport : {F_RAPPORT}")
    if nouveaux or encore:
        notifier("effgga", f"{len(nouveaux)} nouvelle(s) exposition(s), {len(encore)} page(s) toujours en ligne")


def main():
    p = argparse.ArgumentParser(description="Demandes d'effacement RGPD.")
    sp = p.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("apercu")
    a.add_argument("--site")
    a.add_argument("--categorie", choices=CATEGORIES)
    e = sp.add_parser("envoyer")
    e.add_argument("--site")
    e.add_argument("--categorie", choices=CATEGORIES)
    e.add_argument("--max", type=int, default=MAX_PAR_JOUR)
    e.add_argument("--confirmer", action="store_true")
    r = sp.add_parser("relancer")
    r.add_argument("--confirmer", action="store_true")
    f = sp.add_parser("fait")
    f.add_argument("nom")
    sp.add_parser("statut")
    im = sp.add_parser("importer")
    im.add_argument("fichier")
    sp.add_parser("detecter")
    sp.add_parser("valider")
    sp.add_parser("verifier")
    sv = sp.add_parser("surveiller")
    sv.add_argument("--confirmer", action="store_true")
    args = p.parse_args()

    identite = {} if args.cmd in ("importer", "statut") else charger(F_IDENTITE)
    sites = charger(F_SITES)
    suivi = charger(F_SUIVI, defaut={})
    {"apercu": cmd_apercu, "envoyer": cmd_envoyer, "relancer": cmd_relancer,
     "fait": cmd_fait, "statut": cmd_statut, "importer": cmd_importer,
     "detecter": cmd_detecter, "valider": cmd_valider, "verifier": cmd_verifier,
     "surveiller": cmd_surveiller}[args.cmd](args, identite, sites, suivi)


if __name__ == "__main__":
    main()
