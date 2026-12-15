"""Détection des sites qui exposent vos données, et recherche de leur contact RGPD.

Sources :
    Brave Search API  (BRAVE_API_KEY)  : pages web qui citent votre nom, email ou téléphone
    Have I Been Pwned (HIBP_API_KEY)   : fuites de bases de données contenant votre email
"""

import html
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

AGENT = "effgga/1.0 (demandes RGPD personnelles)"
PAGES_CONTACT = ["/privacy", "/privacy-policy", "/politique-de-confidentialite",
                 "/confidentialite", "/mentions-legales", "/legal", "/contact", "/"]
MOTS_PRIORITAIRES = ("dpo", "privacy", "rgpd", "gdpr", "dataprotection", "data", "legal", "optout")
SECONDS_NIVEAUX = {"co", "com", "org", "net", "gov", "gouv", "ac", "edu", "ne", "or"}
SUFFIXES_DEUX_LABELS = {"us.com", "uk.com", "eu.com", "uk.net", "us.org"}
RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", re.I)
# Sites où apparaître est normal ou qui ne relèvent pas d'une demande d'effacement.
IGNORES_PAR_DEFAUT = {"wikipedia.org", "wikidata.org", "youtube.com", "google.com",
                      "haveibeenpwned.com", "brave.com", "linkedin.com", "github.com",
                      "githubusercontent.com", "github.io", "gouv.fr", "data.gouv.fr"}


def http_get(url, entetes=None, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, **(entetes or {})})
    with urllib.request.urlopen(req, timeout=timeout) as rep:
        return rep.status, rep.read(2_000_000).decode("utf-8", errors="replace")


def normaliser(texte):
    sans_accents = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sans_accents.lower())


def texte_page(source_html):
    source_html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", source_html)
    return html.unescape(re.sub(r"<[^>]+>", " ", source_html))


def domaine(url_ou_email):
    hote = url_ou_email.split("@")[-1] if "@" in url_ou_email and "://" not in url_ou_email \
        else urllib.parse.urlparse(url_ou_email).hostname or ""
    parties = hote.lower().removeprefix("www.").split(".")
    if len(parties) < 2:
        return hote
    # Suffixes publics à deux niveaux (ancestry.co.uk, exemple.us.com) : on garde trois labels.
    deux_niveaux = (parties[-2] in SECONDS_NIVEAUX and len(parties[-1]) == 2) \
        or ".".join(parties[-2:]) in SUFFIXES_DEUX_LABELS
    n = 3 if deux_niveaux and len(parties) >= 3 else 2
    return ".".join(parties[-n:])


def page_me_cite(texte, identite):
    """Vrai si la page contient prénom + nom, ou l'email, ou le téléphone."""
    t = normaliser(texte)
    nom, prenom = normaliser(identite["nom"]), normaliser(identite["prenom"])
    if nom in t and prenom in t:
        return True
    if identite.get("email") and identite["email"].lower() in t:
        return True
    tel = re.sub(r"\D", "", identite.get("telephone") or "")
    return len(tel) >= 9 and tel[-9:] in re.sub(r"\D", "", t)


def requetes(identite):
    nom_complet = f'"{identite["prenom"]} {identite["nom"]}"'
    qs = [nom_complet]
    if identite.get("ville"):
        qs.append(f'{nom_complet} {identite["ville"]}')
    if identite.get("email"):
        qs.append(f'"{identite["email"]}"')
    if identite.get("telephone"):
        qs.append(f'"{identite["telephone"]}"')
    for autre in identite.get("autres_noms") or []:
        qs.append(f'"{autre}"')
    return qs


def recherche_brave(cle, requete, nombre=20):
    url = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode(
        {"q": requete, "count": nombre})
    _, corps = http_get(url, {"X-Subscription-Token": cle, "Accept": "application/json"})
    return [r["url"] for r in json.loads(corps).get("web", {}).get("results", [])]


def fuites_hibp(cle, email):
    url = ("https://haveibeenpwned.com/api/v3/breachedaccount/"
           + urllib.parse.quote(email) + "?truncateResponse=false")
    try:
        _, corps = http_get(url, {"hibp-api-key": cle})
    except urllib.error.HTTPError as err:
        if err.code == 404:  # aucune fuite connue
            return []
        raise
    return [{"nom": b["Name"], "domaine": b.get("Domain") or "", "date": b.get("BreachDate"),
             "donnees": b.get("DataClasses", [])} for b in json.loads(corps)]


def trouver_contact(dom):
    """Cherche une adresse email RGPD sur les pages légales du site."""
    trouves = []
    for chemin in PAGES_CONTACT:
        try:
            _, corps = http_get(f"https://{dom}{chemin}", timeout=10)
        except (urllib.error.URLError, TimeoutError, ValueError):
            continue
        for e in RE_EMAIL.findall(corps):
            e = e.lower()
            if e not in trouves and not e.endswith((".png", ".jpg", ".svg", ".webp")):
                trouves.append(e)
        if any(any(m in e for m in MOTS_PRIORITAIRES) for e in trouves):
            break
    # Seules les adresses du domaine du site sont retenues : une adresse tierce
    # trouvée sur la page enverrait vos données à quelqu'un d'autre.
    trouves = [e for e in trouves if domaine(e) == dom]
    trouves.sort(key=lambda e: not any(m in e for m in MOTS_PRIORITAIRES))
    return trouves[0] if trouves else None


def detecter(identite, cles, deja_connus, journal=print):
    """Renvoie {domaine: {"urls": [...], "source": ..., "email": ...}}."""
    ignores = IGNORES_PAR_DEFAUT | set(identite.get("conserver_domaines") or []) | deja_connus
    candidats = {}

    if cles.get("brave"):
        urls = []
        for q in requetes(identite):
            journal(f"Recherche : {q}")
            try:
                urls += recherche_brave(cles["brave"], q)
            except urllib.error.HTTPError as err:
                journal(f"  erreur Brave {err.code}")
            time.sleep(1.1)  # limite de l'offre gratuite : 1 requête par seconde
        for url in dict.fromkeys(urls):
            dom = domaine(url)
            if dom in ignores:
                continue
            try:
                _, corps = http_get(url, timeout=10)
            except (urllib.error.URLError, TimeoutError, ValueError):
                continue
            if page_me_cite(texte_page(corps), identite):
                candidats.setdefault(dom, {"urls": [], "source": "web"})["urls"].append(url)
                journal(f"  trouvé : {url}")
    else:
        journal("BRAVE_API_KEY absente : recherche web ignorée.")

    if cles.get("hibp") and identite.get("email"):
        journal("Recherche de fuites (Have I Been Pwned)...")
        for f in fuites_hibp(cles["hibp"], identite["email"]):
            dom = domaine(f["domaine"]) if f["domaine"] else ""
            if not dom or dom in ignores:
                journal(f"  fuite {f['nom']} ({f['date']}) : pas de domaine actif, changez vos mots de passe.")
                continue
            candidats.setdefault(dom, {"urls": [], "source": "fuite"})["fuite"] = f
            journal(f"  fuite : {f['nom']} ({f['date']}) : {', '.join(f['donnees'])}")
    else:
        journal("HIBP_API_KEY absente : recherche de fuites ignorée.")

    for dom, c in candidats.items():
        c["email"] = trouver_contact(dom)
    return candidats


def encore_en_ligne(url, identite):
    """Vrai si la page existe encore et vous cite toujours."""
    try:
        _, corps = http_get(url, timeout=10)
    except urllib.error.HTTPError as err:
        return err.code not in (404, 410)
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None  # injoignable : on ne conclut pas
    return page_me_cite(texte_page(corps), identite)
