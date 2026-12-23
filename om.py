#!/usr/bin/env python3
"""Acces Open-Meteo avec secours. Toutes les requetes des scripts sont definies ici.
  python3 om.py             telecharge ce qui manque dans om_cache/ ; liste dans om_manquants.txt les URL refusees
  python3 om.py --ingerer   range dans om_cache/ les reponses enregistrees par un connecteur web
Les autres scripts ne font que lire om_cache/ avec lire(nom) : ils n'appellent jamais Open-Meteo."""
import datetime as dt, glob, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
os.environ["TZ"] = "Europe/Paris"; time.tzset()
from points import MASSIFS, SPOTS, ST
API = "https://api.open-meteo.com/v1/forecast"
CACHE, MANQUE = "om_cache", "om_manquants.txt"
SOURCES = ["/tmp/claude-tool-results", os.path.expanduser("~/.claude/projects/*/*/tool-results"), "secours"]      # ou chercher les reponses des connecteurs
AGE_MAX_H = 4
TOUS = [(la, lo, a) for _, la, lo, al in MASSIFS for a in al]
HAUTS = [(la, lo, a) for _, la, lo, al in MASSIFS for a in al[1:]]
STATIONS = sorted({s for sp in SPOTS for s in sp[5]})
MODELES = "meteofrance_seamless,ecmwf_ifs025,icon_seamless,meteoswiss_icon_ch2,gfs_seamless"

def _p(pts, **kw):
    j = lambda i: ",".join(str(p[i]) for p in pts)
    return {"latitude": j(0), "longitude": j(1), "elevation": j(2), **{k: str(v) for k, v in kw.items()}}
PAR = "Europe/Paris"
_sp = [(s[2], s[3], s[4]) for s in SPOTS]
REQ = {
    "massifs": _p(TOUS, daily="snowfall_sum,rain_sum,precipitation_sum,temperature_2m_min,temperature_2m_max,wind_gusts_10m_max,wind_direction_10m_dominant,sunshine_duration",
                  hourly="freezing_level_height,snow_depth", past_days=3, forecast_days=11, timezone=PAR),
    "nivo": _p(HAUTS, hourly="temperature_2m,cloud_cover,wind_speed_10m,wind_direction_10m,snowfall,rain,freezing_level_height,snow_depth,wind_gusts_10m,wind_speed_800hPa,wind_speed_700hPa,wind_speed_650hPa",
               past_days=10, forecast_days=7, timezone=PAR),
    "modeles": _p(HAUTS, daily="snowfall_sum", models=MODELES, forecast_days=7, timezone=PAR),
    "stations": _p([ST[s][1:4] for s in STATIONS], hourly="temperature_2m", past_days=16, forecast_days=1, timezone="GMT"),
    "spots": _p(_sp, hourly="temperature_2m,cloud_cover,wind_speed_10m", past_days=47, forecast_days=7, timezone=PAR),
    "soleil": _p(_sp, hourly="global_tilted_irradiance", tilt=70, azimuth=0, past_days=4, forecast_days=1, timezone=PAR),
}
def url(nom): return API + "?" + urllib.parse.urlencode(REQ[nom], safe=",/")

class Manque(Exception): pass

def verifier(nom, d):
    """Leve ValueError si la reponse n'est pas exactement celle attendue (points, variables, jours)."""
    p = REQ[nom]; d = d if isinstance(d, list) else [d]
    alts = [float(x) for x in p["elevation"].split(",")]
    if [float(r.get("elevation", -1)) for r in d] != alts: raise ValueError("points ou altitudes differents")
    aujourdhui = dt.date.today()
    fin = (aujourdhui + dt.timedelta(days=int(p["forecast_days"]) - 1)).isoformat()
    for r in d:
        for g in ("daily", "hourly"):
            if g not in p: continue
            t = r[g]["time"]
            if t[-1][:10] != fin: raise ValueError(f"donnees d'un autre jour (fin {t[-1][:10]}, attendu {fin})")
            for v in p[g].split(","):
                cles = [f"{v}_{m}" for m in p["models"].split(",")] if "models" in p else [v]
                if not any(k in r[g] for k in cles): raise ValueError(f"variable absente : {v}")
                if any(len(r[g][k]) != len(t) for k in cles if k in r[g]): raise ValueError(f"serie tronquee : {v}")
    return d

def _f(nom): return os.path.join(CACHE, nom + ".json")
def frais(f): return os.path.exists(f) and time.time() - os.path.getmtime(f) < AGE_MAX_H * 3600
def ranger(nom, d):
    os.makedirs(CACHE, exist_ok=True); json.dump(verifier(nom, d), open(_f(nom), "w"))
def lire(nom):
    if not frais(_f(nom)): raise Manque(f"Open-Meteo « {nom} » non disponible")
    return verifier(nom, json.load(open(_f(nom))))

def telecharger(nom, ouvrir=None, dormir=time.sleep):
    """'ok', 'quota' ou 'erreur : ...'. Attend 65 s une fois sur une limite a la minute ; pas d'insistance sur les autres limites."""
    ouvrir = ouvrir or (lambda u: urllib.request.urlopen(u, timeout=90)); err = ""
    for k in range(3):
        try:
            with ouvrir(url(nom)) as r: ranger(nom, json.load(r))
            return "ok"
        except urllib.error.HTTPError as e:
            c = e.read().decode("utf-8", "replace")[:300]
            if "Minutely" in c and k < 2: dormir(65); continue
            if e.code == 429: return "quota"
            err = f"HTTP {e.code} {c}"
            if 400 <= e.code < 500: break
        except Exception as e: err = f"{type(e).__name__} {e}"
        dormir(4 * (k + 1))
    return "erreur : " + err[:150]

def _params(u): return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(u).query).items()}
def _paires(o):
    """(url, texte) contenus dans un resultat de Parallel, Tavily ou Firecrawl."""
    if isinstance(o, dict):
        md = o.get("metadata") if isinstance(o.get("metadata"), dict) else {}
        u = o.get("url") or md.get("sourceURL") or md.get("url")
        for c in ("full_content", "raw_content", "rawHtml"):
            if u and isinstance(o.get(c), str): yield u, o[c]
        for v in o.values(): yield from _paires(v)
    elif isinstance(o, list):
        for v in o: yield from _paires(v)
    elif isinstance(o, str) and "api.open-meteo.com" in o and o.lstrip()[:1] in "[{":
        try: yield from _paires(json.loads(o))
        except ValueError: pass
def ingerer(dossiers=SOURCES):
    faits = {}
    fs = [f for d in dossiers for f in glob.glob(os.path.join(d, "**", "*"), recursive=True) if os.path.isfile(f) and frais(f)]
    for f in sorted(fs, key=os.path.getmtime):
        try:
            s = open(f, encoding="utf-8").read()
            if "api.open-meteo.com" not in s: continue
            paires = list(_paires(json.loads(s)))
        except (ValueError, OSError): continue
        for u, txt in paires:
            nom = next((n for n in REQ if REQ[n] == _params(u)), None)
            if not nom: continue
            for t in (txt, html.unescape(txt), re.sub(r"\\([_\[\]*~-])", r"\1", txt)):      # tel quel, HTML, texte echappe (Tavily)
                a, b = t.find("[{"), t.rfind("}]")
                try: ranger(nom, json.loads(t[a:b + 2])); faits[nom] = "ok"; break
                except (ValueError, KeyError, TypeError) as e: faits.setdefault(nom, f"rejete : {e}")
    return faits

if __name__ == "__main__":
    if "--ingerer" in sys.argv: print("Reponses de connecteur :", ingerer() or "aucune trouvee")
    else:
        bloque = False
        for n in REQ:
            if frais(_f(n)): continue
            r = "quota" if bloque else telecharger(n); bloque = bloque or r == "quota"
            print(f"- {n} : {r}")
    reste = [n for n in REQ if not frais(_f(n))]
    open(MANQUE, "w").write("".join(f"{n}\t{url(n)}\n" for n in reste))
    if reste:
        print(f"\nMANQUE {len(reste)} requete(s) : {', '.join(reste)}. Lis CHAQUE URL ci-dessous avec un connecteur web (un appel par URL, resultat enregistre en fichier), puis lance : python3 om.py --ingerer\n")
        for n in reste: print(f"[{n}]\n{url(n)}\n")
    else: print("\nOPEN-METEO COMPLET : lance bulletin_data.py et cascade.py")
