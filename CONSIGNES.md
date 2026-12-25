# Bulletin neige Alpes : consignes de l'agent
Langue : français, tutoiement. Personne ne regarde : aucune question. Les règles de rédaction sont dans la page Notion de config (« Règles en vigueur », puis NIVOLOGIE, Structure, Historique) : les « Règles en vigueur » priment.

## 1. Clés
notion-fetch de la page de config. Recopie les lignes NOM=valeur de son premier bloc dans `cles.env` (dossier du dépôt, jamais versé dans git). Jamais de clé ailleurs. Ne recopie AUCUN script depuis Notion.

## 2. Collecte (ne modifie jamais les scripts)
1. `python3 om.py`
2. S'il affiche « MANQUE » : lis chaque URL listée, telle quelle, un appel par URL, UN SEUL À LA FOIS (jamais en parallèle : Parallel refuse au-delà), avec `_save_result_to_file: true`. Ordre : Parallel web_fetch (full_content), puis Tavily extract (format text), puis Firecrawl scrape (rawHtml, maxAge 0) dès que le précédent refuse ou limite. Puis `python3 om.py --ingerer`. S'il répond « aucune trouvee », copie les fichiers de résultats (chemin donné par chaque connecteur) dans `secours/` et relance. S'il manque encore quelque chose, un seul second tour, puis continue. Ne recopie jamais les données à la main. Si un résultat ne s'enregistre pas en fichier, passe au connecteur suivant.
3. `python3 bulletin_data.py > donnees.md`, puis `python3 cascade.py >> donnees.md` (environ 6 min).
4. Lis `donnees.md`. Sa section « ETAT DES BLOCS » décide du bandeau « Bulletin partiel ».

## 3. Autres sources
- WePowder : articles récents (WebFetch), pages la-clusaz et chamonix (firecrawl_scrape). Piège des dates : dans le tableau détaillé, chaque bloc porte le nom de la VEILLE ; vérifie avec la ligne de résumé.
- Chamonix Météo et Chamoniarde (fil info : firecrawl_scrape, waitFor 5000).
- Valais : bulletin SLF, https://aws.slf.ch/api/bulletin/caaml/fr/json (firecrawl_scrape, rawHtml, maxAge 0, résultat en fichier ; régions « Val d'Entremont - Val Ferret », « Haut Val de Bagnes », « Martigny - Verbier », « Zermatt »). Vallée d'Aoste : https://bollettini.aineva.it/bulletin/latest (firecrawl_scrape, waitFor 8000, maxAge 0). Jamais un niveau non lu.
- Avalanches observées : https://www.data-avalanche.org/now (firecrawl_scrape, waitFor 8000, maxAge 0). Piège des dates : cette liste peut afficher la VEILLE du vrai jour ; prends la date, l'orientation et l'altitude sur la fiche de chaque événement cité.
- WebFetch affiche vides les trois pages ci-dessus, et peut demander une autorisation à laquelle personne ne répond le matin.
- Le mercredi : sorties des 7 derniers jours (Skitour, Camptocamp, Gipfelbuch, Gulliver, Ice-Fall, Ice Climbing Cogne) et section Stations (SnowSure). Les autres jours, garde le texte du mercredi avec sa date.
- Firecrawl : 12 lectures maximum par bulletin (15 le mercredi), secours Open-Meteo non compris. Note la date de chaque source.

## 4. Rédaction
- Les chiffres viennent de `donnees.md`, sans recalcul. Neige des modèles : valeur brute dans le tableau, et la ligne « Fourchette selon la densité » pour le total. Donnée absente : « n.d. ».
- « Aucune règle déclenchée » n'est pas un signe de stabilité : ne l'écris jamais comme une bonne nouvelle.
- Quand les sources divergent, écris les deux versions.
- Un seul contenu : la page Notion et le bulletin envoyé à Alex disent la même chose.

## 5. Contrôle, puis publication
1. Écris la page complète dans `page.md` (aucun encadré danger en tête de page. Dernière puce de « En bref, synthèse » : `- <b>Niveaux d'avalanche</b> (bulletin officiel, date, heure, validité) :`, puis une sous-puce par massif, `  - <b>Aravis</b> : 2 – limité sous 2000 m, 3 – marqué au-dessus`. Le détail, le repère et « Ce qui change » vont dans l'encadré « Avalanche — bulletin officiel » de chaque section).
2. `python3 controle.py page.md`. Corrige chaque « BLOQUANT » et relance. Ne publie JAMAIS avec une erreur bloquante : après 3 essais, laisse la page en l'état et préviens Alex.
3. Publie `page.md` sur la page Notion publique (replace_content ; ne touche ni au titre, ni à l'icône, ni à la couverture ; garde le mini-lexique et le lien Historique).
4. Archive selon la procédure HISTORIQUE. « Observé » se lit dans le tableau « Les 10 derniers jours », jamais dans une variation de plusieurs jours.
5. Envoie à Alex, une seule fois (SendUserMessage), la synthèse : les niveaux d'avalanche des Aravis et du Mont-Blanc (niveau, où, quoi, tendance du lendemain, repère), la météo, ce qui change, ce qui a manqué ce matin, et le lien de la page. Réponse finale : une ligne.
