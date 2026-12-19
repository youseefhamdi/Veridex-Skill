![Veridex](docs/veridex-cinema.png)

[English](README.md) · [العربية](README.ar.md) · [Español](README.es.md) · **Français** · [简体中文](README.zh-CN.md)

# Veridex

**Retrouvez les sources d’une affirmation et vérifiez le bien-fondé d’une objection.** Veridex aide les assistants IA à relire des manuscrits en PDF, LaTeX et Markdown. Il relie les observations aux passages, tableaux et figures, puis consigne les questions ouvertes dans `review_log.json`.

## Installation rapide

Choisissez une seule méthode. Installez les dépendances une fois dans l’environnement de l’assistant avec Python 3.10 ou une version ultérieure. Les exemples locaux nécessitent une copie du dépôt.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=1.24"
```

**npx · [Agent Skills](https://skills.sh/)**

```bash
npx skills add youseefhamdi/Veridex-Skill --skill veridex
```

### Catalogues de plugins

**Codex**

```bash
codex plugin marketplace add https://github.com/youseefhamdi/Veridex-Skill.git
codex plugin add veridex@veridex-community
```

**Claude Code** · `/veridex:veridex`

```bash
claude plugin marketplace add https://github.com/youseefhamdi/Veridex-Skill.git
claude plugin install veridex@veridex-community
```

## Une relecture en 30 secondes

[![Voir la vidéo avec le son · MP4](docs/veridex-cinema.gif)](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)

[Voir la vidéo avec le son · MP4](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [Lire l’étude fictive](examples/response-study.md) · [Télécharger l’exemple interactif](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html)

**Le taux de réponse est-il de 32 % ou de 41 % ?** Les mêmes 32 étudiants ont répondu. L’analyse principale porte sur les 100 inscrits et l’analyse secondaire sur les 78 qui ont terminé l’évaluation. Le résumé doit préciser la population concernée.

Pour un test bilatéral, *t*(50) = 0,83 donne *p* ≈ 0,41. L’article indique 0,002. Demandez les résultats d’origine avant de choisir la valeur à corriger.

![Une relecture en 30 secondes](docs/veridex-notes.svg)

## Installation manuelle et exemples

Utilisez Python 3.10 ou une version ultérieure dans un environnement accessible à l’assistant. Ces commandes supposent une première installation. Pour Claude Code, remplacez la destination des deux dernières commandes par `~/.claude/skills/`.

```bash
git clone https://github.com/youseefhamdi/Veridex-Skill.git
cd Veridex-Skill
python3 -m pip install -r requirements.txt
mkdir -p "$HOME/.agents/skills"
cp -R veridex "$HOME/.agents/skills/"
```

Ouvrez une nouvelle session dans le dépôt cloné et collez la consigne suivante. L’assistant utilise votre session active et doit avoir accès au terminal et aux fichiers. Pour vérifier les figures, il doit pouvoir examiner des images.

```text
Utilise $veridex pour relire examples/response-study.md en français. Vérifie les deux taux dans le tableau 1, recalcule la valeur p bilatérale, cite les lignes pertinentes et propose une correction.
```

[ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) · [Compact ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip)

## Essai local sans modèle

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

La première commande signale deux écarts dans un extrait. La seconde teste trois objections prédéfinies. Les trois verdicts sont `insufficient`, même lorsque le modèle propose `contradicted`. Ici, le calcul correct confirme le résultat de l’article.

## Avant de partager un manuscrit

Commencez par l’étude fictive. Pour un manuscrit inédit ou confié pour évaluation, vérifiez les autorisations, les règles éditoriales et la durée de conservation des données. Le prestataire peut recevoir le texte. L’option `--confidential` ne chiffre pas les fichiers et ne bloque pas leur transmission par l’assistant. Protégez le manuscrit, les journaux et `review.md`. La décision finale revient à la personne chargée de la relecture.

## Déroulement de la relecture

![Déroulement de la relecture](docs/veridex-architecture.svg)

[Instructions](veridex/SKILL.md) · [Protocole de l’assistant](veridex/HOST.md) · [Guide des preuves](veridex/EVIDENCE.md) · [Vérifications scientifiques](veridex/SCIENCE.md)

## Contribuer

Les traductions, les signalements reproductibles et les tests sur données fictives sont les bienvenus. Gardez les documents confidentiels hors des tickets et des demandes de fusion.

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## Origine et licence

Cette version autonome adapte la compétence ProReviewer d’origine et conserve sa mention de droits d’auteur. [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [Notice MIT d’origine](veridex/THIRD_PARTY_NOTICES.txt)
