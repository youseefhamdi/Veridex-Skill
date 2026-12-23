![Veridex](docs/veridex-cinema.png)

[English](README.md) · [العربية](README.ar.md) · **Español** · [Français](README.fr.md) · [简体中文](README.zh-CN.md)

# Revisión de artículos científicos con agentes de IA

> La versión 0.1.7 incluye un modo opcional para revisar según la revista o conferencia, rastrear evidencias y reanudar sesiones. [Guía](veridex/PILOT.md) · [Resultados y límites](docs/validation.md)

La actualización comprueba referencias y cálculos y registra las versiones de las figuras. Para leer PDF se requiere Linux con libseccomp. En otras plataformas se admite texto verificado. Las revisiones asignadas están desactivadas. [0.1.7](INSTALL.md#local-plugin-pack) · [SHA256SUMS](SHA256SUMS)

Entrega a **Veridex** un PDF, un proyecto LaTeX o un borrador en Markdown. Tu asistente rastrea una afirmación desde el resumen hasta los datos, repite los cálculos y busca pruebas que puedan refutar su propia crítica.

**[Ver el vídeo de 30 segundos](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)** · **[Leer la revisión de ejemplo](examples/sample-review.md)** · **[Instalar](#install)** · [skills.sh](https://skills.sh/youseefhamdi/veridex-skill/veridex)

[![El resumen indica un 41 % y los resultados un 32 %. ¿Cuál es incorrecto?](docs/evidence-trail.svg)](examples/sample-review.md)

**Un revisor cuestiona el 32 %.** En el [estudio ficticio](examples/response-study.md), el agente encuentra a los mismos 32 estudiantes en ambas filas de la tabla 1. El denominador cambia de 100 inscritos a 78 evaluados. Ambas tasas son correctas. Hay que precisar la población en el resumen.

**Queda una duda.** El artículo indica *t*(50) = 0,83 y *p* = 0,002. La prueba bilateral da *p* ≈ 0,41. El agente detecta la discrepancia y solicita los resultados originales para aclarar qué cifra corregir.

[Leer la revisión de ejemplo](examples/sample-review.md) · [Ver resultados sin procesar](examples/checks.json) · [Table 1](examples/response-study.md#results)

## Cómo elige el agente el siguiente paso

Cada pregunta pendiente guía la lectura. Una diferencia entre tasas lleva al agente a consultar la población en Métodos. Para una figura, examina el panel, los ejes y el pie. Antes de redactar el informe, vuelve a las fuentes e intenta refutar cada crítica.

| Tarea | Qué pedir a Veridex |
| --- | --- |
| **Antes del envío** | Vincula la afirmación principal con las celdas de la tabla. Verifica unidades, tamaños muestrales e incertidumbre. |
| **Respuesta al revisor** | Busca pruebas a favor y en contra de la objeción y redacta una respuesta con citas. |
| **Tras la revisión** | Compara ambas versiones. ¿Qué solicitudes se han resuelto y cuáles requieren más datos? |

El informe se guarda en **`review.md`** y las pruebas y preguntas pendientes en **`review_log.json`**. Las sesiones públicas también registran los pasos en **`steps.md`**.

<details>
<summary><strong>Cómo funciona la revisión</strong></summary>

![Cómo funciona la revisión](docs/veridex-architecture.svg)

[Instrucciones](veridex/SKILL.md) · [Protocolo del asistente](veridex/HOST.md) · [Guía de evidencias](veridex/EVIDENCE.md) · [Comprobaciones científicas](veridex/SCIENCE.md)

</details>

## Seis disciplinas

El verificador experimental acertó en 45 de 48 afirmaciones sintéticas sobre 12 artículos. De 24 alertas, 23 fueron correctas. Se desconoce la precisión de las revisiones completas.

[![Seis disciplinas](docs/six-fields.png)](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields)

[Ver los resultados en 24 segundos](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields) · [Método y resultados](benchmarks/review_skill/six-field/README.md)

<a name="install"></a>

## Instalación rápida

Elige un solo método. Instala las dependencias una vez en el entorno del asistente con Python 3.11 o posterior. Los ejemplos locales requieren clonar el repositorio.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=2.3,<3"
```

Estos comandos requieren Node.js y npx. La opción `--global` instala la habilidad para tu cuenta en todos los proyectos. Abre una sesión nueva y pide al agente que cargue la habilidad `veridex`.

**Instalar para los cinco agentes · Codex, Claude Code, OpenCode, Hermes Agent, Pi Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent codex claude-code opencode hermes-agent pi
```

**[Actualizar la habilidad](INSTALL.md)** · [Plugin ZIP](veridex-plugins.zip)

```bash
npx skills@latest update veridex --global
```

<details>
<summary><strong>Instalar para un solo agente</strong></summary>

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

**Elegir otro agente de forma interactiva**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex
```

</details>

<details>
<summary><strong>Catálogos de complementos · Codex / Claude Code</strong></summary>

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
<summary><strong>Instalación manual y ejemplos</strong></summary>

Usa Python 3.11 o posterior en un entorno accesible para el asistente. Estos comandos suponen una primera instalación. Para Claude Code, cambia el destino a `~/.claude/skills/` en los dos últimos comandos.

```bash
git clone https://github.com/youseefhamdi/Veridex-Skill.git
cd Veridex-Skill
python3 -m pip install -r requirements.txt
mkdir -p "$HOME/.agents/skills"
cp -R veridex "$HOME/.agents/skills/"
```

[ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) · [Compact ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip)

</details>

## Prueba el ejemplo público

[![Ver con sonido · MP4](docs/veridex-cinema.gif)](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)

[Ver con sonido · MP4](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [Leer el estudio ficticio](examples/response-study.md) · [Descargar el ejemplo interactivo](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html) · [Transcripción en inglés](docs/film.md)

Abre una sesión nueva en el repositorio clonado. Si usaste npx, también puedes guardar [el estudio](examples/response-study.md) en tu espacio de trabajo y adaptar la ruta de la solicitud.

```text
Usa la habilidad veridex para revisar examples/response-study.md en español.
Comprueba las dos tasas en la tabla 1 y recalcula el valor p bilateral.
Cita las pruebas y propón una corrección y una pregunta para los autores.
```

<details>
<summary><strong>Prueba local sin modelo</strong></summary>

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

El primer comando señala dos discrepancias. El segundo comprueba tres objeciones predefinidas. Los tres veredictos son `insufficient`, incluso cuando el modelo sugiere `contradicted`. El cálculo correcto respalda el artículo y debilita la objeción.

[Ver resultados sin procesar](examples/checks.json) · [check_criticism.py → JSON](examples/objections.json)

</details>

<details>
<summary><strong>Ver los denominadores y las dos colas de la distribución</strong></summary>

![La prueba bilateral da p ≈ 0,41. El estudio indica 0,002.](docs/veridex-notes.svg)

**¿Respondió el 32 % o el 41 %?** En ambos casos respondieron los mismos 32 estudiantes. El análisis principal incluye a los 100 inscritos y el secundario a los 78 que completaron la evaluación. El resumen debe identificar al grupo.

En una prueba bilateral, *t*(50) = 0,83 implica *p* ≈ 0,41. El artículo indica 0,002. Pide los resultados originales antes de decidir qué cifra corregir.

</details>

## Colabora

Puedes traducir las guías, informar de errores reproducibles o añadir pruebas con datos ficticios. Evita incluir material confidencial en las incidencias y solicitudes de cambios.

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## Colaboradores

[OpenAI Codex](https://github.com/openai/codex) contribuyó a las herramientas de evaluación, las pruebas automatizadas, la documentación y el empaquetado de complementos.

## Autoría y licencia

Esta versión independiente adapta la habilidad original de ProReviewer y conserva su aviso de derechos de autor. [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [Aviso MIT original](veridex/THIRD_PARTY_NOTICES.txt)
