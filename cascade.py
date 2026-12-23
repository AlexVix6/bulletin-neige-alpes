#!/usr/bin/env python3
"""Faits thermiques pour la cascade de glace (ex-module v3.1, corrige le 23/12/2026).
Temperatures horaires d'Open-Meteo corrigees par la station Meteo-France la plus pertinente (ecart sur 15 jours, plafonne a +/- 5 C,
pondere par la distance et l'altitude). Pas de statut « forme » : un calcul de temperature ne dit ni l'epaisseur ni la solidite.
Usage : python3 om.py, puis python3 cascade.py >> donnees.md (environ 6 min, commandes Meteo-France)."""
import json, math, os, statistics, time, csv, io, urllib.request, datetime as dt
from zoneinfo import ZoneInfo
os.environ["TZ"] = "Europe/Paris"; time.tzset()
import om
from points import SPOTS, ST
from correctifs import qualite_glace, refroidissement_brutal
for _l in (open("cles.env").read().splitlines() if os.path.exists("cles.env") else []):
    if "=" in _l and not _l.strip().startswith("#"):
        _k, _v = _l.split("=", 1); os.environ.setdefault(_k.strip(), _v.strip().strip('"'))
KEY = os.environ.get("MF_APIKEY", "")
RAD = 2.0  # refroidissement radiatif de la glace / du rocher par nuit claire et calme (C), provisoire, cale sur l'ecart air / surface de neige des nivoses
JOURS = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]
lab = lambda d: JOURS[d.weekday()] + d.strftime(" %d")
f1 = lambda x: "–" if x is None else f"{x:+.1f}".replace(".", ",")

try: _MST, SP, RS = om.lire("stations"), om.lire("spots"), om.lire("soleil")
except (om.Manque, ValueError) as e:
    print(f"## Cascade de glace : faits thermiques n.d. ({e})"); raise SystemExit(0)

def mf(path):
    with urllib.request.urlopen(urllib.request.Request("https://public-api.meteofrance.fr/public/" + path, headers={"apikey": KEY}), timeout=60) as r:
        return r.read().decode("utf-8", "replace")

def obs_horaire(sid, d0, d1):
    """Releves horaires DPClim (UTC). Renvoie {datetime UTC: T}."""
    c = None
    for k in range(3):
        try:
            c = json.loads(mf(f"DPClim/v1/commande-station/horaire?id-station={sid}&date-deb-periode={d0}&date-fin-periode={d1}"))["elaboreProduitAvecDemandeResponse"]["return"]; break
        except Exception:
            time.sleep(6 * (k + 1))
    if not c: return {}
    for k in range(7):
        time.sleep(3)
        try:
            t = mf(f"DPClim/v1/commande/fichier?id-cmde={c}")
        except Exception:
            continue
        if t and t.startswith("POSTE"):
            out = {}
            for r in csv.DictReader(io.StringIO(t), delimiter=";"):
                v = r.get("T", "").strip()
                if v: out[dt.datetime.strptime(r["DATE"], "%Y%m%d%H")] = float(v.replace(",", "."))
            return out
    return {}

now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).replace(minute=0, second=0, microsecond=0)
d0 = (now - dt.timedelta(days=15)).strftime("%Y-%m-%dT00:00:00Z"); d1 = now.strftime("%Y-%m-%dT%H:00:00Z")
used = sorted({s for sp in SPOTS for s in sp[5]})

# 1) mesures des stations
OBS = {}
if KEY:
    for sid in used:
        OBS[sid] = obs_horaire(sid, d0, d1); time.sleep(1.2)
# 2) modele au point des stations (UTC) pour l'ecart
MST = dict(zip(used, _MST))
def bias(sid):
    o = OBS.get(sid) or {}
    if not o: return None
    h = MST[sid]["hourly"]; m = {dt.datetime.strptime(t, "%Y-%m-%dT%H:%M"): v for t, v in zip(h["time"], h["temperature_2m"]) if v is not None}
    dd = [(t, o[t] - m[t]) for t in o if t in m]
    day = [x for t, x in dd if 7 <= t.hour < 17]; night = [x for t, x in dd if not 7 <= t.hour < 17]
    cap = lambda v: max(-5.0, min(5.0, v))
    auto = len(o) >= 48
    nb = cap(statistics.median(night)) if len(night) >= 3 else 0.0
    db = cap(statistics.median(day)) if auto and len(day) >= 10 else nb / 2
    return {"auto": auto, "n": len(dd), "day": db, "night": nb}
B = {s: bias(s) for s in used}

# 3) modele au point des spots (heure de Paris), 47 jours d'historique + 7 jours de prevision
today = dt.date.today()
season0 = dt.date(today.year if today.month >= 11 else today.year - 1, 11, 1)
nowp = dt.datetime.now().replace(minute=0, second=0, microsecond=0)
rows = []
for p, r, rs in zip(SPOTS, SP, RS):
    ref = next((s for s in p[5] if B.get(s)), None); b0 = B.get(ref) if ref else None
    if b0:
        la1, lo1, la2, lo2 = map(math.radians, (p[2], p[3], ST[ref][1], ST[ref][2]))
        dist = 6371 * 2 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))
        dalt = abs(p[4] - ST[ref][3])
        w = max(0.0, 1 - dalt / 800) * max(0.0, 1 - dist / 20)
        b = {"auto": b0["auto"], "day": b0["day"] * w, "night": b0["night"] * w, "w": w, "dist": dist, "dalt": dalt}
    else:
        b = None
    H = []
    for t, v in zip(r["hourly"]["time"], r["hourly"]["temperature_2m"]):
        if v is None: continue
        tt = dt.datetime.strptime(t, "%Y-%m-%dT%H:%M")
        hh = tt.hour
        if b is None: corr = 0.0
        elif 11 <= hh <= 15: corr = b["day"]
        elif hh <= 6 or hh >= 20: corr = b["night"]
        elif 7 <= hh <= 10: corr = b["night"] + (b["day"] - b["night"]) * (hh - 6) / 5
        else: corr = b["day"] + (b["night"] - b["day"]) * (hh - 15) / 5
        H.append((tt, v + corr))
    days = {}
    for t, v in H: days.setdefault(t.date(), []).append(v)
    mean = {k: sum(v) / len(v) for k, v in days.items()}
    past = lambda n: [today - dt.timedelta(days=i) for i in range(1, n + 1)]
    djg30 = sum(max(0, -mean[k]) for k in past(30) if k in mean)
    djd5 = sum(max(0, mean[k]) for k in past(5) if k in mean)
    sg = sum(max(0, -v) for k, v in mean.items() if season0 <= k < today)
    sd = sum(max(0, v) for k, v in mean.items() if season0 <= k < today)
    fut = [today + dt.timedelta(days=i) for i in range(0, 7)]
    djgf = sum(max(0, -mean[k]) for k in fut if k in mean)
    # --- lignes a l'ombre (v3.1) : froid de NUIT (18h-8h) + bonus de rayonnement par nuit claire et calme ---
    CL = {dt.datetime.strptime(t, "%Y-%m-%dT%H:%M"): (c, w) for t, c, w in zip(r["hourly"]["time"], r["hourly"]["cloud_cover"], r["hourly"]["wind_speed_10m"]) if c is not None and w is not None}
    nights = {}
    for t, v in H:
        if 8 <= t.hour < 18: continue
        key = t.date() if t.hour < 8 else t.date() + dt.timedelta(days=1)   # nuit rattachee au matin
        c, w = CL.get(t, (100, 99))
        nights.setdefault(key, []).append(v - (RAD if c < 30 and w < 15 else 0.0))
    nmean = {k: sum(v) / len(v) for k, v in nights.items() if len(v) >= 8}
    dmean = {k: sum(v) / len(v) for k, v in ((k, [x for t, x in H if t.date() == k and 8 <= t.hour < 18]) for k in days) if v}
    djg30n = sum(max(0, -nmean[k]) for k in past(30) if k in nmean)
    djd5n = sum(max(0, nmean[k]) for k in past(5) if k in nmean) + 0.3 * sum(max(0, dmean[k]) for k in past(5) if k in dmean)
    l5 = [(t, v) for t, v in H if nowp - dt.timedelta(days=5) <= t < nowp]
    jour = [v for t, v in l5 if 8 <= t.hour < 18]; nuit = [v for t, v in l5 if not 8 <= t.hour < 18]
    thaw = sum(1 for t, v in l5 if v > 0)
    SS = {}
    for t, v in zip(rs["hourly"]["time"], rs["hourly"]["global_tilted_irradiance"]):
        if v is not None: SS.setdefault(t[:10], []).append(v)
    sunmelt = sum(1 for k in past(3) if k in days and max(days[k]) > -2 and sum(SS.get(k.isoformat(), [0])) / 1000 > 1.5)
    # statut (seuils provisoires)
    if djg30n >= 50 and djd5n < 6: nord = "froid suffisant selon le calcul, non confirmé"
    elif djg30n >= 50: nord = "froid suffisant, mais redoux récent"
    elif djg30n >= 20: nord = "froid limité : glace fine au mieux"
    else: nord = "🔴 froid insuffisant"
    if djg30 >= 80 and djd5 < 5 and sunmelt == 0: sud = "froid suffisant selon le calcul, non confirmé"
    elif djg30 >= 50: sud = "froid suffisant, mais fonte au soleil ou redoux"
    elif djg30 >= 30: sud = "froid limité, fragile au soleil"
    else: sud = "🔴 froid insuffisant"
    nuits5 = [k for k in [today] + past(4) if k in nights]      # 5 dernieres nuits, celle de ce matin comprise
    sansgel = sum(1 for k in nuits5 if min(nights[k]) > 0)
    tend = "froid" if djgf >= 15 else ("mitigé" if djgf >= 5 else "doux")
    # regles Petzl sur temperatures corrigees
    ds = sorted(days); i0 = ds.index(today)
    def drops(day):
        return [(H[i][0].strftime("%Hh"), max(x[1] for x in H[max(0, i - 18):i + 1]) - H[i][1]) for i in range(len(H)) if H[i][0].date() == day and refroidissement_brutal(H, i)]
    alerts = []
    for d in ds[i0 + 1:i0 + 7]:
        dr = drops(d)
        if dr:
            m = max(dr, key=lambda x: x[1]); alerts.append(f"refroidissement brutal {lab(d)} vers {m[0]} (≈{m[1]:.0f} °C en moins de 18 h)")
    cold = [d for d in ds[i0 + 1:i0 + 7] if min(days[d]) < -10]
    if cold: alerts.append(f"froid intense {lab(cold[0])}" + (f" au {lab(cold[-1])}" if len(cold) > 1 else "") + f" (jusqu'à {min(min(days[d]) for d in cold):.0f} °C) : glace cassante")
    wp = cur = 0
    for k in sorted(nuits5):
        cur = cur + 1 if min(nights[k]) > 0 else 0; wp = max(wp, cur)
    recent_brutal = any(drops(d) for d in ds[max(0, i0 - 2):i0 + 1])
    tn, tx = min(days[today]), max(days[today])
    qual = qualite_glace(tn, tx, wp, recent_brutal)
    if ref and b:
        corr = f"{ST[ref][0]} ({ST[ref][3]} m, {b['dist']:.0f} km, poids {b['w']:.0%}) : nuit {f1(b['night'])}, jour {f1(b['day'])}" + ("" if b["auto"] else " (station manuelle : jour = moitié de la nuit)")
    else:
        corr = "aucune (pas de station)"
    rows.append((p, nord, sud, tend, jour, nuit, thaw, len(l5), djg30, djd5, sg, sd, qual, alerts, corr, djg30n, djd5n, sansgel))

print("## Cascade de glace : faits thermiques (températures d'air modélisées, corrigées par les stations Météo-France)")
print("Ombre : froid = degrés-jours de gel des 30 dernières nuits (18h-8h, -2 °C les nuits claires et calmes) ; dégel = 5 derniers jours. Soleil : moyennes journalières. Seuils provisoires, non validés sur le terrain : un retour terrain récent prime toujours.\n")
print("| Massif | Spot (altitude des lignes) | Lignes à l'ombre | Lignes au soleil | 7 prochains jours | T moy. jour 5 j | T moy. nuit 5 j | Heures > 0 °C (5 j) | Nuits sans gel (5 j) | Ombre : froid 30 j / dégel 5 j | Soleil : froid 30 j / dégel 5 j | Glace, choc thermique | Alertes J+1-J+6 | Correction appliquée (station) |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for (p, nord, sud, tend, jour, nuit, thaw, nh, djg30, djd5, sg, sd, qual, alerts, corr, djg30n, djd5n, sansgel) in rows:
    print(f"| {p[0]} | {p[1]} ({p[4]} m) | {nord} | {sud} | {tend} | {f1(sum(jour)/len(jour)) if jour else '–'} °C | {f1(sum(nuit)/len(nuit)) if nuit else '–'} °C | {thaw} h sur {nh} | {sansgel} | {djg30n:.0f} / {djd5n:.0f} | {djg30:.0f} / {djd5:.0f} | {qual} | {' ; '.join(alerts) or 'aucune'} | {corr} |")

print("\n## Mesures des stations Météo-France près des spots (brutes)")
print("Auto = mesure horaire jusqu'à ce matin ; manuelle = relevé du matin (≈7h, heure de Paris), souvent avec un jour de décalage.\n")
print("| Station (alt.) | Type | T moy. jour 5 j | T moy. nuit 5 j | Heures > 0 °C (5 j) | Min / max 5 j | Dernière mesure | Écart mesure - modèle (nuit / jour) |")
print("|---|---|---|---|---|---|---|---|")
for sid in used:
    o = OBS.get(sid) or {}; b = B.get(sid)
    nm = f"{ST[sid][0]} ({ST[sid][3]} m)"
    if not o:
        print(f"| {nm} | – | n.d. | n.d. | n.d. | n.d. | pas de donnée publiée | – |"); continue
    l5 = [(t.replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo("Europe/Paris")).replace(tzinfo=None), v) for t, v in sorted(o.items()) if t >= now - dt.timedelta(days=5)]
    last = max(o); lv = o[last]
    if b and b["auto"]:
        j = [v for t, v in l5 if 8 <= t.hour < 18]; n = [v for t, v in l5 if not 8 <= t.hour < 18]
        print(f"| {nm} | auto | {f1(sum(j)/len(j)) if j else '–'} °C | {f1(sum(n)/len(n)) if n else '–'} °C | {sum(1 for t, v in l5 if v > 0)} h sur {len(l5)} | {f1(min(v for t, v in l5))} / {f1(max(v for t, v in l5))} °C | {f1(lv)} °C le {last:%d/%m à %Hh} UTC | {f1(b['night'])} / {f1(b['day'])} °C |")
    else:
        m = " ; ".join(f"{t:%d/%m} {f1(v)}" for t, v in sorted(o.items())[-5:])
        print(f"| {nm} | manuelle | – | relevés du matin : {m} °C | – | – | {last:%d/%m} au matin | {f1(b['night']) if b else '–'} / – °C |")
print("\nLimites : la correction suppose que l'écart de la station vaut aussi au pied de la cascade (même vallée, altitude voisine) et que l'écart des 15 derniers jours vaut pour toute la saison ; une station de fond de vallée peut être plus froide (air froid accumulé) que des cascades en versant.")
