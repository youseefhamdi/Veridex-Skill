![Veridex](docs/veridex-cinema.png)

[English](README.md) · **العربية** · [Español](README.es.md) · [Français](README.fr.md) · [简体中文](README.zh-CN.md)

# مراجعة الأوراق العلمية باستخدام وكيل ذكي

> الإصدار 0.1.7 يتضمن مراجعة اختيارية وفق متطلبات جهة النشر، وتتبّع الأدلة واستئناف العمل. [دليل الاستخدام](veridex/PILOT.md) · [نتائج التقييم وحدودها](docs/validation.md)

تتحقق النسخة الجديدة من المراجع والحسابات وتربط الأدلة بإصدارات الأشكال. تتطلب قراءة PDF نظام Linux ومكتبة libseccomp. يمكن استخدام نص مُراجَع على الأنظمة الأخرى. المراجعات المُسنَدة معطلة. [0.1.7](INSTALL.md#local-plugin-pack) · [SHA256SUMS](SHA256SUMS)

أعطِ **Veridex** مسوّدة بصيغة PDF أو LaTeX أو Markdown. يتتبّع مساعدك الذكي الادعاء من الملخّص إلى البيانات، ويعيد الحساب، ثم يبحث عن دليل قد يدحض اعتراضه.

**[شاهد العرض في ٣٠ ثانية](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)** · **[اقرأ نموذج المراجعة](examples/sample-review.md)** · **[التثبيت](#install)** · [skills.sh](https://skills.sh/youseefhamdi/veridex-skill/veridex)

[![يذكر الملخّص ٤١٪ والنتائج ٣٢٪. أيهما خطأ؟](docs/evidence-trail.svg)](examples/sample-review.md)

**يعتقد المراجع أن نسبة ٣٢٪ خاطئة.** في [الدراسة الافتراضية](examples/response-study.md) يجد الوكيل ٣٢ مستجيبًا في صفّي الجدول الأول. يتغيّر المقام من ١٠٠ طالب مسجّل إلى ٧٨ أكملوا التقييم. النسبتان صحيحتان، ويحتاج الملخّص إلى تحديد المجموعة.

**تبقى مسألة أخرى مفتوحة.** تذكر الدراسة `t(50) = 0.83` و`p = .002`، بينما يعطي الاختبار ثنائي الطرف `p ≈ .41`. يكشف الوكيل التعارض ويطلب مخرجات التحليل الأصلية لتحديد الرقم الذي يحتاج إلى تصحيح.

[اقرأ نموذج المراجعة](examples/sample-review.md) · [افحص النتائج الخام](examples/checks.json) · [Table 1](examples/response-study.md#results)

## كيف يختار الوكيل خطوته التالية؟

كل سؤال مفتوح يوجّه القراءة. عند اختلاف النسب يرجع الوكيل إلى تعريف العيّنة في المنهجية. وعند فحص شكل يراجع اللوحة والمحاور والتعليق. قبل كتابة التقرير، يعيد فتح المصادر ويحاول دحض كل انتقاد.

| المهمة | طلب يمكنك توجيهه إلى Veridex |
| --- | --- |
| **قبل التقديم** | اربط الادعاء الأساسي بخلايا الجدول وتحقّق من الوحدات وحجم العيّنة وعدم اليقين. |
| **الرد على المراجع** | ابحث عن أقوى دليل يؤيّد الاعتراض وآخر ينفيه، واقترح ردًا موثّقًا. |
| **بعد التعديل** | قارن النسختين. ما الطلبات التي عولجت وما الذي ما زال يحتاج إلى بيانات؟ |

بعد المراجعة، اقرأ التقرير في **`review.md`** وتتبّع الأدلة والأسئلة المفتوحة في **`review_log.json`**. تسجّل الجلسات العامة الخطوات أيضًا في **`steps.md`**.

<details>
<summary><strong>كيف تتم المراجعة</strong></summary>

![كيف تتم المراجعة](docs/veridex-architecture.svg)

[تعليمات المهارة](veridex/SKILL.md) · [بروتوكول المساعد](veridex/HOST.md) · [دليل الأدلة](veridex/EVIDENCE.md) · [الفحوص العلمية](veridex/SCIENCE.md)

</details>

## تجربة في ستة مجالات

أصاب الفاحص التجريبي في ٤٥ من ٤٨ حالة مصطنعة مبنية على ١٢ ورقة. صحّ ٢٣ من ٢٤ تنبيهًا. لم تُقَس دقة مراجعة أوراق كاملة.

[![تجربة في ستة مجالات](docs/six-fields.png)](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields)

[شاهد النتائج في ٢٤ ثانية](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields) · [المنهج والنتائج](benchmarks/review_skill/six-field/README.md)

<a name="install"></a>

## التثبيت السريع

اختر طريقة تثبيت واحدة. ثبّت مكتبات Python مرة واحدة في بيئة المساعد باستخدام الإصدار 3.11 أو أحدث. تحتاج الأمثلة المحلية أدناه إلى نسخة من المستودع.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=2.3,<3"
```

تتطلّب هذه الأوامر Node.js وnpx. يثبّت الخيار `--global` المهارة لحسابك في جميع المشاريع. افتح جلسة جديدة واطلب من الوكيل تحميل مهارة `veridex`.

**تثبيت المهارة للوكلاء الخمسة · Codex, Claude Code, OpenCode, Hermes Agent, Pi Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent codex claude-code opencode hermes-agent pi
```

**[تحديث المهارة](INSTALL.md)** · [Plugin ZIP](veridex-plugins.zip)

```bash
npx skills@latest update veridex --global
```

<details>
<summary><strong>تثبيت المهارة لوكيل واحد</strong></summary>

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

**اختيار وكيل آخر تفاعليًا**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex
```

</details>

<details>
<summary><strong>متاجر الإضافات · Codex / Claude Code</strong></summary>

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
<summary><strong>التثبيت اليدوي والأمثلة</strong></summary>

استخدم Python بإصدار 3.11 أو أحدث في بيئة يستطيع المساعد الوصول إليها. الأوامر التالية للتثبيت الأول. لمستخدمي Claude Code، استبدل مسار التثبيت في الأمرين الأخيرين بـ `~/.claude/skills/`.

```bash
git clone https://github.com/youseefhamdi/Veridex-Skill.git
cd Veridex-Skill
python3 -m pip install -r requirements.txt
mkdir -p "$HOME/.agents/skills"
cp -R veridex "$HOME/.agents/skills/"
```

[ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) · [Compact ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip)

</details>

## جرّب المهارة على الدراسة المتاحة للجميع

[![شاهد الفيديو بالصوت](docs/veridex-cinema.gif)](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)

[شاهد الفيديو بالصوت](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [اقرأ الدراسة الافتراضية](examples/response-study.md) · [نزّل المثال التفاعلي](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html) · [نص الفيديو بالإنجليزية](docs/film.md)

افتح جلسة جديدة في المستودع بعد استنساخه. إن ثبّتّ المهارة عبر npx، يمكنك حفظ [الدراسة](examples/response-study.md) في مساحة العمل وتعديل المسار في الطلب.

```text
استخدم مهارة veridex لمراجعة examples/response-study.md بالعربية.
راجع النسبتين في الجدول الأول وأعد حساب القيمة الاحتمالية للاختبار ثنائي الطرف.
اقتبس الدليل واقترح تعديلًا وسؤالًا للمؤلفين.
```

<details>
<summary><strong>جرّب الفحوص محليًا دون نموذج ذكاء اصطناعي</strong></summary>

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

يكشف الأمر الأول اختلافين في مقتطف قصير. يختبر الثاني ثلاثة اعتراضات محددة مسبقًا. في الحالات الثلاث تكون الأدلة غير كافية لإثبات الاعتراض (`insufficient`)، حتى عندما يقترح النموذج وجود تناقض (`contradicted`). الحساب الصحيح هنا يدعم الدراسة.

[افحص النتائج الخام](examples/checks.json) · [check_criticism.py → JSON](examples/objections.json)

</details>

<details>
<summary><strong>شاهد المجموعتين وطرفي التوزيع</strong></summary>

![القيمة الاحتمالية للاختبار ثنائي الطرف نحو ٠٫٤١، بينما تذكر الدراسة ٠٫٠٠٢.](docs/veridex-notes.svg)

**هل نسبة الاستجابة ٣٢٪ أم ٤١٪؟** استجاب ٣٢ طالبًا. يشمل التحليل الأساسي جميع المسجّلين وعددهم ١٠٠، بينما يشمل التحليل الثانوي ٧٨ طالبًا أكملوا التقييم. يحتاج الملخّص إلى تحديد المجموعة المقصودة.

في الاختبار ثنائي الطرف، تعطي الإحصائية `t(50) = 0.83` قيمة `p ≈ .41`، بينما تذكر الدراسة `.002`. اطلب المخرجات الأصلية قبل تحديد الرقم الذي يحتاج إلى تصحيح.

</details>

## شارك في التطوير

نرحّب بالترجمات وبلاغات الأخطاء القابلة للتكرار والاختبارات التي تستخدم بيانات افتراضية. تجنّب إرفاق أي مواد سرّية في البلاغات أو طلبات الدمج.

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## المساهمون

ساهم [OpenAI Codex](https://github.com/openai/codex) في تطوير أدوات التقييم والاختبارات الآلية وإعداد التوثيق وحزم الإضافات.

## المصدر والترخيص

هذه نسخة مستقلة مطوّرة من مهارة ProReviewer الأصلية، مع الحفاظ على إشعار حقوق النشر. [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [نص ترخيص MIT الأصلي](veridex/THIRD_PARTY_NOTICES.txt)
