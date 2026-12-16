# Trombinoscope

Application de bureau et site local pour créer et gérer des trombinoscopes.
Le dépôt contient les sources, les tests et les fichiers nécessaires pour
lancer l’application web.

## Prérequis

- Windows 10 ou plus récent
- [uv](https://docs.astral.sh/uv/getting-started/installation/)

`uv` installe automatiquement la version de Python et les dépendances définies
par le projet lors du premier lancement.

## Démarrer l’application web

Après avoir téléchargé ou cloné le dépôt :

1. Double-clique sur `lancer.bat`, ou ouvre un terminal dans le dossier du
   projet et exécute :

   ```powershell
   uv run --locked python web_app.py
   ```

2. Ouvre <http://127.0.0.1:5000> dans ton navigateur.

Au premier démarrage, ouvre **Configurer l’administration** et choisis un mot
de passe d’au moins 10 caractères. La première configuration doit être faite
sur l’ordinateur qui exécute l’application. Une classe de démonstration est
créée avec des fiches et des avatars neutres ; tu peux les modifier ou les
supprimer depuis **Administration**.
Les photos JPG et PNG sont limitées à 5 Mo.

Le serveur écoute uniquement sur l’ordinateur local ; il ne publie pas le site
sur Internet. Les données SQLite, la clé de session et les photos importées
sont conservées localement dans `instance/` et `static/uploads/`, et ne sont
pas incluses dans le dépôt. Les photos de personnes utilisées sur la machine de
développement ne sont pas publiées ; un avatar neutre est fourni à la place.

## Application de bureau

Pour ouvrir l’application de bureau depuis les sources :

```powershell
uv run --locked python main.py
```

## Tests

```powershell
uv run --locked python -m pytest
```

## Fonctionnalités

- Création et gestion des classes et des fiches élèves
- Import et recadrage de photos dans l’application de bureau
- Recherche et tri des élèves dans l’application web
- Export PDF et gestion locale des données
