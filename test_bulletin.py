"""Tests hors ligne : reponses Meteo-France et Meteoblue simulees, Open-Meteo depuis om_cache/."""
import contextlib, datetime as dt, io, json, os, sys, time, urllib.error
os.environ["MF_APIKEY"] = "SIMULE"; os.environ["METEOBLUE_APIKEY"] = "SIMULE"
time.sleep = lambda s: None
import urllib.request, om
def ok(c, m): print("OK   " if c else "ECHEC", m); assert c, m
now = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0)
XML = """<BULLETINS_NEIGE_AVALANCHE DATEBULLETIN="2026-12-22T16:00:00" DATEVALIDITE="2026-12-23T18:00:00"><CARTOUCHERISQUE><RISQUE RISQUE1="2" ALTITUDE="1800" RISQUE2="3" RISQUEMAXIJ2="3"/><PENTE N="true" NE="true" E="true" SE="true" S="true" SW="true" W="true" NW="true"/><RESUME>r</RESUME><CommentaireRisqueJ2>c</CommentaireRisqueJ2></CARTOUCHERISQUE><STABILITE><TITRE>t</TITRE><TEXTESANSTITRE>s</TEXTESANSTITRE><SitAvalTyp SAT1="2" SAT2="5"/></STABILITE><QUALITE><TEXTE>q</TEXTE></QUALITE><ENNEIGEMENT DATE="2026-12-22" LimiteNord="900" LimiteSud="900"><NIVEAU ALTI="1500" N="80" S="60"/><NIVEAU ALTI="2000" N="130" S="110"/></ENNEIGEMENT></BULLETINS_NEIGE_AVALANCHE>"""
def paquet(sid):
    out = []
    for h in range(96):
        t = now - dt.timedelta(hours=95 - h)
        out.append({"geo_id_insee": sid, "validity_time": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "t": 270.0 + h % 24 / 6, "sss": .57 + .01 * max(0, h - 65), "ff": 5.0, "dd": 220, "raf": 30.0 if h == 10 else 12.0, "ddraf": 225, "rr1": 1.0})
    return out
def clim():
    L = ["POSTE;DATE;RR;TN;TX;FFM;FXI;DXI;NEIGETOT06"]
    for k in range(10, 1, -1): L.append(f"X;{(dt.date.today() - dt.timedelta(days=k)):%Y%m%d};1,5;-5,0;1,0;3,0;12,0;220;{60 - k}")
    return "\n".join(L)
UNITE = "ms-1"; BERA_KO = set(); PAQUET_ERREUR = False
class Rep(io.BytesIO):
    status = 200
def faux(req, timeout=0):
    u = req if isinstance(req, str) else req.full_url
    if "DPBRA" in u:
        i = u.split("id-massif=")[1].split("&")[0]
        if i in BERA_KO: raise urllib.error.URLError("panne")
        return Rep(XML.encode())
    if "DPPaquetObs" in u:
        if PAQUET_ERREUR: return Rep(b'{"error":"x"}')
        d = u.split("departement=")[1][:2]; import bulletin_data as b
        return Rep(json.dumps([r for s in b.STA if s[1][:2] == d for r in paquet(s[1])]).encode())
    if "commande-station" in u: return Rep(b'{"elaboreProduitAvecDemandeResponse":{"return":"1"}}')
    if "commande/fichier" in u: return Rep(clim().encode())
    if "meteoblue" in u:
        j = [(dt.date.today() + dt.timedelta(days=k)).isoformat() for k in range(9)]; n = len(j)
        return Rep(json.dumps({"units": {"windspeed": UNITE}, "metadata": {"modelrun_utc": "x"}, "trend_day": {"time": j, "precipitation": [5.0] * n, "precipitation_probability": [70] * n, "snowfraction": [1.0] * n, "pictocode": [9] * n, "temperature_min": [-5] * n, "temperature_max": [0] * n, "windspeed_mean": [5.0] * n, "predictability": [40] * n}, "data_day": {"time": j, "gust_max": [20.0] * n}}).encode())
    raise AssertionError("appel inattendu " + u)
urllib.request.urlopen = faux
import bulletin_data as B
BLOCS = [("bera", B.b_bera), ("obs", B.b_obs), ("clim", B.b_clim), ("om1", B.b_om_massifs), ("om2", B.b_om_nivo), ("mb", B.b_meteoblue), ("tab", B.b_tableaux), ("nivo", B.b_nivologie), ("hist", B.b_hist), ("verif", B.b_verif), ("mod", B.b_modeles), ("crois", B.b_croisement)]
def lancer():
    for d in (B.data, B.NIVO, B.OBS, B.CLIM, B.BERAH, B.BERAJ, B.MBD): d.clear()
    et, o = {}, io.StringIO()
    with contextlib.redirect_stdout(o):
        for n, f in BLOCS: B.bloc(n, f, et)
    return et, o.getvalue()
et, s = lancer()
ok(all(v == "ok" for v in et.values()), f"script complet : {et}")
l = next(x for x in s.split("\n") if x.startswith("| Aravis | Le Grand-Bornand"))
ok("/ +24 | 24 |" in l, "station : +24 cm sur une vraie fenetre de 24 h (l'ancien script disait +30 sur 95 h) : " + l)
ok("43 km/h" in l and "108 km/h" not in l, "rafale de J-4 (108 km/h) exclue des 24 h")
ok(l.rstrip().endswith("| 24.0 |"), "cumul de pluie sur 24 h et non 96")
hier = B.lab(B.H10[-1]); lh = [x for x in s.split("\n") if x.startswith(f"| {hier} |")]
ok(lh and all(" – / – " not in x for x in lh), "hier rempli avec les mesures horaires : " + lh[0][:140])
ok("18 / 72" in s, "vent Meteoblue converti depuis m/s (5 -> 18, 20 -> 72 km/h)")
ok("### Meteoblue, jour par jour" in s and s.count("| Beaufortain | Areches (1500 m) | ") >= 7, "Meteoblue jour par jour, Beaufortain compris")
ok(s.split("### Beaufortain : bulletin")[1].split("###")[0].count("- Stabilite :") == 1, "bulletin avalanche detaille pour le Beaufortain")
UNITE = "kmh"; et, s = lancer(); ok("| 5 / 20 |" in s, "unite km/h respectee"); UNITE = None; et, s = lancer(); ok("unite inconnue" in s, "unite absente -> n.d."); UNITE = "ms-1"
BERA_KO = {"3"}; et, s = lancer(); ok(B.BERAJ["Mont-Blanc"] is None and B.BERAJ["Aravis"]["r2"] == "3", "un massif en panne n'arrete pas les autres"); BERA_KO = set()
PAQUET_ERREUR = True; et, s = lancer(); ok(et["obs"] != "ok" and et["tab"] == "ok" and et["hist"] == "ok", "paquet Meteo-France en erreur : le reste continue"); PAQUET_ERREUR = False
lire0 = om.lire
def sans(n): raise om.Manque("quota")
om.lire = sans; et, s = lancer(); om.lire = lire0
ok(et["bera"] == et["obs"] == et["mb"] == et["hist"] == "ok" and et["tab"] != "ok", "Open-Meteo absent : bulletin avalanche, stations, Meteoblue et historique restent la")
# securite des regles, sur un cas fabrique
lancer(); import copy
h = copy.deepcopy(B.NIVO[("Aravis", 2000)]); iso = B.J[1]
h["snow_depth"] = [None] * len(h["time"]); B.NIVO[("Aravis", 2000)] = h; B.BERAH.clear()
ok(not any("peu de neige" in x for x in B.problemes("Aravis", 2000, iso)[0]), "neige au sol inconnue : pas de message rassurant")
for i, t in enumerate(h["time"]):
    if t[:10] == B.dshift(iso, 1): h["snowfall"][i] = 0.6; h["temperature_2m"][i] = -8
    if t[:10] == iso: h["wind_speed_10m"][i] = 8; h["wind_speed_800hPa"][i] = 45; h["temperature_2m"][i] = -6; h["snowfall"][i] = 0
p = B.problemes("Aravis", 2000, iso)[0]
ok(any("neige ventee" in x for x in p), "vent 8 km/h a 10 m mais 45 en altitude : transport detecte")
ok(any("premier jour de beau" in x or "72 h" in x for x in p), "14 cm bruts a -8 C (jusqu'a 31 cm) : seuil des 20 cm declenche")
# Open-Meteo : secours
u = om.url("modeles"); brut = json.dumps(om.lire("modeles"))
os.makedirs("/tmp/sec", exist_ok=True)
for nom, d in (("parallel", {"results": [{"url": u, "full_content": brut}]}), ("tavily", {"results": [{"url": u, "raw_content": brut.replace("_", "\\_")}]}), ("firecrawl", {"rawHtml": "<pre>" + brut.replace('"', "&quot;") + "</pre>", "metadata": {"url": u}})):
    for f in os.listdir("/tmp/sec"): os.remove("/tmp/sec/" + f)
    json.dump(d, open("/tmp/sec/a.json", "w")); ok(om.ingerer(["/tmp/sec"]) == {"modeles": "ok"}, f"secours au format {nom}")
json.dump({"results": [{"url": u, "full_content": brut[:-400] + "}]"}]}, open("/tmp/sec/a.json", "w")); ok(om.ingerer(["/tmp/sec"]).get("modeles", "").startswith("rejete"), "reponse tronquee rejetee")
v = json.loads(brut); v[0]["daily"]["time"][-1] = "2026-12-01"; json.dump({"results": [{"url": u, "full_content": json.dumps(v)}]}, open("/tmp/sec/a.json", "w")); ok("autre jour" in om.ingerer(["/tmp/sec"])["modeles"], "reponse d'un autre jour rejetee")
def quota(u): raise urllib.error.HTTPError(u, 429, "x", {}, io.BytesIO(b'{"reason":"Daily API request limit exceeded."}'))
ok(om.telecharger("modeles", quota, lambda s: None) == "quota", "quota journalier reconnu sans insister")
# dossier des resultats de la tache planifiee
import glob
faux_home = "/tmp/home_essai"; d = faux_home + "/.claude/projects/p/s/tool-results"; os.makedirs(d, exist_ok=True)
json.dump({"results": [{"url": u, "full_content": brut}]}, open(d + "/r.txt", "w"))
ok(any(".claude/projects" in x for x in om.SOURCES) and om.ingerer([faux_home + "/.claude/projects/*/*/tool-results"]) == {"modeles": "ok"}, "secours : dossier de la tache planifiee trouve")
# controle avant publication
from controle import controler
R = "Repère : x. Un repère n'est pas une garantie : la décision se prend sur place."
def page(m1="3 – marqué", tete="", fin="", s1=None):
    N = lambda x: f"2 – limité sous 1800 m, {x} au-dessus"
    return (tete + "<callout>\n<b>En bref, synthèse :</b>\n\n- <b>Dimanche</b> : froid\n- <b>Niveaux d'avalanche</b> (bulletin) :\n"
        + "".join(f"  - <b>{m}</b> : {N(s1 or m1)}\n" for m in ("Aravis", "Mont-Blanc")) + fin + "</callout>\n<callout>Météo : prochaines éclaircies\nbeau</callout>\n"
        + "".join(f"\n---\n\n🏔️ Massif {m}\n\n<callout>\n<b>Avalanche — bulletin officiel</b>\n{N(m1)}\n- Tendance jeudi : 4 – fort\n{R}</callout>\n" for m in ("des Aravis", "du Mont-Blanc")))
b = {"r1": "2", "r2": "3", "alt": "1800", "j2": "4"}; plein = {"manque": [], "bera": {"Aravis": b, "Mont-Blanc": b}}
ok(controler(page(), plein) == ([], []), "controle : page conforme acceptee")
ok(controler(page("4 – fort"), plein)[0], "controle : mauvais niveau bloque")
ok(controler(page(s1="1 – faible"), plein)[0], "controle : mauvais niveau dans la seule synthese bloque")
ok(controler(page(tete="<callout>ARAVIS · 3 – marqué</callout>"), plein)[0], "controle : encadre danger en tete de page bloque")
ok(controler(page(fin="- <b>Autre</b> : x\n"), plein)[0], "controle : niveaux ailleurs qu'en derniere puce bloque")
ok(controler(page().replace("la décision se prend sur place", ""), plein)[0], "controle : repere absent des sections bloque")
evo = {"manque": [], "bera": {"Aravis": {**b, "e1": "3"}, "Mont-Blanc": b}}
ok(controler(page(), evo)[0], "controle : evolution dans la journee oubliee bloque")
ok(controler(page().replace("sous 1800 m", "sous 1800 m évoluant en 3 – marqué"), evo) == ([], []), "controle : evolution ecrite acceptee")
ok(controler(page(), {"manque": [], "bera": {"Aravis": None, "Mont-Blanc": b}})[0], "controle : niveau affiche sans bulletin lu bloque")
ok(controler(page(), {**plein, "manque": ["Meteoblue"]})[0], "controle : bulletin partiel sans bandeau bloque")
ok(controler(page().replace("beau<", "beau pour le ski<"), plein)[0], "controle : encadre meteo qui parle de ski bloque")
ok(controler(page() + "CLESECRETE123", plein, ["CLESECRETE123"])[0], "controle : cle API bloquee")
print("\nTous les tests passent.")
