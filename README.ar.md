![Veridex](docs/veridex-cinema.png)

[English](README.md) · **العربية** · [Español](README.es.md) · [Français](README.fr.md) · [简体中文](README.zh-CN.md)

# Veridex

**تتبّع الدليل وراء كل ادعاء، واختبر مدى صحة اعتراض المراجع.** تساعد مهارة Veridex مساعدك الذكي على مراجعة ملفات PDF وLaTeX وMarkdown. تربط الملاحظات بالنصوص والجداول والأشكال، وتسجّل الأسئلة المفتوحة في ملف `review_log.json`.

## التثبيت السريع

اختر طريقة تثبيت واحدة. ثبّت مكتبات Python مرة واحدة في بيئة المساعد باستخدام الإصدار 3.10 أو أحدث. تحتاج الأمثلة المحلية أدناه إلى نسخة من المستودع.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=1.24"
```

**npx · [Agent Skills](https://skills.sh/)**

```bash
npx skills add youseefhamdi/Veridex-Skill --skill veridex
```

### متاجر الإضافات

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

## مراجعة في ٣٠ ثانية

[![شاهد الفيديو بالصوت](docs/veridex-cinema.gif)](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)

[شاهد الفيديو بالصوت](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [اقرأ الدراسة الافتراضية](examples/response-study.md) · [نزّل المثال التفاعلي](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html)

**هل نسبة الاستجابة ٣٢٪ أم ٤١٪؟** استجاب ٣٢ طالبًا. يشمل التحليل الأساسي جميع المسجّلين وعددهم ١٠٠، بينما يشمل التحليل الثانوي ٧٨ طالبًا أكملوا التقييم. يحتاج الملخّص إلى تحديد المجموعة المقصودة.

في الاختبار ثنائي الطرف، تعطي الإحصائية `t(50) = 0.83` قيمة `p ≈ .41`، بينما تذكر الدراسة `.002`. اطلب المخرجات الأصلية قبل تحديد الرقم الذي يحتاج إلى تصحيح.

![مراجعة في ٣٠ ثانية](docs/veridex-notes.svg)

## التثبيت اليدوي والأمثلة

استخدم Python بإصدار 3.10 أو أحدث في بيئة يستطيع المساعد الوصول إليها. الأوامر التالية للتثبيت الأول. لمستخدمي Claude Code، استبدل مسار التثبيت في الأمرين الأخيرين بـ `~/.claude/skills/`.

```bash
git clone https://github.com/youseefhamdi/Veridex-Skill.git
cd Veridex-Skill
python3 -m pip install -r requirements.txt
mkdir -p "$HOME/.agents/skills"
cp -R veridex "$HOME/.agents/skills/"
```

افتح جلسة جديدة داخل المستودع والصق الطلب التالي. تستخدم المهارة حساب المساعد المسجّل دخوله. يحتاج المساعد إلى صلاحية تشغيل الأوامر وقراءة الملفات، وإلى إمكانية عرض الصور لفحص الأشكال.

```text
استخدم $veridex لمراجعة examples/response-study.md بالعربية. تحقّق من النسبتين في الجدول الأول، وأعد حساب القيمة الاحتمالية للاختبار ثنائي الطرف، واذكر أسطر الدليل واقترح تعديلًا.
```

[ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) · [Compact ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip)

## جرّب الفحوص محليًا دون نموذج ذكاء اصطناعي

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

يكشف الأمر الأول اختلافين في مقتطف قصير. يختبر الثاني ثلاثة اعتراضات محددة مسبقًا. في الحالات الثلاث تكون الأدلة غير كافية لإثبات الاعتراض (`insufficient`)، حتى عندما يقترح النموذج وجود تناقض (`contradicted`). الحساب الصحيح هنا يدعم الدراسة.

## قبل مشاركة مخطوطة

ابدأ بالمثال الافتراضي. قبل فتح بحث غير منشور أو مكلّف بمراجعته، تحقّق من الإذن وسياسة جهة النشر وشروط الاحتفاظ بالبيانات. قد يصل النص إلى مزوّد المساعد. خيار `--confidential` لا يشفّر الملفات ولا يمنع إرسال النص عبر المساعد. احفظ المخطوطة والسجلات وتقرير `review.md` في مكان خاص. القرار النهائي للمراجع البشري.

## كيف تتم المراجعة

![كيف تتم المراجعة](docs/veridex-architecture.svg)

[تعليمات المهارة](veridex/SKILL.md) · [بروتوكول المساعد](veridex/HOST.md) · [دليل الأدلة](veridex/EVIDENCE.md) · [الفحوص العلمية](veridex/SCIENCE.md)

## شارك في التطوير

نرحّب بالترجمات وبلاغات الأخطاء القابلة للتكرار والاختبارات التي تستخدم بيانات افتراضية. تجنّب إرفاق أي مواد سرّية في البلاغات أو طلبات الدمج.

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## المصدر والترخيص

هذه نسخة مستقلة مطوّرة من مهارة ProReviewer الأصلية، مع الحفاظ على إشعار حقوق النشر. [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [نص ترخيص MIT الأصلي](veridex/THIRD_PARTY_NOTICES.txt)
