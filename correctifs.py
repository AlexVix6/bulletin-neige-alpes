"""Fonctions corrigees et testees (audit du 23/12/2026)."""
import datetime as dt

def fenetre(rows, heures=24):
    """Mesures des `heures` dernieres heures et duree reellement couverte (h). Le paquet Meteo-France couvre ~4 jours."""
    if not rows: return [], 0.0
    p = lambda r: dt.datetime.fromisoformat(r["validity_time"].replace("Z", "+00:00"))
    rows = sorted(rows, key=p); fin = p(rows[-1]); deb = fin - dt.timedelta(hours=heures)
    sel = [r for r in rows if p(r) >= deb]
    return sel, (fin - p(sel[0])).total_seconds() / 3600
def variation_neige(rows, heures=24, tol=2):
    """Variation (cm) sur `heures` h ; None si la fenetre n'est pas couverte a +/- tol h."""
    sel, duree = fenetre([r for r in rows if r.get("sss") is not None], heures)
    if not sel or abs(duree - heures) > tol: return None
    return round((sel[-1]["sss"] - sel[0]["sss"]) * 100)
def hauteur_modele(valeurs):
    """Hauteur max en cm, None si le modele ne fournit rien (jamais 0 par defaut)."""
    v = [x for x in valeurs if x is not None]
    return max(v) * 100 if v else None
def garde_peu_de_neige(depth_cm, s24, bera_cm=None):
    """Message « peu de neige » seulement si c'est connu et non contredit par l'enneigement observe du bulletin officiel."""
    if s24 >= 5: return None
    if bera_cm is not None: return "peu de neige au sol (bulletin officiel)" if bera_cm < 10 else None
    if depth_cm is None or depth_cm >= 10: return None
    return "peu de neige au sol selon le modele seulement, qui la sous-estime souvent : a verifier"
def vent_altitude(alt, v10, v800, v700, v650):
    """max(vent 10 m, vent du niveau de pression voisin : 800 hPa ~2000 m, 700 hPa ~3000 m, 650 hPa ~3600 m)."""
    niv = v800 if alt <= 2300 else (v800 + v700) / 2 if alt < 2800 else v700 if alt <= 3200 else v650
    return max(v10, niv)
def neige_fourchette(cm_om, t):
    """Open-Meteo : 0,7 cm par mm d'eau. (bas, haut) selon la temperature ; ordres de grandeur."""
    eau = cm_om / 0.7
    lo, hi = (0.6, 0.9) if t is None or t > -1 else (0.8, 1.2) if t > -5 else (1.0, 1.5)
    return eau * lo, eau * hi
def kmh(v, unite):
    if v is None: return None
    u = (unite or "").lower().replace(" ", "")
    if u in ("ms-1", "m/s", "ms"): return v * 3.6
    if u in ("kmh", "km/h", "kmh-1"): return v
    raise ValueError(f"unite de vent inconnue : {unite!r}")
def bloc(nom, fn, etat):
    """Execute un bloc sans arreter les suivants."""
    try: fn(); etat[nom] = "ok"
    except Exception as e:
        etat[nom] = f"indisponible ({str(e)[:100] or type(e).__name__})"
        print(f"\n## {nom} : n.d. ({type(e).__name__} : {str(e)[:100]})\n")
def qualite_glace(tn, tx, redoux, brutal):
    if brutal: return "🔴 baisse brutale récente : glace possiblement sous tension"
    if redoux >= 3: return f"🔴 {redoux} nuits de suite sans gel : décollement possible"
    if tn > 0: return "🟠 pas de gel la nuit : glace qui s'humidifie"
    if tn < -10: return "🟠 glace froide et cassante"
    if tx <= 5: return "🟡 pas de choc thermique (ne dit rien de l'épaisseur)"
    return "🟡 doux le jour, gel la nuit : eau qui coule l'après-midi"
def refroidissement_brutal(H, i):
    """H = [(datetime, T)] horaire : >= 12 C perdus en 4 h ou >= 15 C en 18 h, et -5 C ou moins."""
    T = H[i][1]
    if T > -5: return False
    return (i >= 4 and H[i - 4][1] - T >= 12) or max(x[1] for x in H[max(0, i - 18):i + 1]) - T >= 15
