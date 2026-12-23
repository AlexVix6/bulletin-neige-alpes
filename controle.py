#!/usr/bin/env python3
"""Controle de la page AVANT publication. Usage : python3 controle.py page.md   (lit etat.json, cles.env)
Sort 1 si une erreur BLOQUANTE subsiste : corriger puis relancer. Ne remplace pas la relecture."""
import json, os, re, sys
MOTS = {"1": "faible", "2": "limité", "3": "marqué", "4": "fort", "5": "très fort"}
def controler(page, etat, secrets=()):
    E, W = [], []; tete = page[:6000]
    if etat["manque"] and "bulletin partiel" not in page[:900].lower(): E.append("bandeau « Bulletin partiel » absent en tete, il manque : " + ", ".join(etat["manque"]))
    if not etat["manque"] and "bulletin partiel" in page.lower(): W.append("bandeau « Bulletin partiel » alors que tout est disponible")
    for m in ("Aravis", "Mont-Blanc"):
        b = etat["bera"].get(m); i = tete.upper().find(m.upper() + " ·"); bl = tete[i:i + 1800].split("</callout>")[0] if i >= 0 else ""
        if not bl: E.append(f"{m} : encadre danger « {m.upper()} · niveau » absent du haut de page"); continue
        if not b:
            if re.search(r"\b[1-5] – ", bl): E.append(f"{m} : niveau affiche alors que le bulletin officiel n'a pas ete lu")
            continue
        niv = [n for n in (b["r1"], b["r2"]) if n]
        for n in niv:
            if f"{n} – {MOTS.get(n)}" not in bl: E.append(f"{m} : niveau officiel « {n} – {MOTS.get(n)} » absent de l'encadre")
        premier = re.findall(r"([1-5]) – (?:faible|limité|marqué|fort|très fort)", bl.split("Demain")[0])
        if set(premier) - set(niv): E.append(f"{m} : niveau affiche {set(premier) - set(niv)} different du bulletin officiel {niv}")
        if b["r2"] and b["alt"] and b["alt"] not in bl: E.append(f"{m} : limite d'altitude {b['alt']} m absente de l'encadre")
        if "La décision se prend sur place" not in bl and "la décision se prend sur place" not in bl: E.append(f"{m} : repere de conduite absent ou modifie")
    m = re.search(r"prochaines éclaircies(.*?)</callout>", page, re.S)
    if m and re.search(r"\b(ski|sorties?|créneau|rando|danger|risque)\b", m.group(1), re.I): E.append("encadre meteo : il parle de ski, de sortie ou de risque")
    for x in secrets:
        if len(x) > 8 and x in page: E.append("CLE API dans la page")
    if re.search(r"api\.open-meteo|public-api\.meteofrance|apikey|connecteur|quota", page, re.I): E.append("nom technique (API, connecteur, quota) dans la page")
    if re.search(r"en conditions? probable|probablement (formé|en conditions)|🟢 (glace|probablement)", page): E.append("cascade : statut « forme » ou pastille verte interdit")
    if re.search(r"Meilleur créneau|[Rr]epère de Munter en risque", page): E.append("ancienne formule (Meilleur creneau, ligne Munter)")
    for l in re.findall(r"<tr[^>]*>.*?</tr>", page, re.S):
        if l.count("n.d.") >= 4: W.append("ligne de tableau presque vide (n.d.) : la retirer"); break
    if "24 h" in page and "Mesures des stations" in " ".join(etat["manque"]): W.append("« 24 h » present alors que les mesures de station manquent")
    return E, W
if __name__ == "__main__":
    sec = [l.split("=", 1)[1].strip() for l in open("cles.env") if "=" in l] if os.path.exists("cles.env") else []
    E, W = controler(open(sys.argv[1], encoding="utf-8").read(), json.load(open("etat.json")), sec)
    for x in E: print("BLOQUANT :", x)
    for x in W: print("a relire :", x)
    print("CONTROLE OK" if not E else f"{len(E)} erreur(s) bloquante(s)"); sys.exit(1 if E else 0)
