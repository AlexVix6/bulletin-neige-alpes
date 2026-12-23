# Bulletin neige Alpes
Code de l'agent « Bulletin neige Alpes ». Aucune clé ici : elles restent dans la page Notion privée et passent par `cles.env` (ignoré par git).

| Fichier | Rôle |
|---|---|
| `CONSIGNES.md` | ce que l'agent fait, étape par étape |
| `om.py` | accès Open-Meteo et secours par connecteur web |
| `bulletin_data.py` | bulletin avalanche, stations, modèles, Meteoblue, lecture nivologique |
| `cascade.py` | faits thermiques pour la cascade de glace |
| `controle.py` | contrôle de la page avant publication |
| `correctifs.py`, `points.py` | fonctions testées ; massifs, stations et spots |
| `test_bulletin.py` | tests (`python3 om.py` d'abord, puis `python3 test_bulletin.py`) |
