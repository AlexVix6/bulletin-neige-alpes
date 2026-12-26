#!/usr/bin/env python3
"""Bulletin neige Alpes : bulletin avalanche officiel, mesures des stations, modeles, Meteoblue.
Usage : python3 om.py (et secours si besoin), puis python3 bulletin_data.py > donnees.md
Chaque bloc est independant : un bloc en panne ecrit n.d. et les autres continuent. Derniere section : ETAT DES BLOCS."""
import json, os, time, urllib.request, urllib.parse, datetime as dt
import xml.etree.ElementTree as ET
os.environ["TZ"] = "Europe/Paris"; time.tzset()
import om
from points import MASSIFS
from correctifs import (fenetre, variation_neige, hauteur_modele, garde_peu_de_neige, vent_altitude, neige_fourchette, kmh, bloc)
ETAT, BERAH, BERAJ = {}, {}, {}      # etat des blocs ; enneigement observe {massif: {alt: cm}} ; niveaux (pour controle.py)
for _l in (open("cles.env").read().splitlines() if os.path.exists("cles.env") else []):
    if "=" in _l and not _l.strip().startswith("#"):
        _k, _v = _l.split("=", 1); os.environ.setdefault(_k.strip(), _v.strip().strip('"'))

def days(hourly_time, values):
    out = {}
    for t, v in zip(hourly_time, values):
        if v is not None:
            out.setdefault(t[:10], []).append(v)
    return out

def f(x, n=0):
    return "n.d." if x is None else (f"{x:.{n}f}" if n else f"{round(x):d}")

today = dt.date.today()
J = [(today + dt.timedelta(days=i)).isoformat() for i in range(0, 11)]
JOURS = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]
lab = lambda iso: JOURS[dt.date.fromisoformat(iso).weekday()] + " " + iso[8:10]

BRA_KEY = os.environ.get("MF_APIKEY", "")
BRA_IDS = [("Aravis", 2), ("Mont-Blanc", 3), ("Chablais", 1), ("Bauges", 4), ("Beaufortain", 5), ("Haute-Tarentaise", 6), ("Vanoise", 10),
           ("Maurienne", 9), ("Haute-Maurienne", 11), ("Belledonne", 8), ("Oisans", 15), ("Pelvoux", 16)]
ORI = [("N", "N"), ("NE", "NE"), ("E", "E"), ("SE", "SE"), ("S", "S"), ("SW", "SO"), ("W", "O"), ("NW", "NO")]
NIVM = {"1": "1 faible", "2": "2 limite", "3": "3 marque", "4": "4 fort", "5": "5 tres fort"}
SATM = {"1": "neige fraiche", "2": "neige ventee", "3": "sous-couche fragile persistante", "4": "neige humide", "5": "avalanche de fond"}
def tx(x, p):
    e = x.find(p)
    return " ".join((e.text or "").split()) if e is not None and e.text else ""
def b_bera():
    if not BRA_KEY: print("ATTENTION : MF_APIKEY absente (page Notion de config non lue) : BERA, observations et historique Meteo-France indisponibles.\n")
    print("## BERA officiel Meteo-France (API DonneesPubliquesBRA, XML)")
    print("Rose des pentes = orientations ou le risque s'applique (noires sur la rose officielle). Neige fraiche : dates avant la date du bulletin = observe ou analyse Meteo-France ; ensuite = prevision.\n")
    if not BRA_KEY: raise RuntimeError("MF_APIKEY absente")
    for nom, idm in BRA_IDS:
        rq = urllib.request.Request(f"https://public-api.meteofrance.fr/public/DPBRA/v1/massif/BRA?id-massif={idm}&format=xml", headers={"apikey": BRA_KEY})
        x, err = None, "reponse vide"
        for k in range(3):
            try:
                with urllib.request.urlopen(rq, timeout=40) as r:
                    x = ET.fromstring(r.read()); break
            except Exception as e:
                err = e; time.sleep(4 * (k + 1))
        if x is None:
            BERAJ[nom] = None; print(f"### {nom} : ECHEC API BERA ({str(err)[:80]})\n"); continue
        c = x.find("CARTOUCHERISQUE")
        if c is None:
            print(f"### {nom} : pas de BERA ({(x.text or '').split(chr(10))[0].strip()[:150]})\n"); continue
        rk, pe, sa = c.find("RISQUE"), c.find("PENTE"), x.find("STABILITE/SitAvalTyp")
        if rk is None:
            print(f"### {nom} : bulletin lu mais sans niveau de risque : n.d.\n"); continue
        BERAJ[nom] = {"date": x.get("DATEBULLETIN", "")[:16], "validite": x.get("DATEVALIDITE", "")[:16], "r1": rk.get("RISQUE1"), "r2": rk.get("RISQUE2") or "", "alt": rk.get("ALTITUDE") or "", "j2": rk.get("RISQUEMAXIJ2") or "", "e1": rk.get("EVOLURISQUE1") or "", "e2": rk.get("EVOLURISQUE2") or ""}
        hs = {}
        for nv in x.findall("ENNEIGEMENT/NIVEAU"):
            try: hs[int(nv.get("ALTI"))] = max(float(nv.get("N") or 0), float(nv.get("S") or 0))
            except (TypeError, ValueError): pass
        if hs: BERAH[{"Bauges": "Bornes-Bauges", "Oisans": "Ecrins"}.get(nom, nom)] = hs
        if rk.get("RISQUE2"):
            niv = f"{NIVM.get(rk.get('RISQUE1'), rk.get('RISQUE1'))} sous {rk.get('ALTITUDE')} m, {NIVM.get(rk.get('RISQUE2'), rk.get('RISQUE2'))} au-dessus"
        else:
            niv = NIVM.get(rk.get("RISQUE1"), rk.get("RISQUE1"))
        evo = " ; ".join(f"{NIVM.get(rk.get(k), rk.get(k))} dans la journee {rk.get(z) or '(toutes altitudes)'}" for k, z in (("EVOLURISQUE1", "LOC1"), ("EVOLURISQUE2", "LOC2")) if rk.get(k))
        com = f" ; texte officiel : « {rk.get('COMMENTAIRE')} »" if rk.get("COMMENTAIRE") else ""
        rose = [fr for k, fr in ORI if pe is not None and pe.get(k) == "true"]
        rose = "toutes orientations" if len(rose) == 8 else (", ".join(rose) if rose else "aucune indiquee")
        if pe is not None and pe.get("COMMENTAIRE"): rose += f" ({pe.get('COMMENTAIRE')})"
        sat = ", ".join(f"{SATM.get(v, '?')} (code {v})" for v in ((sa.get("SAT1"), sa.get("SAT2")) if sa is not None else ()) if v)
        print(f"### {nom} : bulletin du {x.get('DATEBULLETIN', '')[:16]}, valable jusqu'au {x.get('DATEVALIDITE', '')[:16]}")
        print(f"- Risque : {niv}{' ; evolution : ' + evo if evo else ''}{com} ; max demain {NIVM.get(rk.get('RISQUEMAXIJ2'), rk.get('RISQUEMAXIJ2'))} ({tx(c, 'CommentaireRisqueJ2')})")
        print(f"- Rose des pentes : {rose}")
        print(f"- Situation avalancheuse typique : {sat or 'n.d.'} ; {tx(x, 'STABILITE/TITRE')}")
        if nom in ("Aravis", "Mont-Blanc", "Beaufortain"):
            print(f"- Resume : {tx(c, 'RESUME')}")
            print(f"- Stabilite : {tx(x, 'STABILITE/TEXTESANSTITRE')}")
            print(f"- Qualite de la neige : {tx(x, 'QUALITE/TEXTE')}")
            en = x.find("ENNEIGEMENT")
            if en is not None:
                print(f"- Enneigement observe ({en.get('DATE', '')[:10]}) : limite N {en.get('LimiteNord')} m, S {en.get('LimiteSud')} m ; " + " ; ".join(f"{n.get('ALTI')} m : N {n.get('N')} cm / S {n.get('S')} cm" for n in en.findall("NIVEAU")))
            nf = x.find("NEIGEFRAICHE")
            if nf is not None:
                print(f"- Neige fraiche a {nf.get('ALTITUDESS')} m (cm, min-max ; pluie mm) : " + " ; ".join(f"{n.get('DATE', '')[5:10]} {n.get('SS24Min')}-{n.get('SS24Max')} cm ({n.get('RR24')} mm)" for n in nf.findall("NEIGE24H")))
        print()

MF = "https://public-api.meteofrance.fr/public/"
def mf(path, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(MF + path, headers={"apikey": BRA_KEY}), timeout=40) as r:
                if r.status < 300: return r.read().decode("utf-8", "replace")
        except Exception as e:
            err = e
        time.sleep(4 * (k + 1))
    return None
DIRS = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"]
card = lambda d: "" if d is None else DIRS[int((float(d) + 22.5) // 45) % 8]
STA = [("Mont-Blanc", "74056421", "Couvercle (nivose)", 2758), ("Mont-Blanc", "74056405", "Aiguilles Rouges (nivose)", 2365),
       ("Mont-Blanc", "74056006", "Aiguille du Midi", 3845), ("Mont-Blanc", "74056005", "Le Tour", 1500),
       ("Aravis", "74136005", "Le Grand-Bornand", 1430), ("Aravis", "74236002", "Mont d'Arbois", 1833),
       ("Beaufortain", "73093001", "Grande Parei (nivose)", 2260), ("Beaufortain", "73132003", "Col des Saisies", 1614),
       ("Vanoise", "73071403", "Bellecote (nivose)", 2992), ("Vanoise", "73296406", "Le Chevril (nivose)", 2559),
       ("Maurienne", "73040402", "Bonneval (nivose)", 2741)]
OBS = {}
def b_obs():
    print("## Observations Meteo-France (stations, MESURES, vraie fenetre de 24 h)")
    print("Neige au sol mesuree (cm) et variation sur 24 h ; vent en km/h avec direction d'ou il vient ; pluie = precipitations 24 h (mm, pluviometre ; souvent sous-estimees en neige).\n")
    print("| Massif | Station (alt.) | Heure (UTC) | T actuelle / min / max (C) | Neige au sol (cm) / variation 24 h | Fenetre reelle (h) | Vent actuel | Rafale max 24 h | Precip. 24 h (mm) |")
    print("|---|---|---|---|---|---|---|---|---|")
    OBS.clear()
    for dep in ("74", "73"):
        t = mf(f"DPPaquetObs/v2/paquet/horaire?id-departement={dep}&format=json") if BRA_KEY else None
        lot = json.loads(t) if t else []
        for r in (lot if isinstance(lot, list) else []): OBS.setdefault(r["geo_id_insee"], []).append(r)
    for m, sid, nom, alt in STA:
        tout = OBS.get(sid, [])
        rows, duree = fenetre(tout)
        if not rows:
            print(f"| {m} | {nom} ({alt} m) | n.d. | | | | | | |"); continue
        var = variation_neige(tout)
        T = [r["t"] - 273.15 for r in rows if r.get("t") is not None]; S = [r["sss"] for r in rows if r.get("sss") is not None]
        G = [(r["raf"], r.get("ddraf") or r.get("dd")) for r in rows if r.get("raf") is not None]; L = rows[-1]
        g = max(G, key=lambda x: x[0]) if G else None; rr = sum(r["rr1"] for r in (rows[1:] if duree >= 24 else rows) if r.get("rr1") is not None) if any(r.get("rr1") is not None for r in rows) else None
        sn = f"{f(S[-1] * 100)} / {f'{var:+d}' if var is not None else 'n.d.'}" if S else "n.d."
        w = f"{f(L['ff'] * 3.6)} km/h {card(L.get('dd'))}" if L.get("ff") is not None else "n.d."
        print(f"| {m} | {nom} ({alt} m) | {L['validity_time'][5:16]} | {f(T[-1], 1) if T else 'n.d.'} / {f(min(T), 1) if T else ''} / {f(max(T), 1) if T else ''} | {sn} | {duree:.0f} | {w} | {f(g[0] * 3.6) + ' km/h ' + card(g[1]) if g else 'n.d.'} | {f(rr, 1) if rr is not None else 'n.d.'} |")
    print()
    if not OBS: raise RuntimeError("aucune mesure de station")

HIST = [("Aravis", ("74136005", "Grand-Bornand 1430 m"), ("74236002", "Mont d'Arbois 1833 m")),
        ("Mont-Blanc", ("74056421", "Couvercle 2758 m"), ("74056405", "Aig. Rouges 2365 m"), ("74056006", "Aig. du Midi 3845 m"), ("74056005", "Le Tour 1500 m")),
        ("Beaufortain", ("73093001", "Grande Parei 2260 m"), ("73132003", "Saisies 1614 m")),
        ("Vanoise", ("73071403", "Bellecote 2992 m"), ("73296406", "Chevril 2559 m"), ("73040402", "Bonneval 2741 m"))]
H10 = [(today - dt.timedelta(days=k)).isoformat() for k in range(10, 0, -1)]
CLIM = {}
def b_clim():
    CLIM.clear()
    for _, *sts in HIST:
        for sid, _n in sts:
            rep = mf(f"DPClim/v1/commande-station/quotidienne?id-station={sid}&date-deb-periode={H10[0]}T00:00:00Z&date-fin-periode={H10[-1]}T00:00:00Z") if BRA_KEY else None
            if not rep: continue
            try: cid = json.loads(rep)["elaboreProduitAvecDemandeResponse"]["return"]
            except (ValueError, KeyError, TypeError): continue
            for k in range(5):
                time.sleep(3)
                csvt = mf(f"DPClim/v1/commande/fichier?id-cmde={cid}", tries=1)
                if csvt and csvt.startswith("POSTE"):
                    L = csvt.strip().split("\n"); hd = L[0].split(";")
                    for l in L[1:]:
                        r = dict(zip(hd, l.split(";"))); d = r["DATE"]
                        CLIM[(sid, f"{d[:4]}-{d[4:6]}-{d[6:]}")] = {k2: float(v.replace(",", ".")) for k2, v in r.items() if k2 in ("RR", "TN", "TX", "FFM", "FXI", "DXI", "NEIGETOT06") and v.strip()}
                    break
    # J-1 n'est pas encore publie en quotidien : provisoire, depuis les mesures horaires (neige a 6 h UTC, T et rafale du jour)
    hier = H10[-1]
    for _, *sts in HIST:
        for sid, _n in sts:
            if (sid, hier) in CLIM: continue
            jour = [r for r in OBS.get(sid, []) if r["validity_time"][:10] == hier]
            if len(jour) < 20: continue
            v = {}
            T = [r["t"] - 273.15 for r in jour if r.get("t") is not None]; G = [r for r in jour if r.get("raf") is not None]
            W = [r["ff"] for r in jour if r.get("ff") is not None]; N = [r["sss"] for r in sorted(jour, key=lambda r: abs(int(r["validity_time"][11:13]) - 6)) if r.get("sss") is not None and abs(int(r["validity_time"][11:13]) - 6) <= 2]
            if T: v["TN"], v["TX"] = min(T), max(T)
            if G: g = max(G, key=lambda r: r["raf"]); v["FXI"], v["DXI"] = g["raf"], g.get("ddraf") or g.get("dd")
            if W: v["FFM"] = sum(W) / len(W)
            if N: v["NEIGETOT06"] = N[0] * 100
            if v: CLIM[(sid, hier)] = v
    if not CLIM: raise RuntimeError("aucune donnee quotidienne")

def cv(sid, iso, k): return CLIM.get((sid, iso), {}).get(k)
def hist(NIVO):
    print("## Les 10 derniers jours : un tableau par massif (DONNEES BRUTES : mesures des stations Meteo-France et analyse du modele Open-Meteo)")
    print("Mesure = station Meteo-France (quotidien valide jusqu'a avant-hier ; hier = provisoire, d'apres les mesures horaires). Modele = Open-Meteo a l'altitude indiquee (n.d. si indisponible). Neige au sol mesuree a 6 h UTC (7 h en hiver), entre parentheses la variation sur 24 h (une hausse ~ neige fraiche, sous-estimee par le tassement). Vent en km/h, direction d'ou il vient. Regel = estimation par regles. – = non mesure.\n")
    for n, *sts in HIST:
        al = [x for x in MASSIFS if x[0] == n][0][3]; hm, hh = (NIVO or {}).get((n, al[1])), (NIVO or {}).get((n, al[2]))
        rr = next((s for s in sts if any(cv(s[0], d, "RR") is not None for d in H10)), None)
        sn = [s for s in sts if any(cv(s[0], d, "NEIGETOT06") is not None for d in H10)]
        tw = next((s for s in sts if s not in ([rr] if rr else []) and any(cv(s[0], d, "FXI") is not None for d in H10)), sts[0])
        print(f"### {n}")
        print(f"| Jour | Precip. mesuree (mm, {rr[1] if rr else 'pas de pluviometre'}) | Modele {al[1]} m : pluie (mm) / neige (cm) | Modele {al[2]} m : neige (cm) | Neige au sol mesuree (cm) : {' / '.join(s[1] for s in sn) or 'pas de mesure'} | Tmin / Tmax mesurees ({tw[1]}) | Vent moyen / rafale max mesures ({tw[1]}) | Iso 0 max modele (m) | Regel nuit (estime, {al[1]} m) |")
        print("|---|---|---|---|---|---|---|---|---|")
        for i, d in enumerate(H10):
            def g(x, k, n0=0): v = cv(x[0], d, k); return "–" if v is None else f(v, n0) if n0 else f(v)
            sc = []
            for s in sn:
                v, v0 = cv(s[0], d, "NEIGETOT06"), cv(s[0], (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat(), "NEIGETOT06")
                sc.append("–" if v is None else f"{f(v)}" + (f" ({v - v0:+.0f})" if v0 is not None else ""))
            fx, dx, fm = cv(tw[0], d, "FXI"), cv(tw[0], d, "DXI"), cv(tw[0], d, "FFM")
            wind = f"{f(fm * 3.6) if fm is not None else '–'} / {f(fx * 3.6) + ' ' + card(dx) if fx is not None else '–'}"
            if hm:
                fl = hsel(hm, "freezing_level_height", d + "T00:00", d + "T24:00"); rg = regel(night(hm, d)).split(" (")[0]
                mod = f"{f(pluie(hm, d))} / {f(dsum(hm, 'snowfall', d))}"; iso0 = f(max(fl)) if fl else "n.d."
            else: mod, iso0, rg = "n.d.", "n.d.", "n.d."
            print(f"| {lab(d)} | {g(rr, 'RR', 1) if rr else '–'} | {mod} | {f(dsum(hh, 'snowfall', d)) if hh else 'n.d.'} | {' / '.join(sc) or '–'} | {g(tw, 'TN', 1)} / {g(tw, 'TX', 1)} | {wind} | {iso0} | {rg} |")
        print()

data, NIVO = {}, {}
def b_om_massifs():
    data.update(zip([(n, a) for n, _, _, al in MASSIFS for a in al], om.lire("massifs")))
def b_om_nivo():
    NIVO.update(zip([(n, a) for n, _, _, al in MASSIFS for a in al[1:]], (r["hourly"] for r in om.lire("nivo"))))
def besoin(*noms):
    for nom, d in noms:
        if not d: raise om.Manque(f"Open-Meteo « {nom} » non disponible")

def neige(h, iso):
    """(bas, haut) en cm : la conversion d'Open-Meteo (0,7 cm par mm d'eau) est remplacee par une densite selon la temperature, heure par heure."""
    lo = hi = 0.0
    for t, sf, T in zip(h["time"], h["snowfall"], h["temperature_2m"]):
        if iso + "T00:00" <= t < iso + "T24:00" and sf:
            x, y = neige_fourchette(sf, T); lo += x; hi += y
    return lo, hi
def vent(h, a, iso):
    """Vent max du jour utile au transport : max(vent 10 m, vent du niveau de pression voisin de l'altitude)."""
    s, e = iso + "T00:00", iso + "T24:00"; g = lambda v: max(hsel(h, v, s, e) or [0])
    return vent_altitude(a, g("wind_speed_10m"), g("wind_speed_800hPa"), g("wind_speed_700hPa"), g("wind_speed_650hPa"))
def sol_bera(n, a):
    h = BERAH.get(n)
    return h[min(h, key=lambda z: abs(z - a))] if h and min(abs(z - a) for z in h) <= 600 else None

def hsel(h, var, s, e):
    return [v for t, v in zip(h["time"], h[var]) if s <= t < e and v is not None]
def dsum(h, var, iso):
    return sum(hsel(h, var, iso + "T00:00", iso + "T24:00"))
def dshift(iso, k):
    return (dt.date.fromisoformat(iso) - dt.timedelta(days=k)).isoformat()
def night(h, iso):
    s, e = dshift(iso, 1) + "T20:00", iso + "T08:00"
    T, C, W = hsel(h, "temperature_2m", s, e), hsel(h, "cloud_cover", s, e), hsel(h, "wind_speed_10m", s, e)
    if not T: return None
    return {"tmin": min(T), "cloud": sum(C) / len(C) if C else 100, "wind": sum(W) / len(W) if W else 99}
def regel(nt):
    if nt is None: return "n.d."
    clair, calme = nt["cloud"] < 30, nt["wind"] < 15
    if nt["tmin"] <= -2 and clair and calme: return "bon regel (nuit claire et calme)"
    if nt["tmin"] <= -2: return "regel partiel (nuages et/ou vent limitent le refroidissement de la neige)"
    if nt["tmin"] < 2 and clair and calme: return "regel de surface probable par rayonnement, malgre un air proche de 0 C"
    if nt["tmin"] < 0: return "regel faible"
    return "pas de regel"
def transport(w, frais):
    if w < (15 if frais else 30): return None
    if w < 40: return "transport modere : plaques sous le vent pres des cretes et des cols"
    if w < 70: return "transport fort : plaques aussi LOIN des cretes (ruptures de pente, combes), cretes decapees"
    return "vent tempetueux : neige en suspension en partie sublimee, accumulations loin des cretes, cretes decapees"
def surface_fragile(h):
    nb = 0
    for k in range(0, 7):
        iso = dshift(J[0], k); nt = night(h, iso)
        if nt and nt["tmin"] <= -5 and nt["cloud"] < 30 and nt["wind"] < 10 and dsum(h, "snowfall", iso) < 2: nb += 1
    return nb
def pluie(h, iso):
    s, e = iso + "T00:00", iso + "T24:00"
    return sum(r for t, r, T in zip(h["time"], h["rain"], h["temperature_2m"]) if s <= t < e and r and T is not None and T > 0.5)
def problemes(n, a, iso):
    h = NIVO[(n, a)]
    s24 = neige(h, iso)[1]; sprev = neige(h, dshift(iso, 1))[1] + neige(h, dshift(iso, 2))[1]      # haut de la fourchette
    s3prev = sprev + neige(h, dshift(iso, 3))[1]; s72 = s24 + sprev
    rain, rprev = pluie(h, iso), pluie(h, dshift(iso, 1)) + pluie(h, dshift(iso, 2))
    T = hsel(h, "temperature_2m", iso + "T00:00", iso + "T24:00")
    C = hsel(h, "cloud_cover", iso + "T09:00", iso + "T17:00"); depth = hauteur_modele(hsel(h, "snow_depth", iso + "T00:00", iso + "T24:00"))
    if not T: return [], []
    tmax, tmin, wmax, cday = max(T), min(T), vent(h, a, iso), (sum(C) / len(C) if C else 50)
    nt = night(h, iso); out, tags = [], []
    peu = garde_peu_de_neige(depth, s24, sol_bera(n, a))
    if peu: return [peu], []
    mince = depth is not None and depth < 10 and not (sol_bera(n, a) or 0) >= 10
    if s24 >= 100: out.append(f"jusqu'a {f(s24)} cm en 24 h : cumul associe a une activite avalancheuse naturelle maximale (grosses avalanches de poudre)"); tags.append("neige fraiche")
    elif s24 >= 50: out.append(f"jusqu'a {f(s24)} cm en 24 h : grosses avalanches de poudre spontanees possibles"); tags.append("neige fraiche")
    elif s24 >= 30: out.append(f"jusqu'a {f(s24)} cm en 24 h : avalanches de poudre spontanees pouvant atteindre les pentes de moins de 30 degres"); tags.append("neige fraiche")
    elif s72 >= 20: out.append(f"jusqu'a {f(s72)} cm en 72 h : purges et premieres avalanches de poudre dans les pentes les plus raides ; neige recente fragile"); tags.append("neige fraiche")
    if s24 >= 10:
        Ts = [t for t, sf in zip(hsel(h, "temperature_2m", iso + "T00:00", iso + "T24:00"), hsel(h, "snowfall", iso + "T00:00", iso + "T24:00")) if sf and sf > 0.1]
        if Ts and sum(Ts) / len(Ts) > -1:
            out.append("neige fraiche humide (lourde) : petites plaques de fond possibles sur sols herbeux ou dalles peu enneiges ; se stabilise vite ensuite"); tags.append("neige humide")
    frais = s72 >= 5
    tr = transport(wmax, frais)
    if tr and (frais or (tmax < 0 and rain == 0 and rprev == 0)):
        out.append(f"neige ventee (vent max en altitude {f(wmax)} km/h) : {tr}" + ("" if frais else " (seulement si la surface est encore poudreuse ou en vieille poudre)")); tags.append("neige ventee")
    if sprev >= 20 and s24 < 2 and cday < 40:
        out.append(f"premier jour de beau apres une chute allant jusqu'a {f(sprev)} cm : situation la plus accidentogene (plaques friables sous un aspect poudreux) ; purges et coulees au soleil sous les barres rocheuses"); tags.append("1er beau")
    elif s3prev >= 15 and s24 < 5 and wmax < 15 and tmax < 0:
        out.append("poudreuse recente qui peut prendre de la cohesion avec le temps : plaques friables (plaque poudreuse) possibles, surtout versants ombrages et secteurs abrites du vent"); tags.append("plaque poudreuse")
    if rain > 1:
        if s72 >= 10:
            out.append(f"pluie ({f(rain)} mm) sur neige fraiche : instabilite tres forte et rapide, coulees et avalanches humides meme en terrain peu raide ; le risque continue apres la pluie (l'eau percole) jusqu'au regel")
        else:
            out.append(f"pluie ({f(rain)} mm) sur neige ancienne : la neige s'humidifie et se tasse ; avalanches humides si la pluie dure ; stabilisation par le regel (croute)")
        tags.append("neige humide")
    elif tmin > 0 and not mince:
        out.append("pas de regel, douceur : humidification progressive ; coulees et avalanches de fonte aux heures chaudes, pentes raides ensoleillees et pied des barres rocheuses"); tags.append("neige humide")
    elif tmax > 2 and cday > 80 and nt and nt["cloud"] > 80:
        out.append("redoux nuageux : la neige se rechauffe meme a l'ombre (les nuages rayonnent) ; regel faible"); tags.append("neige humide")
    if rprev >= 2 and s24 >= 10:
        out.append("neige tombant apres de la pluie : si la surface a regele avant la neige, couche fragile au contact croute / neige fraiche (plaque friable possible)"); tags.append("pluie puis neige")
    return out, tags

def b_tableaux():
    besoin(("massifs", data))
    print(f"# Donnees Open-Meteo du {today.isoformat()} (heure de Paris ; modeles, pas des observations)\n")
    print("Neige fraiche en cm par jour ; iso 0 = min-max de l'isotherme 0 C (m) ; rafales = max a l'altitude haute (km/h) ;")
    print("ATTENTION : les cm par jour sont la valeur brute d'Open-Meteo (0,7 cm par mm d'eau, neige dense) ; la ligne Fourchette corrige selon la temperature (neige froide = plus legere, donc plus epaisse).")
    print("sol = hauteur de neige MODELISEE aujourd'hui (cm, indicative : un modele, pas une mesure).\n")
    for n, la, lo, al in MASSIFS:
        print(f"## {n}")
        print("| Jour | " + " | ".join(f"Neige {a} m" for a in al) + f" | Pluie {al[1]} m (mm) | Iso 0 (m) | Rafales {al[2]} m (direction dominante) | Tmin/Tmax {al[1]} m |")
        print("|---" * (len(al) + 5) + "|")
        tot = {a: [0, 0] for a in al}
        for iso in J[1:11]:
            row, idx = [], None
            for a in al:
                d = data[(n, a)]["daily"]; i = d["time"].index(iso)
                s = d["snowfall_sum"][i] or 0
                tot[a][0 if iso in J[1:7] else 1] += s
                row.append(f(s))
                idx = i
            mid = data[(n, al[1])]; top = data[(n, al[2])]
            fl = days(mid["hourly"]["time"], mid["hourly"]["freezing_level_height"]).get(iso, [])
            dm = mid["daily"]; i = dm["time"].index(iso)
            if iso in J[1:7]:
                print(f"| {lab(iso)} | " + " | ".join(row) + f" | {f(dm['rain_sum'][i])} | {f(min(fl)) if fl else 'n.d.'}-{f(max(fl)) if fl else 'n.d.'} | {f(top['daily']['wind_gusts_10m_max'][i])} {card(top['daily']['wind_direction_10m_dominant'][i])} | {f(dm['temperature_2m_min'][i],1)}/{f(dm['temperature_2m_max'][i],1)} |")
        print("| **Total J+1-J+6** | " + " | ".join(f"**{f(tot[a][0])}**" for a in al) + " | | | | |")
        fo = {a: [sum(z) for z in zip(*(neige(NIVO[(n, a)], k) for k in J[1:7]))] for a in al[1:] if (n, a) in NIVO}
        print("| Fourchette J+1-J+6 selon la densite | " + " | ".join(f"{f(fo[a][0])}-{f(fo[a][1])}" if a in fo else "n.d." for a in al) + " | | | | |")
        print("| Tendance J+7-J+10 | " + " | ".join(f(tot[a][1]) for a in al) + " | | | | |")
        sol = []
        for a in al:
            sd = days(data[(n, a)]["hourly"]["time"], data[(n, a)]["hourly"]["snow_depth"]).get(J[0], [])
            sol.append(f"{a} m : {f(max(sd) * 100) if sd else 'n.d.'} cm")
        print("\nNeige au sol modelisee aujourd'hui : " + " ; ".join(sol))

        print("\nQualite de neige probable (estimation par regles, a confirmer sur le terrain) :")
        for a in al[1:]:
            d = data[(n, a)]["daily"]; hs = days(data[(n, a)]["hourly"]["time"], data[(n, a)]["hourly"]["snow_depth"])
            for iso in J[1:4]:
                i = d["time"].index(iso)
                depth = hauteur_modele(hs.get(iso, [])); bs = sol_bera(n, a)
                new48 = sum((d["snowfall_sum"][k] or 0) for k in (i - 1, i))
                rain = d["rain_sum"][i] or 0
                tmin, tmax = d["temperature_2m_min"][i], d["temperature_2m_max"][i]
                gust = d["wind_gusts_10m_max"][i] or 0
                sun = (d["sunshine_duration"][i] or 0) / 3600
                h = NIVO.get((n, a)); nt = night(h, iso) if h else None; rg = regel(nt)
                wmoy = vent(h, a, iso) if h else gust / 1.6
                if h: new48 = neige(h, iso)[1] + neige(h, dshift(iso, 1))[1]
                if (bs if bs is not None else 99 if depth is None else depth) < 10 and new48 < 5:
                    q = "peu ou pas de neige au sol" + ("" if bs is not None else " selon le modele, a verifier")
                elif rain > 1:
                    q = "pluie sur la neige : neige mouillee et tassee (la pluie humidifie et tasse plus qu'elle ne fait fondre) ; croute de regel ensuite si la nuit gele"
                elif new48 >= 10 and wmoy >= 15:
                    q = f"jusqu'a {f(new48)} cm frais + vent en altitude {f(wmoy)} km/h : neige ventee ou cartonnee par endroits, plaques sous le vent ; poudreuse dans les secteurs abrites"
                elif new48 >= 10:
                    q = f"jusqu'a {f(new48)} cm frais, peu de vent : poudreuse (N) ; humidifiee en journee au S si soleil (neige qui botte si redoux)"
                elif rg.startswith(("bon regel", "regel de surface")) and tmax > 1 and sun > 3:
                    q = f"{rg} + soleil : croute portante le matin, puis neige de printemps sur S/E quand la surface ramollit (descendre au bon moment, pentes basses d'abord) ; N dur"
                elif tmin < -1 and tmax > 1 and sun > 3:
                    q = f"{rg} + soleil : croute plus fine, ramollit vite ; S/E pourrie plus tot dans la journee"
                elif tmax < -2:
                    q = "froid sec : N neige froide qui vieillit (vieille poudreuse si nuits claires) ; S croute de soleil possible"
                elif tmin >= 0:
                    q = "pas de regel : neige humide, faible portance, surtout au S"
                else:
                    q = f"conditions mixtes ({rg})"
                print(f"- {a} m, {lab(iso)} : {q}")
        print()

def b_nivologie():
    besoin(("nivo", NIVO))
    print("## Lecture nivologique (problemes avalanche probables, estimation par regles a partir des modeles)")
    print("Regles inspirees de F. Cabot, Neige et avalanches (Glenat, Meteo-France / ANENA). Ne remplace pas le BERA : si le BERA dit autre chose, le BERA fait foi.\n")
    for n, la, lo, al in MASSIFS:
        detail = n in ("Aravis", "Mont-Blanc", "Beaufortain")
        print(f"### {n}")
        for a in al[1:]:
            h = NIVO[(n, a)]
            depth = max([z for z in (hauteur_modele(hsel(h, "snow_depth", J[0] + "T00:00", J[0] + "T24:00")), sol_bera(n, a)) if z is not None] or [99])
            nb = surface_fragile(h)
            fut = sum(neige(h, k)[1] for k in J[1:7])
            if detail:
                for iso in J[1:4]:
                    pb, tg = problemes(n, a, iso)
                    rg = "" if pb and pb[0].startswith("peu de neige") else f" ({regel(night(h, iso))})"
                    print(f"- {a} m, {lab(iso)}{rg} : " + (" ; ".join(pb) if pb else "aucune regle declenchee (ce n'est PAS un signe de stabilite : voir le bulletin officiel)"))
            else:
                tg = []
                for iso in J[1:4]:
                    tg += [f"{t} ({lab(iso)})" for t in problemes(n, a, iso)[1]]
                print(f"- {a} m : " + (", ".join(tg) if tg else "aucune regle declenchee J+1-J+3 (pas un signe de stabilite)"))
            if depth >= 10 and nb >= 3:
                msg = f"- {a} m : {nb} nuits claires, calmes et froides sur 7 sans chute : surface probablement transformee en vieille poudreuse (faces planes, voire gobelets) sur les versants froids : bonne glisse tant qu'elle reste en surface, future couche fragile"
                if depth < 50: msg += " ; manteau mince : gobelets possibles a la base (versants N)"
                if fut >= 10: msg += f" ; la neige annoncee ({f(fut)} cm J+1-J+6) la recouvrira : plaques potentiellement durables (jours a semaines) sur versants N, a verifier dans le BERA"
                print(msg)
        h = NIVO[(n, al[1])]; lims = []
        for iso in J[1:7]:
            fl = [z for z, r, s in zip(hsel(h, "freezing_level_height", iso + "T00:00", iso + "T24:00"), hsel(h, "rain", iso + "T00:00", iso + "T24:00"), hsel(h, "snowfall", iso + "T00:00", iso + "T24:00")) if (r or 0) + (s or 0) > 0.2]
            if len(fl) >= 2:
                fl.sort(); lims.append(f"{lab(iso)} ~{int(round((fl[len(fl) // 2] - 300) / 100.0) * 100)} m")
        if lims: print("- Limite pluie-neige estimee (iso 0 moins 300 m pendant les precipitations) : " + " ; ".join(lims))
        print()

def b_hist():
    if not CLIM: raise RuntimeError("aucune donnee quotidienne de station")
    hist(NIVO)

def b_verif():
    besoin(("massifs", data))
    print("## Verification (pour la base Historique)")
    for n, a in (("Aravis", 2000), ("Mont-Blanc", 3600)):
        d = data[(n, a)]["daily"]
        snow = dict(zip(d["time"], d["snowfall_sum"]))
        prev = sum((snow.get(k) or 0) for k in J[0:2])
        passe = " ; ".join(f"{lab(k)} {f(snow.get(k))}" for k in [(today - dt.timedelta(days=i)).isoformat() for i in (3, 2, 1)])
        print(f"- {n} {a} m : prevu 48 h (aujourd'hui + demain) = {f(prev)} cm (OM) ; neige des 3 derniers jours selon l'analyse du modele : {passe} cm")
    print()

MODELS = [("meteofrance_seamless", "Meteo-France"), ("ecmwf_ifs025", "ECMWF"), ("icon_seamless", "ICON"),
          ("meteoswiss_icon_ch2", "ICON-CH"), ("gfs_seamless", "GFS")]
def conf(vals):
    if len(vals) < 3: return "n.d."
    v = sorted(vals); med = v[len(v) // 2]; spread = v[-1] - v[0]
    if spread <= max(5, 0.3 * med): return "elevee"
    if spread <= max(10, 0.6 * med): return "moyenne"
    return "faible"
def b_modeles():
    MM = om.lire("modeles"); mkey = [(n, a) for n, _, _, al in MASSIFS for a in al[1:]]
    print("## Comparaison des modeles (neige fraiche cumulee, cm)")
    print("J+1-J+3 : 5 modeles (Meteo-France AROME/ARPEGE, ECMWF europeen, ICON allemand, ICON-CH suisse 2 km, GFS americain) ; J+4-J+6 : ECMWF, ICON, GFS seulement.")
    print("Confiance = accord entre modeles (ecart max-min compare a la mediane). n.d. = modele indisponible a cette echeance ou hors domaine.\n")
    print("| Massif | Alt. | " + " | ".join(lbl for _, lbl in MODELS) + " | Fourchette J+1-J+3 | Confiance J+1-J+3 | Fourchette J+4-J+6 (3 modeles) | Confiance J+4-J+6 |")
    print("|---" * (len(MODELS) + 6) + "|")
    for (n, a), r in zip(mkey, MM):
        d = r["daily"]; t = d["time"]
        i1 = [t.index(k) for k in J[1:4] if k in t]; i2 = [t.index(k) for k in J[4:7] if k in t]
        tot1, tot2 = {}, {}
        for m, lbl in MODELS:
            arr = d.get(f"snowfall_sum_{m}") or []
            v1 = [arr[i] for i in i1 if i < len(arr)]
            if v1 and all(x is not None for x in v1): tot1[lbl] = sum(v1)
            v2 = [arr[i] for i in i2 if i < len(arr)]
            if v2 and all(x is not None for x in v2) and lbl in ("ECMWF", "ICON", "GFS"): tot2[lbl] = sum(v2)
        cells = " | ".join(f(tot1.get(lbl)) for _, lbl in MODELS)
        r1 = f"{f(min(tot1.values()))}-{f(max(tot1.values()))}" if tot1 else "n.d."
        r2 = f"{f(min(tot2.values()))}-{f(max(tot2.values()))}" if tot2 else "n.d."
        print(f"| {n} | {a} m | {cells} | {r1} | {conf(list(tot1.values()))} | {r2} | {conf(list(tot2.values()))} |")
    print()

MB_KEY = os.environ.get("METEOBLUE_APIKEY", "")
MB_POINTS = [("Aravis", "col des Aravis", 45.87, 6.46, 1500), ("Aravis", "sommets", 45.9, 6.47, 2500),
             ("Mont-Blanc", "vallee de Chamonix", 45.92, 6.87, 1100), ("Mont-Blanc", "haute montagne", 45.88, 6.89, 3800), ("Mont-Blanc", "Index - Aiguille de la Gliere", 45.970, 6.866, 2500),
             ("Beaufortain", "Areches", 45.69, 6.57, 1500), ("Beaufortain", "sommets", 45.68, 6.6, 2700)]
PICTO = {1: "☀️ grand beau", 2: "🌤️ soleil, quelques nuages", 3: "⛅ partiellement nuageux", 4: "☁️ couvert",
         5: "🌫️ brouillard", 6: "🌧️ couvert, pluie", 7: "🌦️ averses", 8: "⛈️ averses orageuses", 9: "🌨️ couvert, neige",
         10: "🌨️ averses de neige", 11: "🌧️ pluie et neige mêlées", 12: "🌧️ couvert, faible pluie", 13: "🌨️ couvert, faible neige",
         14: "🌧️ nuageux, pluie", 15: "🌨️ nuageux, neige", 16: "🌦️ nuageux, faible pluie", 17: "🌨️ nuageux, faible neige"}
wd = today.weekday()
sat = today + dt.timedelta(days=(5 - wd) % 7) if wd != 6 else today - dt.timedelta(days=1)
WE = [sat.isoformat(), (sat + dt.timedelta(days=1)).isoformat()]
MBD = {}
def b_meteoblue():
    run = None; MBD.clear(); suite = []
    print(f"## Meteo du week-end (Meteoblue) : sam. {WE[0][8:10]}/{WE[0][5:7]} et dim. {WE[1][8:10]}/{WE[1][5:7]}")
    print("Vent en km/h. Previsibilite = confiance Meteoblue (%). Part de neige = part des precipitations tombant en neige a cette altitude.\n")
    print("| Massif | Point (alt.) | Jour | Ciel | Precip. (proba) | Part de neige | Tmin/Tmax | Vent moyen / rafales max | Previsibilite |")
    print("|---|---|---|---|---|---|---|---|---|")
    if not MB_KEY: raise RuntimeError("METEOBLUE_APIKEY absente")
    for m, nom, la, lo, alt in MB_POINTS:
        try:
            q = urllib.parse.urlencode({"lat": la, "lon": lo, "asl": alt, "tz": "Europe/Paris", "format": "json", "windspeed": "ms-1", "apikey": MB_KEY})
            dd = None
            for i in range(3):
                try:
                    with urllib.request.urlopen(f"https://my.meteoblue.com/packages/trend-day_wind-day?{q}", timeout=40) as r:
                        dd = json.load(r); break
                except Exception as e:
                    last = e; time.sleep(3 * (i + 1))
            if dd is None: raise last
            run = dd.get("metadata", {}).get("modelrun_utc", run)
            t = dd["trend_day"]; w = dd.get("data_day", {}); uv = (dd.get("units") or {}).get("windspeed")
            def vit(v):
                try: return f(kmh(v, uv))
                except ValueError: return "n.d. (unite inconnue)"
            tt = [x[:10] for x in t["time"]]; wt = w.get("time", [])
            MBD[(m, nom, alt)] = (tt, t)
            for day in J[1:7]:
                if day not in tt: continue
                i = tt.index(day); g = w["gust_max"][wt.index(day)] if day in wt and w.get("gust_max") else None
                suite.append(f"| {m} | {nom} ({alt} m) | {lab(day)} | {PICTO.get(t['pictocode'][i], 'n.d.')} | {t['precipitation'][i]:.1f} mm ({t['precipitation_probability'][i]} %) | "
                             f"{f(t['temperature_min'][i])}/{f(t['temperature_max'][i])} °C | {vit(t['windspeed_mean'][i])} / {vit(g) if g is not None else 'n.d.'} | {t['predictability'][i]} % |")
            for k, day in enumerate(WE):
                if day not in tt:
                    print(f"| {m} | {nom} ({alt} m) | {'sam.' if k == 0 else 'dim.'} | n.d. | | | | | |"); continue
                i = tt.index(day)
                g = w["gust_max"][wt.index(day)] if day in wt and w.get("gust_max") else None
                sf = t.get("snowfraction", [None] * len(tt))[i]
                print(f"| {m} | {nom} ({alt} m) | {'sam.' if k == 0 else 'dim.'} | {PICTO.get(t['pictocode'][i], 'n.d.')} | "
                      f"{t['precipitation'][i]:.1f} mm ({t['precipitation_probability'][i]} %) | {f(sf * 100) if sf is not None else 'n.d.'} % | "
                      f"{f(t['temperature_min'][i])}/{f(t['temperature_max'][i])} °C | {vit(t['windspeed_mean'][i])} / {vit(g)} | {t['predictability'][i]} % |")
        except Exception as e:
            print(f"| {m} | {nom} ({alt} m) | sam./dim. | ECHEC Meteoblue : {type(e).__name__} {getattr(e, "code", "")} | | | | | |")
    if suite:
        print("\n### Meteoblue, jour par jour (J+1 a J+6)\n| Massif | Point (alt.) | Jour | Ciel | Precip. (proba) | Tmin/Tmax | Vent moyen / rafales max | Previsibilite |\n|---|---|---|---|---|---|---|---|")
        print("\n".join(suite))
    print(f"\nRun Meteoblue : {run} UTC\n")
    if not MBD: raise RuntimeError("Meteoblue injoignable")

def typ(p, sf):
    if p < 1: return "sec"
    return "neige" if sf >= 0.7 else ("pluie" if sf <= 0.3 else "pluie et neige")
def b_croisement():
    besoin(("massifs", data))
    print("## Croisement Open-Meteo / Meteoblue J+1-J+6 (precipitations en mm d'eau ; part de neige en %)")
    print("Divergence signalee si : type different (part de neige ecartee d'au moins 50 points avec >= 3 mm d'un cote) ou quantite tres differente (>= 5 mm d'un cote et moins de 40 % de cette valeur de l'autre).")
    print("Le point Open-Meteo est le point du massif le plus proche en altitude ; les points ne sont pas exactement au meme endroit.\n")
    print("| Massif | Meteoblue (alt.) / Open-Meteo (alt.) | Jour | MBL precip. (part neige, proba) | OM precip. (part neige ; neige cm) | Tmin/Tmax MBL / OM | Previsibilite MBL | Accord |")
    print("|---|---|---|---|---|---|---|---|")
    for m, nom, la, lo, alt in MB_POINTS:
        if (m, nom, alt) not in MBD:
            print(f"| {m} | {nom} ({alt} m) | J+1-J+6 | n.d. (Meteoblue indisponible) | | | | |"); continue
        tt, t = MBD[(m, nom, alt)]
        al = [x for x in MASSIFS if x[0] == m][0][3]; oa = min(al, key=lambda a: abs(a - alt))
        d = data[(m, oa)]["daily"]
        for iso in J[1:7]:
            if iso not in tt or iso not in d["time"]: continue
            i, k = tt.index(iso), d["time"].index(iso)
            pm = t["precipitation"][i] or 0; sfm = t.get("snowfraction", [None] * len(tt))[i]; sfm = 0 if sfm is None else sfm
            po = d["precipitation_sum"][k] or 0; ro = d["rain_sum"][k] or 0; so = d["snowfall_sum"][k] or 0
            sfo = max(0.0, 1 - ro / po) if po > 0 else 0
            acc = []
            if max(pm, po) >= 3 and abs(sfm - sfo) >= 0.5 and min(pm, po) >= 1: acc.append(f"TYPE : {typ(pm, sfm)} (MBL) / {typ(po, sfo)} (OM)")
            if max(pm, po) >= 5 and min(pm, po) < 0.4 * max(pm, po): acc.append(f"QUANTITE : {pm:.0f} mm (MBL) / {po:.0f} mm (OM)")
            print(f"| {m} | {nom} {alt} m / OM {oa} m | {lab(iso)} | {pm:.1f} mm ({f(sfm * 100)} %, {t['precipitation_probability'][i]} %) | {po:.1f} mm ({f(sfo * 100)} % ; {f(so)} cm) | "
                  f"{f(t['temperature_min'][i])}/{f(t['temperature_max'][i])} / {f(d['temperature_2m_min'][k])}/{f(d['temperature_2m_max'][k])} °C | {t['predictability'][i]} % | "
                  + ("**DIVERGENCE** " + " ; ".join(acc) if acc else "accord") + " |")
    print()


if __name__ == "__main__":
    for nom, fn in (("Bulletin avalanche officiel", b_bera), ("Mesures des stations", b_obs), ("Mesures quotidiennes 10 jours", b_clim),
                    ("Modeles, chargement 1", b_om_massifs), ("Modeles, chargement 2", b_om_nivo), ("Meteoblue", b_meteoblue),
                    ("Previsions par massif", b_tableaux), ("Lecture nivologique", b_nivologie), ("Les 10 derniers jours", b_hist),
                    ("Verification", b_verif), ("Comparaison des modeles", b_modeles), ("Croisement Meteoblue", b_croisement)):
        bloc(nom, fn, ETAT)
    manque = [n for n, e in ETAT.items() if e != "ok"]
    for n in [m for m, v in BERAJ.items() if v is None]: manque.append(f"bulletin avalanche {n}")
    print("## ETAT DES BLOCS")
    for n, e in ETAT.items(): print(f"- {n} : {e}")
    print("BULLETIN PARTIEL, bandeau obligatoire. Manque : " + ", ".join(manque) if manque else "BULLETIN COMPLET")
    json.dump({"date": today.isoformat(), "etat": ETAT, "manque": manque, "bera": BERAJ, "enneigement": BERAH}, open("etat.json", "w"), ensure_ascii=False, indent=1)
