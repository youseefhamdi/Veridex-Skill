![Veridex](docs/veridex-cinema.png)

[English](README.md) · [العربية](README.ar.md) · [Español](README.es.md) · **Français** · [简体中文](README.zh-CN.md)

# Relecture d’articles scientifiques par un agent IA

> La version 0.1.6 inclut un mode facultatif adapté à la revue ou à la conférence, avec suivi des preuves et reprise de session. [Guide](veridex/PILOT.md) · [Résultats et limites](docs/validation.md)

Cette mise à jour vérifie les références et les calculs et conserve les versions des figures. La lecture des PDF exige Linux avec libseccomp. Ailleurs, utilisez une transcription vérifiée. Les évaluations sur invitation sont désactivées. [0.1.6](INSTALL.md#local-plugin-pack) · [SHA256SUMS](SHA256SUMS)

Confiez à **Veridex** un PDF, un projet LaTeX ou un brouillon Markdown. Votre assistant remonte du résumé aux données, refait les calculs et cherche ce qui pourrait invalider sa propre critique.

**[Voir la vidéo de 30 secondes](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)** · **[Lire l’exemple de rapport](examples/sample-review.md)** · **[Installer](#install)** · [skills.sh](https://skills.sh/youseefhamdi/veridex-skill/veridex)

[![Le résumé annonce 41 % et les résultats 32 %. Quel chiffre est faux ?](docs/evidence-trail.svg)](examples/sample-review.md)

**Un relecteur conteste le taux de 32 %.** Dans cette [étude fictive](examples/response-study.md), l’agent retrouve les mêmes 32 répondants dans les deux lignes du tableau 1. Le dénominateur passe de 100 inscrits à 78 participants évalués. Les deux taux sont valides. Il faut préciser la population dans le résumé.

**Une autre question reste ouverte.** L’article indique *t*(50) = 0,83 et *p* = 0,002. Le test bilatéral donne *p* ≈ 0,41. L’agent repère cet écart et demande les résultats d’origine pour déterminer la valeur à corriger.

[Lire l’exemple de rapport](examples/sample-review.md) · [Consulter les résultats bruts](examples/checks.json) · [Table 1](examples/response-study.md#results)

## Comment l’agent choisit la prochaine vérification

Chaque question en suspens oriente la lecture. Un écart entre deux taux conduit à examiner la population dans les méthodes. Pour une figure, l’agent vérifie le panneau, les axes et la légende. Avant de rédiger le rapport, il reprend les sources pour tenter de réfuter chaque critique.

| Étape | Exemple de consigne |
| --- | --- |
| **Avant soumission** | Relie la conclusion principale aux cellules du tableau. Vérifie les unités, les effectifs et l’incertitude. |
| **Réponse au relecteur** | Cherche les éléments qui étayent ou contredisent l’objection. Rédige une réponse avec des citations. |
| **Après révision** | Compare les deux versions. Quelles demandes ont été traitées et lesquelles nécessitent encore des données ? |

Le rapport figure dans **`review.md`**. Les éléments de preuve et questions en suspens se trouvent dans **`review_log.json`**. Les sessions publiques consignent aussi les étapes dans **`steps.md`**.

<details>
<summary><strong>Déroulement de la relecture</strong></summary>

![Déroulement de la relecture](docs/veridex-architecture.svg)

[Instructions](veridex/SKILL.md) · [Protocole de l’assistant](veridex/HOST.md) · [Guide des preuves](veridex/EVIDENCE.md) · [Vérifications scientifiques](veridex/SCIENCE.md)

</details>

## Six disciplines

Le vérificateur expérimental a correctement évalué 45 des 48 énoncés synthétiques tirés de 12 articles. Sur 24 alertes, 23 étaient justifiées. La précision des évaluations complètes reste inconnue.

[![Six disciplines](docs/six-fields.png)](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields)

[Voir les résultats en 24 secondes](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields) · [Méthode et résultats](benchmarks/review_skill/six-field/README.md)

<a name="install"></a>

## Installation rapide

Choisissez une seule méthode. Installez les dépendances une fois dans l’environnement de l’assistant avec Python 3.11 ou une version ultérieure. Les exemples locaux nécessitent une copie du dépôt.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=2.3,<3"
```

Ces commandes nécessitent Node.js et npx. L’option `--global` installe la compétence pour tous les projets de votre compte. Ouvrez une nouvelle session et demandez à l’agent de charger la compétence `veridex`.

**Installer pour les cinq agents · Codex, Claude Code, OpenCode, Hermes Agent, Pi Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent codex claude-code opencode hermes-agent pi
```

**[Mettre à jour la compétence](INSTALL.md)** · [Plugin ZIP](veridex-plugins.zip)

```bash
npx skills@latest update veridex --global
```

<details>
<summary><strong>Installer pour un seul agent</strong></summary>

**Codex**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent codex
```

**OpenCode**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent opencode
```

**Hermes Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent hermes-agent
```

**Pi Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent pi
```

**Claude Code**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent claude-code
```

**Choisir un autre agent en mode interactif**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex
```

</details>

<details>
<summary><strong>Catalogues de plugins · Codex / Claude Code</strong></summary>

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

</details>

<details>
<summary><strong>Installation manuelle et exemples</strong></summary>

Utilisez Python 3.11 ou une version ultérieure dans un environnement accessible à l’assistant. Ces commandes supposent une première installation. Pour Claude Code, remplacez la destination des deux dernières commandes par `~/.claude/skills/`.

```bash
git clone https://github.com/youseefhamdi/Veridex-Skill.git
cd Veridex-Skill
python3 -m pip install -r requirements.txt
mkdir -p "$HOME/.agents/skills"
cp -R veridex "$HOME/.agents/skills/"
```

[ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) · [Compact ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip)

</details>

## Essayer avec l’étude publique

[![Voir la vidéo avec le son · MP4](docs/veridex-cinema.gif)](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)

[Voir la vidéo avec le son · MP4](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [Lire l’étude fictive](examples/response-study.md) · [Télécharger l’exemple interactif](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html) · [Transcription en anglais](docs/film.md)

Ouvrez une nouvelle session dans le dépôt cloné. Avec npx, vous pouvez aussi enregistrer [l’étude](examples/response-study.md) dans votre espace de travail et adapter son chemin dans la consigne.

```text
Utilise la compétence veridex pour relire examples/response-study.md en français.
Vérifie les deux taux du tableau 1 et recalcule la valeur p bilatérale.
Cite les passages pertinents et propose une correction et une question aux auteurs.
```

<details>
<summary><strong>Essai local sans modèle</strong></summary>

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

La première commande signale deux écarts dans un extrait. La seconde teste trois objections prédéfinies. Les trois verdicts sont `insufficient`, même lorsque le modèle propose `contradicted`. Ici, le calcul correct confirme le résultat de l’article.

[Consulter les résultats bruts](examples/checks.json) · [check_criticism.py → JSON](examples/objections.json)

</details>

<details>
<summary><strong>Voir les dénominateurs et les deux queues de la distribution</strong></summary>

![Le test bilatéral donne p ≈ 0,41. L’étude indique 0,002.](docs/veridex-notes.svg)

**Le taux de réponse est-il de 32 % ou de 41 % ?** Les mêmes 32 étudiants ont répondu. L’analyse principale porte sur les 100 inscrits et l’analyse secondaire sur les 78 qui ont terminé l’évaluation. Le résumé doit préciser la population concernée.

Pour un test bilatéral, *t*(50) = 0,83 donne *p* ≈ 0,41. L’article indique 0,002. Demandez les résultats d’origine avant de choisir la valeur à corriger.

</details>

## Contribuer

Les traductions, les signalements reproductibles et les tests sur données fictives sont les bienvenus. Gardez les documents confidentiels hors des tickets et des demandes de fusion.

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## Contributeurs

[OpenAI Codex](https://github.com/openai/codex) a contribué aux outils d’évaluation, aux tests automatisés, à la documentation et à la création des paquets de plugins.

## Origine et licence

Cette version autonome adapte la compétence ProReviewer d’origine et conserve sa mention de droits d’auteur. [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [Notice MIT d’origine](veridex/THIRD_PARTY_NOTICES.txt)
