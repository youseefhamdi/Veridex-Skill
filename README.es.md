![Veridex](docs/veridex-cinema.png)

[English](README.md) · [العربية](README.ar.md) · **Español** · [Français](README.fr.md) · [简体中文](README.zh-CN.md)

# Veridex

**Rastrea cada afirmación hasta su fuente y comprueba las objeciones de los revisores.** Veridex es una habilidad para asistentes de IA que leen artículos en PDF, LaTeX y Markdown. Vincula los comentarios con pasajes, tablas y figuras, y registra las preguntas pendientes en `review_log.json`.

## Instalación rápida

Elige un solo método. Instala las dependencias una vez en el entorno del asistente con Python 3.10 o posterior. Los ejemplos locales requieren clonar el repositorio.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=1.24"
```

**npx · [Agent Skills](https://skills.sh/)**

```bash
npx skills add youseefhamdi/Veridex-Skill --skill veridex
```

### Catálogos de complementos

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

## Una revisión en 30 segundos

[![Ver con sonido · MP4](docs/veridex-cinema.gif)](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)

[Ver con sonido · MP4](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [Leer el estudio ficticio](examples/response-study.md) · [Descargar el ejemplo interactivo](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html)

**¿Respondió el 32 % o el 41 %?** En ambos casos respondieron los mismos 32 estudiantes. El análisis principal incluye a los 100 inscritos y el secundario a los 78 que completaron la evaluación. El resumen debe identificar al grupo.

En una prueba bilateral, *t*(50) = 0,83 implica *p* ≈ 0,41. El artículo indica 0,002. Pide los resultados originales antes de decidir qué cifra corregir.

![Una revisión en 30 segundos](docs/veridex-notes.svg)

## Instalación manual y ejemplos

Usa Python 3.10 o posterior en un entorno accesible para el asistente. Estos comandos suponen una primera instalación. Para Claude Code, cambia el destino a `~/.claude/skills/` en los dos últimos comandos.

```bash
git clone https://github.com/youseefhamdi/Veridex-Skill.git
cd Veridex-Skill
python3 -m pip install -r requirements.txt
mkdir -p "$HOME/.agents/skills"
cp -R veridex "$HOME/.agents/skills/"
```

Abre una nueva sesión en el repositorio clonado y pega esta solicitud. El asistente usa tu sesión activa y necesita acceso a los archivos y a la terminal. Para examinar figuras debe poder ver imágenes.

```text
Usa $veridex para revisar examples/response-study.md en español. Contrasta ambas tasas con la tabla 1, recalcula el valor p bilateral, cita las líneas relevantes y propón una corrección.
```

[ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) · [Compact ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip)

## Prueba local sin modelo

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

El primer comando señala dos discrepancias. El segundo comprueba tres objeciones predefinidas. Los tres veredictos son `insufficient`, incluso cuando el modelo sugiere `contradicted`. El cálculo correcto respalda el artículo y debilita la objeción.

## Antes de compartir un manuscrito

Empieza con el ejemplo ficticio. Para trabajos inéditos o revisiones por encargo, verifica los permisos, las normas editoriales y la política de conservación de datos. El proveedor puede recibir el texto. `--confidential` no cifra los archivos ni impide la transmisión por parte del asistente. Protege el manuscrito, los registros y `review.md`. La decisión final corresponde al revisor.

## Cómo funciona la revisión

![Cómo funciona la revisión](docs/veridex-architecture.svg)

[Instrucciones](veridex/SKILL.md) · [Protocolo del asistente](veridex/HOST.md) · [Guía de evidencias](veridex/EVIDENCE.md) · [Comprobaciones científicas](veridex/SCIENCE.md)

## Colabora

Puedes traducir las guías, informar de errores reproducibles o añadir pruebas con datos ficticios. Evita incluir material confidencial en las incidencias y solicitudes de cambios.

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## Autoría y licencia

Esta versión independiente adapta la habilidad original de ProReviewer y conserva su aviso de derechos de autor. [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [Aviso MIT original](veridex/THIRD_PARTY_NOTICES.txt)
