# eta_preflight — فحص مسبق للفاتورة قبل ما تتبعت للضريبة (ETA)

موديول لأودو 19 بيفحص فاتورة العميل (وكمان إشعار الدائن/المدين) قبل ما تتأكد وتتبعت لمنظومة الفاتورة الإلكترونية المصرية، وبيقولك بالعربي والإنجليزي الواضح: إيه اللي ناقص، وإيه اللي تعمله بالظبط. لو فيه حاجة ناقصة والوضع «منع»، الفاتورة مش هتتقفل ومش هتتبعت، بدل ما الضريبة ترفضها.

## 1) المميزات

1. **زر «Pre-flight check»** في فاتورة العميل: بيفتح تقرير فيه كل الفحوصات، اللي عدّى واللي فشل، وسبب الفشل وإيه اللي تعمله.
2. **فحص جماعي:** اختار كذا فاتورة من قائمة الفواتير ← Actions ← «Pre-flight check (ETA)»، والتقرير بيجمعهم كلهم في شاشة واحدة لكل فاتورة.
3. **وضعين:** «Block the invoice» (الافتراضي) أو «Warn only».
   - **Block:** الفاتورة اللي فيها مشكلة مانعة مينفعش تتأكد (Confirm) ولا تتبعت للـ ETA، وبتطلع رسالة فيها المشاكل.
   - **Warn:** الفاتورة بتتأكد عادي، والمشاكل بتتسجل في الـ chatter كتحذير.
4. **بيتكامل مع `l10n_eg_edi_eta`** لو متثبت: بيقرأ إعدادات الفرع والكود الضريبي ووحدات القياس وأكواد الضريبة، وبيبني نفس ملف JSON اللي أودو هيبعته ويتأكد إن كل الحقول الإلزامية موجودة.
5. **بيشتغل من غير `l10n_eg_edi_eta`** على أودو 19 عادي فيه تطبيق المحاسبة بس (الفحوصات الخاصة بالضريبة المصرية بتظهر «Not checked» والباقي بيفحص عادي).
6. **مش بيلمس الفاتورة السليمة:** لو كل الفحوصات عدّت، الفاتورة بتتأكد وتتبعت زي العادي بالظبط.

---

## 2) التثبيت

1. من أودو: **Apps ← Update Apps List**، بعدين دوّر على «ETA Invoice Pre-flight Check» وثبّته.
2. الموديول بيعتمد على `account` و`account_edi` (الاتنين من أودو الأساسي). `l10n_eg_edi_eta` اختياري.

## 3) الإعداد

**Accounting ← Configuration ← Settings ← قسم «ETA Pre-flight Check»**

| الإعداد | القيمة الافتراضية | المعنى |
|---|---|---|
| Pre-flight check mode | Block the invoice | منع تأكيد/إرسال الفاتورة لو فيه مشكلة مانعة |
|  | Warn only | تسجيل المشاكل في الـ chatter والمتابعة |
| Pre-flight check scope | Egyptian invoices only | الفحص بيشتغل على الفواتير اللي الشركة/اليومية بتاعتها في مصر |
|  | All customer invoices | الفحص على كل فواتير العملاء في الشركة |

الفحص بيشتغل على **فواتير العملاء وإشعارات الدائن والمدين** بس (`out_invoice` / `out_refund`). فواتير الموردين مش بتتفحص.

---

## 4) طريقة الاستخدام

- **فاتورة واحدة:** افتح الفاتورة ← زر **Pre-flight check** فوق ← شاشة التقرير:
  - شريط أحمر/أصفر فيه ملخص، وعدد الفحوصات الفاشلة والتحذيرات واللي عدّى واللي مش بيتفحص.
  - تَب «Problems»: المشاكل بس، وكل سطر فيه: اسم الفحص، النتيجة، اللي الفحص لقاه، وإيه اللي تعمله.
  - تَب «All checks»: كل الفحوصات بما فيها اللي عدّت.
- **كذا فاتورة:** من قائمة الفواتير علّم على الفواتير ← **Actions ← Pre-flight check (ETA)**.
- **المنع:** لو الوضع Block وفيه مشكلة، هتظهر رسالة عند الضغط على Confirm فيها المشاكل، والفاتورة بتفضل Draft.

---

## 5) القواعد اللي بيفحصها (والمصدر)

كل قاعدة مبنية على مصدر رسمي، مش على تخمين:

- **مخطط المستند الرسمي من ETA** (Egyptian eInvoicing & eReceipt SDK — Invoice v1.0 / Credit Note v1.0 / Export Invoice v1.0): الحقول الإلزامية، أنواع المستند، تنسيق الأرقام، قواعد الخصم والكميات.
- **كود أودو نفسه `l10n_eg_edi_eta`**: الدالة `_check_move_configuration` (اللي أودو بيستخدمها لمنع الإرسال) والدالة `_l10n_eg_eta_prepare_eta_invoice` (اللي بتبني ملف JSON) — يعني بنفحص نفس الحقول اللي أودو محتاجها فعلًا.
- **توثيق أودو 19 — Egypt Fiscal Localization** (الفرع لازم يكون Company وعليه عنوان وكود ضريبي، Branch ID = 0 لو فرع واحد، أكواد GS1/EGS للمنتجات...).

### بيانات المُصدر (الشركة / الفرع)

| الفحص | بيفشل امتى | المصدر |
|---|---|---|
| Issuer name | اسم الشركة/الفرع فاضي | مخطط ETA: `issuer.name` إلزامي |
| Company tax ID | الكود الضريبي فاضي، أو مش 9 أرقام | مخطط ETA: `issuer.id` = رقم التسجيل |
| Issuer address | الدولة/المحافظة/المدينة/الشارع/رقم المبنى ناقص، أو الدولة مش EG | مخطط ETA: `issuer.address` إلزامي و`country` لازم EG |
| Journal ETA settings | الفرع أو ETA Branch ID أو ETA Activity Code ناقص في اليومية | توثيق أودو + `taxpayerActivityCode` و`branchID` في مخطط ETA |
| Branch is a company | جهة الاتصال المختارة كفرع مش Company | توثيق أودو: الفرع لازم يكون Company |

### بيانات الفاتورة

| الفحص | بيفشل امتى | المصدر |
|---|---|---|
| Document type | نوع المستند مش فاتورة/إشعار | `documentType` = i / c / d |
| Invoice date | تاريخ الفاتورة فاضي | `dateTimeIssued` إلزامي |
| Invoice date is not in the future | التاريخ بعد النهاردة | ETA: «Date and time cannot be in future» |
| Invoice number | رقم الفاتورة فاضي أو «/» (بعد التأكيد) | `internalId` إلزامي |
| Invoice number is unique | فيه مستند تاني بنفس الرقم (تحذير) | `internalId` لازم يميز المستند |
| Currency and exchange rate | العملة مش EGP ومفيش سعر صرف | `unitValue.currencyExchangeRate` إلزامي لو العملة مش EGP |
| Invoice total | إجمالي الفاتورة صفر | ETA بيرفض مستند فاضي |

### سطور الفاتورة

| الفحص | بيفشل امتى | المصدر |
|---|---|---|
| At least one invoice line | مفيش سطر منتج | «Needs to have at least one invoice line» |
| Line descriptions | سطر من غير وصف | `description` إلزامي |
| Line quantities | كمية ≤ 0 | «Number should be larger than 0» |
| Line unit prices | سعر الوحدة صفر (تحذير) | عادةً خطأ إدخال |
| Line discounts | خصم أقل من 0 أو أكبر من 100 | «Must be from 0 to 100» |
| Unit of measure code | وحدة القياس من غير ETA Unit Code | `unitType` من جدول الوحدات الرسمي |
| Product EGS/GS1 code | المنتج من غير Barcode أو ETA Item Code | `itemCode` إلزامي، و`itemType` GS1/EGS |
| Product code format | الكود مش رقمي 8–14 رقم (تحذير) | أكواد GS1/EGS رقمية |
| Tax ETA code | ضريبة من غير ETA Code أو الكود بصيغة غلط | `taxType` + `subType` من جدول أنواع الضرائب |
| Taxes on the document | مفيش أي ضريبة على السطور | `taxTotals` مطلوب (للمعفى استخدم كود T1_V003) |

### بيانات العميل (المستلم)

| الفحص | بيفشل امتى | المصدر |
|---|---|---|
| Customer | مفيش عميل | `receiver` إلزامي |
| Customer name | الاسم فاضي | `receiver.name` إلزامي |
| Customer address | الدولة/المحافظة/المدينة/الشارع/رقم المبنى ناقص | `receiver.address` إلزامي |
| Customer tax ID | الرقم الضريبي ناقص وهو مطلوب (شركة، أو أجنبي، أو المبلغ أكبر من حد الإعفاء) | مخطط ETA + حد الإعفاء في أودو |
| Customer tax ID format | شركة ومش 9 أرقام، أو فرد ومش 14 رقم (تحذير) | رقم التسجيل 9 أرقام، الرقم القومي 14 |
| Customer is not the issuer | رقم العميل = رقم الشركة | «Receiver and issuer cannot be the same» |

### التصدير والإشعارات

| الفحص | بيفشل امتى | المصدر |
|---|---|---|
| Delivery date (export) | فاتورة تصدير من غير تاريخ تسليم | فحص أودو نفسه `_l10n_eg_eta_check_export_configuration` |
| Product weight (export) | منتج استهلاكي وزنه صفر في فاتورة تصدير | نفس المصدر |
| Credit note origin | إشعار دائن مش مربوط بالفاتورة الأصلية | ETA: الإشعار لازم يعدّل مستند مرجعي |
| Credit note reference | الفاتورة الأصلية لسه ما اتبعتتش للـ ETA (تحذير) | `references` في مخطط الإشعار |

### ملف الـ ETA نفسه

| الفحص | بيفشل امتى | المصدر |
|---|---|---|
| ETA document generation | أودو مش قادر يبني JSON (مثلاً منتج من غير كود) | استدعاء فعلي لـ `_l10n_eg_eta_prepare_eta_invoice` |
| ETA document fields | أي حقل إلزامي في JSON فاضي (issuer/receiver/lines/taxTotals/…) | مخطط ETA v1.0 |
| ETA document totals | إجمالي المستند مختلف عن إجمالي الفاتورة (تحذير) | مقارنة الـ JSON بالفاتورة |

**ملاحظة مهمة:** لما `l10n_eg_edi_eta` يكون متثبت، أودو نفسه بيمنع تأكيد الفواتير اللي بيانات العميل/المنتج فيها ناقصة (رسالة «Invalid invoice configuration»). الموديول ده بيضيف فوق ده: تقرير واضح بكل فحص، فحص جماعي، وفحوصات أودو ما بيعملهاش (تاريخ في المستقبل، تكرار الرقم، تنسيق الأكواد، الإجماليات، مرجع الإشعار، رقم ضريبي بصيغة غلط...). عشان كده وضع «Warn only» بيبان أكتر في الحالات دي.

---

## 6) إزاي تختبره بنفسك (5 دقايق)

1. **فاتورة سليمة:** عميل شركة عليه Tax ID (9 أرقام) وعنوان كامل (محافظة، مدينة، شارع، رقم مبنى)، منتج عليه Barcode، وحدة قياس عليها ETA Unit Code، ضريبة 14% بكود T1_V009، واليومية عليها فرع و ETA Branch ID و Activity Code ← اضغط Pre-flight check: كل حاجة Passed، وبعدين Confirm عادي.
2. **عميل من غير رقم ضريبي:** اعمل عميل Company من غير Tax ID ← Pre-flight check: «Customer tax ID» فشل ← Confirm: بيتوقف برسالة.
3. **منتج من غير كود:** منتج من غير Barcode ولا ETA Item Code ← «Product EGS/GS1 code» فشل.
4. **وحدة قياس من غير كود:** وحدة قياس من غير ETA Unit Code ← «Unit of measure code» فشل.
5. **تاريخ في المستقبل:** فاتورة بتاريخ بعد النهاردة ← فشل (وده فحص الموديول مش أودو).
6. **الوضع Warn:** غيّر الوضع من الإعدادات لـ Warn only، وكرر رقم 5 ← الفاتورة بتتأكد، وفيه رسالة تحذير في الـ chatter.
7. **فحص جماعي:** علّم على 3 فواتير من القائمة ← Actions ← Pre-flight check (ETA).

### اختبارات أودو الآلية

الموديول فيه اختبارات في `tests/test_preflight.py` (11 اختبار). التشغيل:

```bash
odoo-bin -d <db> -u eta_preflight --test-enable --test-tags /eta_preflight --stop-after-init
```

النتيجة على قاعدة فيها `l10n_eg_edi_eta`: **0 failed, 0 errors**.
وعلى قاعدة أودو 19 عادية من غير `l10n_eg_edi_eta`: **0 failed, 0 errors** (اختباران بيتخطوا لأنهم محتاجين الموديول المصري).

---

## 7) ملاحظات وحدود

- الفحص بيشتغل وقت **التأكيد** ووقت **الإرسال** (زر المعالجة/التوقيع) — مش بيشتغل تلقائي على كل حفظ، عشان ما يبطّأش الشغل.
- بناء ملف JSON بيتم أثناء الفحص عشان نتأكد إن أودو يقدر يبنيه؛ ده بيزود جزء من الثانية لكل فاتورة.
- الفحص مش بيتصل بالإنترنت ولا بمنصة الضريبة: كل حاجة محلية.
- قواعد ETA بتتغير؛ القواعد هنا مبنية على مخطط v1.0 المنشور في SDK الضريبة (آخر تحديث للموقع 2022-12-08) وعلى كود أودو 19. لو الضريبة غيّرت المتطلبات، التعديل بيكون في `models/eta_preflight_engine.py` (قائمة `RULES` + الدوال).

## 8) المصادر

- Egyptian eInvoicing & eReceipt SDK (ETA): https://sdk.invoicing.eta.gov.eg/
- Invoice v1.0 structure: https://sdk.invoicing.eta.gov.eg/documents/invoice-v1-0/
- Credit Note v1.0: https://sdk.invoicing.eta.gov.eg/documents/credit-note-v1-0/
- Tax types: https://sdk.invoicing.eta.gov.eg/codes/tax-types/ — Unit types: https://sdk.invoicing.eta.gov.eg/codes/unit-types/
- Odoo 19 — Egypt fiscal localization: https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations/egypt.html
- كود أودو: `odoo/addons/l10n_eg_edi_eta/models/account_edi_format.py` و`account_move.py`
