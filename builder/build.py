# -*- coding: utf-8 -*-
"""مولّد نظام تحليل المتقدمين — صناع الحياة / فريق IT المركزي.
يقرأ الدفاتر data1..data7 وينتج ملفات HTML منظمة في output/.
لا يعدّل ملف البيانات الأصلي.
"""
import html
import json
import pathlib
import re
import sys
from collections import Counter, defaultdict

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
OUT = ROOT / "output"
(OUT / "applicants").mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(HERE))

from data1 import APPLICANTS as d1
from data2 import APPLICANTS as d2
from data3 import APPLICANTS as d3
from data4 import APPLICANTS as d4
from data5 import APPLICANTS as d5
from data6 import APPLICANTS as d6
from data7 import APPLICANTS as d7
from meta import META

PEOPLE = d1 + d2 + d3 + d4 + d5 + d6 + d7
assert len(PEOPLE) == len(META), (len(PEOPLE), len(META))
for i, (p, (g, u)) in enumerate(zip(PEOPLE, META), 1):
    p["id"] = i
    p["g"] = g
    p["u"] = u

N_RECORDS = len(PEOPLE)
N_NAMES = len({p["n"] for p in PEOPLE})

# ---------------------------------------------------------------------------
# توحيد تقييم من قدّم أكثر من طلب
# ---------------------------------------------------------------------------
def _norm_name(n):
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"), ("ى", "ي")):
        n = n.replace(a, b)
    return " ".join(n.split()).lower()


MERGE_LABELS = [
    ("عمر محمد ديهوم شاكر",),
    ("محمد مجدي سالم محمد",),
    ("احمد طارق شعبان محمود",),
    ("محمد محمود عبد الكريم احمد",),
    ("Adham Mohamed Kishawi", "أدهم محمد إبراهيم قيشاوي"),
]
NAME_GROUP = {}
for _gi, _names in enumerate(MERGE_LABELS):
    for _nm in _names:
        NAME_GROUP[_norm_name(_nm)] = _gi


def group_of(p):
    return NAME_GROUP.get(_norm_name(p["n"]))


RATING_RANK = {
    "مناسب بقوة": 4, "مناسب مبدئياً": 3, "يحتاج إلى تطوير": 2, "يحتاج إلى أساس": 2,
    "غير واضح – يحتاج للسؤال": 1, "غير مناسب حالياً": 0,
}
CONF_RANK = {"عالية": 4, "متوسطة": 3, "غير واضحة": 2, "منخفضة": 2, "غائبة": 0}


def merge_group(members):
    """يرجع تقييماً واحداً للاسم من أقوى أدلة كل طلباته."""
    canon = max(members, key=lambda m: (len(m["ex"]), len(m["sk"]), -m["id"]))
    ex, seen = [], set()
    for m in sorted(members, key=lambda m: (-len(m["ex"]), m["id"])):
        for row in m["ex"]:
            if row[0] not in seen and len(ex) < 6:
                seen.add(row[0])
                ex.append(row)
    sk, sby = [], {}
    for m in sorted(members, key=lambda m: (-len(m["sk"]), m["id"])):
        for row in m["sk"]:
            key = row[0].strip().lower()
            if key not in sby:
                sby[key] = len(sk)
                sk.append(row)
            elif CONF_RANK.get(row[3], 0) > CONF_RANK.get(sk[sby[key]][3], 0):
                sk[sby[key]] = row
    fm = {}
    for k in canon["fm"]:
        best = None
        for m in members:
            row = m["fm"][k]
            if best is None or RATING_RANK.get(row[0], -1) > RATING_RANK.get(best[0], -1):
                best = row
        fm[k] = best
    cq, qseen = [], set()
    for m in sorted(members, key=lambda m: (-len(m["cq"]), m["id"])):
        for row in m["cq"]:
            if row[0] not in qseen and len(cq) < 8:
                qseen.add(row[0])
                cq.append(row)
    al, aseen = [], set()
    for m in sorted(members, key=lambda m: (-len(m.get("al", [])), m["id"])):
        for row in m.get("al", []):
            if row[0] not in aseen and len(al) < 3:
                aseen.add(row[0])
                al.append(row)
    vf, vseen = [], set()
    for m in members:
        for x in m["vf"]:
            if x not in vseen:
                vseen.add(x)
                vf.append(x)
    sm = re.sub(r"^الطلب (الثاني|الثالث|الرابع) لنفس المتقدم[^.]+\.[ ]*", "", canon["sm"])
    return {"ex": ex, "sk": sk, "fm": fm, "cq": cq, "al": al, "vf": vf, "sm": sm}


GROUPS = defaultdict(list)
for _p in PEOPLE:
    _g = group_of(_p)
    if _g is not None:
        GROUPS[_g].append(_p)
for _g, _members in GROUPS.items():
    if len(_members) < 2:
        continue
    _merged = merge_group(_members)
    for _m in _members:
        _others = "، ".join("ملف %02d (%s)" % (o["id"], o["r"]) for o in _members if o is not _m)
        _m.update(_merged)
        _m["dup"] = "تقييم موحّد لكل طلبات هذا الاسم: %s — هذا الملف طلب %s." % (_others, _m["r"])
        _m["group_ids"] = [o["id"] for o in _members]


def unique_people():
    """شخص واحد لكل اسم مكرر، مع تجميع طلباته."""
    seen, out = set(), []
    for p in PEOPLE:
        g = group_of(p)
        key = ("g", g) if g is not None and len(GROUPS[g]) > 1 else ("id", p["id"])
        if key in seen:
            continue
        seen.add(key)
        out.append(p)
    return out

# ---------------------------------------------------------------------------
# الأدوار ومسؤولياتها
# ---------------------------------------------------------------------------
ROLES = {
 "club": {
  "name": "مسؤول IT للنوادي",
  "code": "CLUB",
  "resp": ["إدارة منظومة IT في نوادي صُنّاع الحياة بالجامعات المصرية", "دعم الملفات والمسارات داخل النوادي وتحقيق رؤيتها التقنية", "تنسيق العمل والتداخل مع الفرق المركزية والبرامج", "تأهيل الفرق والأفراد بالنوادي ورفع كفاءتهم"],
  "missing": "إدارة منظومة نادي كاملة، تأهيل الأعضاء، تنسيق مع البرامج المركزية",
  "q": [
   ("لو عندك 5 نوادٍ جامعية ومستوى تقني مختلف في كل نادي، هتبدأ إزاي؟", "ترتيب الأولويات وتقييم الوضع الحالي"),
   ("إيه أول حاجة هتعملها في أول أسبوع في نادي لم تعمل فيه قبل كده؟", "الجرد والدخول المنظم"),
   ("لو نادي عمل شيت خاص بيه بعيد عن النظام المركزي، هتتعامل إزاي؟", "التوازن بين الاستقلالية والمركزية"),
   ("إزاي هتأهيل عضو جديد في النادي على الأدوات بدل ما تyset له شغل جاهز؟", "نقل المعرفة والتدريب"),
   ("وسائل إيه هتستخدمها عشان تتابع شغل النوادي من غير ما تطلب تقارير كتير؟", "متابعة عملية لا روتينية"),
   ("لو مسؤول نادي مش متجاوب معاك، هتعمل إيه؟", "حل الخلافات والتصعيد"),
   ("إزاي تربط بين ملفات النادي (ميديا، جذب، تنمية) والفريق المركزي؟", "التنسيق بين الملفات"),
   ("قلت إنك هتطور الفريق — إزاي قيست التطور بعد 3 شهور؟", "قياس الأثر"),
   ("لو طلب منك ملف في النادي أداة مش موجودة، هتقرر إزاي بين شراء/تطوير/بديل بسيط؟", "اختيار الحل",),
   ("إزاي تتعامل مع ضغط الامتحانات وقلة وقت المتطوعين؟", "إدارة الوقت في بيئة طلابية"),
   ("قوللي على موقف اختلفت فيه مع قائد نادي على أولوية مهمة", "إدارة الخلاف"),
   ("إيه مؤشر نجاحك في الدور ده؟", "تحديد النجاح"),
  ],
 },
 "gov": {
  "name": "مسؤول IT للمحافظات",
  "code": "GOV",
  "resp": ["إدارة منظومة IT في محافظات صُنّاع الحياة", "دعم الملفات بالمحافظات وتحقيق رؤيتها التقنية", "تنسيق عمل الفرق المركزية واللامركزية بالمحافظات", "تأهيل الفرق والأفراد بالمحافظات ورفع كفاءتهم"],
  "missing": "إدارة منظومة على مستوى محافظة، مؤشرات أداء للمسؤولين، قاعدة معرفة للمشكلات المتكررة",
  "q": [
   ("لو عندك عدة محافظات وكل محافظة مستواها مختلف، هتبدأ إزاي في تنظيم العمل؟", "التقييم والتخطيط"),
   ("لو فريق محافظة أنشأ شيت أو استمارة بعيدة عن النظام المركزي، هتتعامل مع الموقف إزاي؟", "المركزية مقابل الاستقلالية"),
   ("إزاي تتابع أداء مسؤولي IT في المحافظات من غير ما تتحول المتابعة لطلب تقارير؟", "متابعة فاعلة"),
   ("لو محافظة مش متجاوبة مع الفريق المركزي، هتتعامل مع الموضوع إزاي؟", "التصعيد والتواصل"),
   ("قوللي على مشكلة بيانات حقيقية واجهتك في محافظة وإزاي حليتها", "حل المشكلات الميداني"),
   ("إزاي تنظّم صلاحيات الوصول لبيانات المتطوعين؟", "أمن البيانات والخصوصية"),
   ("إزاي تنقل تجربة ناجحة من محافظة لباقي المحافظات؟", "تعميم الخبرة"),
   ("لو مسؤول جديد استلم منصبه، إزاي تساعده يبدأ من غير ما يبدأ من الصفر؟", "قاعدة المعرفة والتأهيل"),
   ("إيه مؤشرات الأداء اللي هتستخدمها تقارن بين المحافظات؟", "القياس والمقارنة"),
   ("لو طلبوا منك نظام موحد ومحافظة رافضة، إيه موقفك؟", "إدارة التغيير"),
   ("إزاي توازن بين دعم المحافظة ومتابعة المركز؟", "الدور المزدوج"),
   ("إيه أكتر تحدٍ متوقع في الدور ده وإزاي هتستعد له؟", "التوقع والاستعداد"),
  ],
 },
 "sector": {
  "name": "مسؤولو IT القطاعات للمحافظات",
  "code": "SECTOR",
  "resp": ["إدارة قطاعات المحافظات ومتابعة احتياجاتها التقنية", "إنشاء وإدارة قنوات الاتصال بين الفرق المركزية واللامركزيّة", "التحقق من مركزية قواعد البيانات وضمان الوصول للبيانات كاملة", "اعتماد أدوات الفرق اللامركزية بعد التأكد من عدم تعارضها مع الأدوات المركزية وتكامل البيانات"],
  "missing": "معايير واضحة لمركزية البيانات، آلية اعتماد الأدوات، إدارة قنوات اتصال رسمية",
  "q": [
   ("إزاي تتأكد إن البيانات في المحافظات مركزيّة كاملة ومفيش نسخ مفصولة؟", "التحقق من المركزية"),
   ("لو ملف في محافظة جرب أداة nueva وطلب اعتمادها، إيه خطواتك؟", "اعتماد الأدوات"),
   ("إزاي تنشئ قناة اتصال بين المركزي والمحافظات تضمن وصول كل احتياج؟", "تصميم القناة"),
   ("قوللي على موقف أداة لامركزية تعارضت مع أداة مركزية وإزاي حليته", "حل التعارض"),
   ("إزاي تعرف إن ملف في قطاع محتاج دعم تقني قبل ما يطلبه؟", "الاستباقية"),
   ("مين المسؤول عن البيانات في كل محافظة في رأيك، وإزاي نمنع التداخل؟", "تحديد الملكية"),
   ("لو بيانات محافظة وصلت ناقصة، هتتعامل معاها إزاي؟", "جودة البيانات"),
   ("إزاي تقيس إن القنوات اللي عملتها شغالة فعلًا؟", "قياس فعالية القناة"),
   ("لو في خلاف بين قطاعين على أداة، من يقرر؟", "اتخاذ القرار"),
   ("إزاي توثّق أدوات كل قطاع عشان أي حد جديد يعرف الصورة؟", "التوثيق"),
   ("إزاي تحافظ على سرية البيانات وأنت بتتابع القطاعات؟", "الخصوصية"),
   ("إيه الفرق بين متابع قطاع ومسؤول محافظة؟", "فهم الحدود"),
  ],
 },
 "data": {
  "name": "فريق Data المركزي",
  "code": "DATA",
  "resp": ["إنشاء وإدارة الداشبورد الخاصة بملفات ووحدات مجلس الإدارة واللجان التابعة له", "إنشاء وصيانة الاستمارات والشيتات المركزية واللامركزية التي تخدم الأدوات المركزية", "تحليل البيانات واستخراج مؤشرات تقنية مبنية على البيانات لدعم القرارات"],
  "missing": "نمذجة البيانات والعلاقات، DAX، ضبط جودة البيانات، تصميم لمجلس الإدارة",
  "q": [
   ("لو استلمت بيانات من مصادر مختلفة وبها تكرار واختلاف في أسماء الأعمدة، هتتعامل معاها إزاي؟", "تنظيف وتوحيد البيانات"),
   ("إزاي تحدد المؤشرات المناسبة لداشبورد موجه لمجلس الإدارة؟", "اختيار المؤشر"),
   ("لو مدير ملف طلب داشبورد ومش قادر يحدد هو محتاج يعرف إيه، هتبدأ معاه منين؟", "تحليل الاحتياج"),
   ("إزاي تضمن إن الداشبورد بيعرض أرقام صحيحة ومحدثة؟", "ضبط الجودة والتحديث"),
   ("قوللي على علاقة بين جداول بنيتها في مشروع وأزاي حددت المفتاح؟", "نمذجة البيانات"),
   ("استخدمت DAX؟ قوللي على measure كتبته ولماذا", "عمق Power BI"),
   ("إزاي تصمم استمارة تمنع الغلط وقت الإدخال من الأساس؟", "Data validation"),
   ("لو شيت مركزي وشيت لامركزي بيجمعوا نفس البيانات، إزاي توحدهم؟", "توحيد الشيتات"),
   ("إزاي تشرح مؤشر لشخص غير تقني؟", "التواصل"),
   ("قلت إنك حليت مشكلة بيانات — إيه كانت المشكلة وإيه النتيجة؟", "حل المشكلات"),
   ("لو اطلب منك تقرير كل أسبوع لكل ملف، هتعمله إزاي من غير ما تضيع وقتك؟", "الأتمتة"),
   ("إيه الفرق بين تقرير تنفيذي وتقرير تشغيلي؟", "تصميم للجمهور"),
  ],
 },
 "ops": {
  "name": "مسؤول إدارة العمليات",
  "code": "OPS",
  "resp": ["إدارة التقنيات والأدوات مركزياً ولامركزياً", "الإشراف على اعتماد الأدوات الرقمية وإنشائها وتطويرها", "دعم جميع الملفات والإدارات من خلال الفرق والتخصصات التابعة لفريق IT", "ضمان تكامل الحلول التقنية مع احتياجات العمل والرؤية العامة للمجلس"],
  "missing": "حوكمة الأدوات، معايير الاعتماد، إدارة أصحاب المصلحة، قياس مستوى الخدمة",
  "q": [
   ("لو عندك أكثر من ملف بيستخدم أدوات مختلفة لنفس الغرض، هتبدأ إزاي في توحيد المنظومة؟", "توحيد الأدوات"),
   ("إزاي توازن بين احتياج الملفات للاستقلالية وضرورة نظام مركزي؟", "المركزية والاستقلالية"),
   ("لو فريق مركزي وفريق لامركزي مختلفين على أداة معينة، إزاي تتخذ قراراً؟", "اتخاذ القرار"),
   ("إزاي تضمن إن الحل التقني فعلاً بيخدم احتياج العمل؟", "الربط بالعمل"),
   ("قوللي على أداة رفضتها أو دمجتها وليه", "الحوكمة"),
   ("إزاي تستقبل طلبات الإدارات وتوزّعها على التخصصات؟", "توجيه الطلبات"),
   ("إزاي تقيس جودة الدعم المقدّم للملفات؟", "قياس الخدمة"),
   ("لو طبقت أداة جديدة وفشلت، إيه اللي هتعمله؟", "إدارة الفشل"),
   ("إزاي ت ترتيب بين طلبات كلها مهمة؟", "الأولويات"),
   ("متى تسمح لملف بإنشاء أداة بنفسه ومتى تمنع؟", "حدود اللامركزية"),
   ("إزاي توثّق الأدوات المعتمدة عشان الجميع يعرف؟", "السجل المركزي"),
   ("إيه مؤشر نجاح إدارة العمليات بعد 6 شهور؟", "القياس"),
  ],
 },
 "software": {
  "name": "فريق Software & AI Development",
  "code": "SOFT",
  "resp": ["إنشاء وتطوير أنظمة رقمية لإدارة المتطوعين، بما يشمل منصات الويب ودعم تطبيق المتطوعين", "دعم الأفراد في تنفيذ أعمالهم من خلال المنشورات والأدوات التقنية", "نشر الوعي بالاستخدام الفعّال للذكاء الاصطناعي للأفراد", "دعم الملفات في توظيف الذكاء الاصطناعي لتطوير منظومات العمل وإنتاج الأدوات والخطط"],
  "missing": "هندسة البرمجيات، اختبارات آلية، نشر وصيانة، أمان التطبيقات، توثيق",
  "q": [
   ("لو مطلوب منك تطوير نظام لإدارة المتطوعين، هتبدأ تحليل الاحتياج إزاي قبل كتابة الكود؟", "تحليل المتطلبات"),
   ("إزاي تختار بين تطوير نظام جديد واستخدام أداة موجودة؟", "قرار البناء مقابل الشراء"),
   ("لو استخدمت AI في كتابة جزء من النظام، إزاي تراجع الكود وتتأكد من أمانه وصحته؟", "مراجعة AI"),
   ("احكي عن مشروع تقني نفذته من تحديد المشكلة حتى الوصول للحل", "السرد الكامل"),
   ("إزاي صممت قاعدة البيانات وعلاقاتها في آخر مشروع؟", "تصميم البيانات"),
   ("إزاي اختبرت النظام قبل تسليمه؟", "الاختبار"),
   ("قوللي على مشكلة تقنية صعبة واجهتك وإزاي حلّيتها", "حل المشكلات"),
   ("إزاي تشرح مفهوم AI لشخص غير تقني؟", "نشر الوعي"),
   ("لو طلب منك ملف أداة ذكاء اصطناعي ومفيش بيانات كافية، هتعمل إيه؟", "الواقعية"),
   ("إزاي تضمن إن الكود قابل للصيانة بعد ما تخرج أنت من المشروع؟", "التوثيق والصيانة"),
   ("كيف تتعامل مع نظام قديم (Legacy) مفيش له توثيق؟", "التكيف"),
   ("إزاي تحمي بيانات المتطوعين في نظامك؟", "الأمان والخصوصية"),
  ],
 },
 "support": {
  "name": "فريق الدعم الفني",
  "code": "SUP",
  "resp": ["الوصول إلى المتطوعين والأفراد وتقديم الدعم لحل التحديات الرقمية مركزياً ولامركزياً", "إدارة الشكاوى والمشكلات الرقمية بالتنسيق مع الفرق المعنية", "متابعة مشكلات نظم إدارة المتطوعين ودعم الفرق"],
  "missing": "نظام تذاكر، تصنيف الأولويات، قاعدة معرفة، اتفاق مستوى خدمة",
  "q": [
   ("لو متطوع مش قادر يستخدم أداة رقمية ومش بيعرف يوصف المشكلة، هتتعامل معاه إزاي؟", "التواصل مع المستخدم"),
   ("لو نفس المشكلة بتتكرر مع عدد كبير من المستخدمين، هتحل كل حالة منفردة ولا هتبحث عن السبب الأساسي؟", "السبب الجذري"),
   ("إزاي تنظّم استقبال المشكلات وتحديد الأولويات ومتابعة الحل لحد إغلاق المشكلة؟", "إدارة التذاكر"),
   ("قوللي على أصعب مشكلة تقنية حلّيتها وخطواتك", "حل المشكلات"),
   ("إزاي تسجّل المشكلة عشان أي حد يقدر يكمل من بعدك؟", "التوثيق"),
   ("لو المشكلة محتاجة فريق تاني، إزاي تحوّلها وتتابعها؟", "التنسيق والتصعيد"),
   ("إزاي تبني قاعدة معرفة للمشكلات المتكررة؟", "منع التكرار"),
   ("متطوع غاضب لأن النظام تعطل — إزاي تتعامل معاه؟", "إدارة الموقف"),
   ("إزاي تقيس إن الدعم سريع وفعّال؟", "قياس الخدمة"),
   ("قوللي على فرق بين عطل في الشبكة وعطل في التطبيق وإزاي تحددها", "التشخيص"),
   ("إزاي تتعامل مع بيانات حساسة لما تطلب من متطوع إرسالها؟", "الخصوصية"),
   ("إيه اللي بيخليك تقدر توصل المعلومة لشخص مش تقني؟", "التبسيط"),
  ],
 },
 "code": {
  "name": "Code Makers Program Leader",
  "code": "CODE",
  "resp": ["إدارة وقيادة الجوانب التقنية والتشغيلية للبرنامج", "الإشراف على تنفيذ أنشطة البرنامج ومتابعة سير العمل", "تنسيق وإدارة الفرق والمسؤوليات المختلفة داخل البرنامج", "ضمان تحقيق أهداف البرنامج بكفاءة", "المؤهلات: خلفية برمجة + مهارات قيادية + خبرة أنشطة طلابية"],
  "missing": "إدارة مسارات تقنية متعددة، جدول وميزانية، قياس مخرجات البرنامج، خبرة تعليم تقني",
  "q": [
   ("لو عندك مسارات مختلفة زي Data Analysis وFrontend وBackend وUI/UX، هتنظّم العمل بينهم إزاي؟", "تقسيم المسارات"),
   ("إزاي تتابع تقدم كل مسار وتضمن تحقيق مخرجات البرنامج؟", "المتابعة والقياس"),
   ("لو أحد قادة المسارات متأخر في التنفيذ، هتتعامل معاه إزاي؟", "المساءلة"),
   ("إزاي توازن بين جودة المحتوى التقني والجدول الزمني للبرنامج؟", "الموازنة"),
   ("قوللي على برنامج أو مبادرة إدارية قُدتها من البداية للنهاية", "الخبرة الشاملة"),
   ("إزاي تختار قادة المسارات وتوزّع المسؤوليات؟", "اختيار الفريق"),
   ("لو متدربين مستوياتهم مختلفة جداً، إزاي تصمم المحتوى؟", "التمايز"),
   ("إيه مخرجات البرنامج اللي هتقيس بيها نجاحك؟", "النتائج"),
   ("كيف تتعامل مع خلاف بين قادة مسارات؟", "حل الخلافات"),
   ("إزاي تربط البرنامج باحتياجات فريق الـ IT المركزي؟", "الربط بالمؤسسة"),
   ("ما الفرق بين تدريب مجموعة وإدارة برنامج؟", "فهم الدور"),
   ("لو عندك 3 شهور فقط، إزاي تقلل النطاق من غير ما تضيع الجودة؟", "إدارة النطاق"),
  ],
 },
}

ROLE_ORDER = ["club", "gov", "sector", "data", "ops", "software", "support", "code"]
ROLE_BY_LABEL = {v["name"]: k for k, v in ROLES.items()}
APPLIED_MAP = {
 "مسؤول النوادي": "club", "مسؤول المحافظات": "gov", "متابع قطاع بالمحافظات": "sector",
 "Data Team": "data", "Operation Manager": "ops", "Software": "software",
 "AI": "software", "الدعم الفني": "support", "Code Makers Program Leader": "code",
}
RATING_STYLE = {
 "مناسب بقوة": "strong", "مناسب مبدئياً": "initial",
 "يحتاج إلى تطوير": "dev", "غير مناسب حالياً": "weak",
 "غير واضح – يحتاج للسؤال": "unknown", "يحتاج إلى أساس": "dev",
}

# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------
CSS = r"""
@import url('https://fonts.googleapis.com/css2?family=Readex+Pro:wght@400;600;700;900&family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&display=swap');
:root{
 --navy:#014976; --navy-deep:#012c47; --navy-soft:#0a6396;
 --orange:#FBAE42; --cream:#F4F3EF; --ink:#12222c; --muted:#5c6b75;
 --line:#d8d3c7; --paper:#ffffff; --danger:#a63d2e; --ok:#1f7a5c;
 --display:'Readex Pro',sans-serif; --body:'IBM Plex Sans Arabic',sans-serif;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--cream);color:var(--ink);font-family:var(--body);font-size:15px;line-height:1.85;direction:rtl;
 background-image:radial-gradient(circle at 8% 2%,rgba(1,73,118,.10),transparent 34%),radial-gradient(circle at 92% 18%,rgba(251,174,66,.16),transparent 30%),radial-gradient(circle at 50% 92%,rgba(1,73,118,.07),transparent 40%),url("data:image/svg+xml,%3Csvg viewBox='0 0 180 180' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='.035'/%3E%3C/svg%3E");}
a{color:var(--navy);text-decoration:none}
.shell{max-width:1180px;margin:0 auto;padding:0 24px 90px}
.masthead{position:relative;overflow:hidden;background:var(--navy-deep);color:var(--cream);padding:54px 0 92px;margin-bottom:-48px;
 border-bottom:7px solid var(--orange)}
.masthead:before{content:"";position:absolute;left:-6%;top:-90px;width:440px;height:440px;border:1px solid rgba(251,174,66,.28);border-radius:50%;transform:rotate(18deg)}
.masthead:after{content:"";position:absolute;right:6%;top:30px;width:170px;height:170px;border:26px solid rgba(244,243,239,.045);transform:rotate(28deg)}
.masthead .shell{position:relative;z-index:2}
.brand{display:flex;align-items:center;gap:12px;font-family:var(--display);font-weight:900;letter-spacing:.4px;font-size:14px;color:var(--orange)}
.brand .dot{width:11px;height:11px;background:var(--orange);transform:rotate(45deg)}
.kicker{margin-top:26px;font-size:12px;letter-spacing:2px;color:var(--orange);font-weight:700}
h1{font-family:var(--display);font-weight:900;font-size:clamp(30px,5.2vw,58px);line-height:1.14;margin:8px 0 12px;max-width:900px}
.lede{max-width:760px;color:#cfe0ea;font-size:16px;margin:0}
.hero-meta{display:flex;flex-wrap:wrap;gap:10px;margin-top:26px}
.chip{background:rgba(244,243,239,.09);border:1px solid rgba(244,243,239,.22);color:var(--cream);padding:7px 14px;border-radius:2px;font-size:12px;font-weight:600}
.chip.hot{background:var(--orange);color:var(--navy-deep);border-color:var(--orange)}
.card{background:var(--paper);border:1px solid var(--line);box-shadow:0 18px 50px rgba(1,44,71,.10);padding:28px 30px;margin:0 0 26px;position:relative;animation:rise .7s cubic-bezier(.2,.7,.2,1) both}
.card:nth-of-type(1){animation-delay:.04s}.card:nth-of-type(2){animation-delay:.10s}.card:nth-of-type(3){animation-delay:.16s}
.card:nth-of-type(4){animation-delay:.22s}.card:nth-of-type(5){animation-delay:.28s}.card:nth-of-type(6){animation-delay:.34s}
.card:nth-of-type(7){animation-delay:.40s}.card:nth-of-type(8){animation-delay:.46s}.card:nth-of-type(9){animation-delay:.52s}
.card:nth-of-type(10){animation-delay:.58s}
@keyframes rise{from{opacity:0;transform:translateY(26px)}to{opacity:1;transform:none}}
.card:before{content:"";position:absolute;top:0;right:0;width:74px;height:4px;background:var(--orange)}
.card.tight{padding:22px 24px}
.sec-head{display:flex;align-items:baseline;gap:14px;margin-bottom:18px;border-bottom:1px solid var(--line);padding-bottom:12px}
.sec-num{font-family:var(--display);font-size:13px;font-weight:900;color:var(--orange);background:var(--navy-deep);padding:3px 9px;letter-spacing:1px}
h2{font-family:var(--display);font-weight:900;font-size:23px;margin:0;color:var(--navy)}
h3{font-family:var(--display);font-weight:700;font-size:17px;margin:0 0 10px;color:var(--navy)}
p{margin:0 0 12px}
.muted{color:var(--muted);font-size:13px}
.grid{display:grid;gap:14px}
.g2{grid-template-columns:repeat(auto-fit,minmax(230px,1fr))}
.g3{grid-template-columns:repeat(auto-fit,minmax(190px,1fr))}
.g4{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}
.stat{background:var(--cream);border:1px solid var(--line);border-right:4px solid var(--orange);padding:16px}
.stat .v{font-family:var(--display);font-size:29px;font-weight:900;color:var(--navy);line-height:1.2}
.stat .l{font-size:12px;color:var(--muted);margin-top:4px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{border:1px solid var(--line);padding:10px 11px;vertical-align:top;text-align:right}
th{background:var(--navy-deep);color:var(--cream);font-family:var(--display);font-weight:700;font-size:12px;letter-spacing:.3px}
tbody tr:nth-child(even){background:#faf8f3}
.scroll{overflow-x:auto}
.badge{display:inline-block;padding:3px 9px;border-radius:2px;font-size:11px;font-weight:700;white-space:nowrap;border:1px solid}
.strong{background:#e4f3ec;color:#14694e;border-color:#9ccdb8}
.initial{background:#e8f1f8;color:#0b5a8a;border-color:#a9c9de}
.dev{background:#fff4df;color:#8a5a06;border-color:#eec98a}
.weak{background:#f8e9e6;color:#94382a;border-color:#e3b1a9}
.unknown{background:#efedf0;color:#5b5264;border-color:#cbc4d0}
.qbox{border:1px solid var(--line);border-right:5px solid var(--navy-soft);background:var(--cream);padding:16px 18px;margin-bottom:13px}
.qbox .qq{font-weight:700;color:var(--navy-deep);font-size:15px;margin-bottom:9px;line-height:1.75}
.qmeta{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:9px;font-size:12px}
.qmeta div{background:var(--paper);border:1px solid var(--line);padding:8px 10px}
.qmeta b{color:var(--navy);display:block;font-family:var(--display);font-size:11px;letter-spacing:.4px;margin-bottom:2px}
.qmeta .flag b{color:var(--danger)}
.note{background:#fff8ec;border:1px dashed var(--orange);padding:14px 16px;font-size:13px;margin-top:12px}
.warn{background:#fdf0ed;border-right:4px solid var(--danger);padding:14px 16px;font-size:13px;margin:10px 0}
.fill{border:1px solid var(--line);background:var(--cream);padding:14px;min-height:74px;border-radius:0;font-family:var(--body);width:100%;font-size:13px}
.mini-sel{min-height:auto;padding:5px 6px;font-size:12px;width:100%}
.mini-ta{min-height:52px;padding:7px;font-size:12px;width:100%}
.sheet-note{background:#fff8ec;border:1px dashed var(--orange);padding:10px 13px;font-size:12px;margin-bottom:14px}
select.fill{min-height:auto}
.formgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px}
label{display:block;font-size:12px;font-weight:700;color:var(--navy);margin-bottom:6px}
.nav{background:var(--paper);border-bottom:1px solid var(--line);padding:12px 0;position:sticky;top:0;z-index:20;box-shadow:0 4px 18px rgba(1,44,71,.05)}
.nav .shell{display:flex;gap:10px;flex-wrap:wrap;align-items:center;padding-bottom:12px}
.nav a{font-size:12px;font-weight:700;padding:6px 11px;border:1px solid var(--line)}
.nav a:hover{background:var(--navy);color:var(--cream)}
.foot{text-align:center;color:var(--muted);font-size:12px;padding:26px 0 0;border-top:1px solid var(--line);margin-top:30px}
.srch{font-family:var(--body);padding:8px 12px;border:1px solid var(--line);min-width:220px;font-size:13px}
.pill{display:inline-block;background:var(--navy);color:var(--cream);padding:2px 8px;font-size:11px;margin:2px}
.pill.o{background:var(--orange);color:var(--navy-deep)}
.toc{display:flex;flex-wrap:wrap;gap:8px}
.toc a{font-size:12px;padding:5px 10px;border:1px solid var(--line);background:var(--cream);font-weight:600}
.toc a:hover{background:var(--orange);color:var(--navy-deep)}
.namebig{font-family:var(--display);font-size:clamp(26px,4vw,42px);font-weight:900;color:var(--navy-deep);margin:0}
.idtag{font-family:var(--display);font-size:13px;color:var(--orange);font-weight:900;letter-spacing:2px}
.mini{font-size:12px;color:var(--muted)}
@media(max-width:640px){.card{padding:20px 17px}th,td{padding:8px;font-size:12px}}
@media print{.nav,.toc,.srch{display:none}.card{box-shadow:none;break-inside:avoid;animation:none}body{background:#fff}}
"""

# ---------------------------------------------------------------------------
# أدوات التصيير
# ---------------------------------------------------------------------------
def e(x):
    return html.escape(str(x or ""), quote=True)


def badge(r):
    return '<span class="badge %s">%s</span>' % (RATING_STYLE.get(r, "unknown"), e(r))


def page(title, body, nav=True, searchbox=True):
    navhtml = ""
    if nav:
        search_input = ('<input class="srch" id="pgsearch" placeholder="ابحث في هذه الصفحة..." oninput="psearch()">' if searchbox else "")
        navhtml = """<div class="nav"><div class="shell">
<a href="index.html">الرئيسية</a><a href="search.html">بحث عام</a><a href="question_bank.html">بنك الأسئلة</a>
<a href="comparison.html">المقارنة</a><a href="alternatives.html">الترشيحات البديلة</a>
<a href="sector_applicants.html">متابعو القطاعات</a><a href="skills_gaps.html">المهارات والفجوات</a>
__SEARCH__
</div></div>
<script>function psearch(){var q=document.getElementById('pgsearch').value.trim().toLowerCase();
document.querySelectorAll('.qbox, tbody tr').forEach(function(el){el.style.display=(!q||el.textContent.toLowerCase().indexOf(q)>-1)?'':'none';});}</script>"""
        navhtml = navhtml.replace("__SEARCH__", search_input)
    return """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%s</title><style>%s</style></head><body>
%s<div class="shell">%s<div class="foot">نظام تحليل المتقدمين — لجنة مقابلات فريق الـ IT المركزي | صُنّاع الحياة</div></div>
</body></html>""" % (e(title), CSS, navhtml, body)


def masthead(kicker, title, lede, chips=()):
    ch = "".join('<span class="chip %s">%s</span>' % ("hot" if i == 0 else "", e(c)) for i, c in enumerate(chips))
    return """<header class="masthead"><div class="shell"><div class="brand"><span class="dot"></span> صُنّاع الحياة / IT المركزي</div>
<div class="kicker">%s</div><h1>%s</h1><p class="lede">%s</p><div class="hero-meta">%s</div></div></header>""" % (e(kicker), e(title), e(lede), ch)


def sec(num, title, inner, klass=""):
    return '<section class="card %s"><div class="sec-head"><span class="sec-num">%s</span><h2>%s</h2></div>%s</section>' % (klass, e(num), e(title), inner)


def table(headers, rows):
    th = "".join("<th>%s</th>" % e(h) for h in headers)
    tr = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in row) for row in rows)
    return '<div class="scroll"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (th, tr)


def qbox(q, source, goal, look, flag, num=None):
    prefix = ("<span class='mini'>س%d · </span>" % num) if num else ""
    return """<div class="qbox"><div class="qq">%s%s</div><div class="qmeta">
<div><b>المعلومة اللي أدّت للسؤال</b>%s</div>
<div><b>الهدف</b>%s</div>
<div><b>إجابة جيدة بتطلع فيها</b>%s</div>
<div class="flag"><b>علامات تستدعي تحقق</b>%s</div>
</div></div>""" % (prefix, e(q), e(source), e(goal), e(look), e(flag))


def baseq_html(role_key):
    items = []
    for i, (q, why) in enumerate(ROLES[role_key]["q"], 1):
        items.append(qbox(q, "سؤال ثابت للدور: " + ROLES[role_key]["name"], "قياس فهم المسؤوليات والتنفيذ", why, "إجابة نظرية عامة أو بدون موقف عملي", i))
    return "".join(items)


# ---------------------------------------------------------------------------
# جدول المقابلة الموحّد لكل متقدم
# ---------------------------------------------------------------------------
def interview_table(p, role_key):
    """جدول واحد يجمع: مجال التقييم + الدليل من كلام المتقدم + سؤال من دوره +
    سؤال من كلامه + مساحة تقييم فارغة + ملاحظات. يُملأ أثناء المقابلة."""
    areas = [
        "المعرفة التقنية وأدوات الدور",
        "حل المشكلات وتحويل الاحتياج لحل",
        "القيادة وتوزيع المهام والمتابعة",
        "التواصل وشرح الحل لغير تقني",
        "فهم الدور ومسؤولياته",
        "إدارة البيانات والأنظمة والأتمتة",
        "تنسيق المركزي واللامركزي",
        "استخدام الذكاء الاصطناعي ومراجعته",
    ]
    base = ROLES[role_key]["q"]
    custom = p["cq"]
    alt = p["al"][0][2] if p.get("al") else []
    sel = '<select class="mini-sel"><option>—</option><option>ممتاز</option><option>جيد</option><option>مقبول</option><option>ضعيف</option><option>لم يُختبر</option></select>'
    ta = '<textarea class="mini-ta" placeholder="ملاحظات اللجنة..."></textarea>'
    rows = []
    for i, area in enumerate(areas):
        bq = base[(i * 2) % len(base)][0]
        cq = custom[i % len(custom)][0] if custom else "لا توجد أسئلة مخصصة كافية"
        if i == 7 and alt:
            cq = alt[0]
        evi = " / ".join(x[0] for x in p["ex"][i % len(p["ex"]):i % len(p["ex"]) + 1]) if p["ex"] else "لا أدلة"
        rows.append([e(area), e(evi), e(bq), e(cq), sel, ta])
    head = '<div class="sheet-note"><b>طريقة الاستخدام:</b> عمود «سؤال من دوره» ثابت حسب الدور، وعمود «سؤال من كلامه» مبني على إجابته في الاستمارة. تُملأ آخر عمودين أثناء المقابلة، ومربع البحث أعلى الصفحة يصفّي الأسئلة والأدلة.</div>'
    return head + table(["مجال التقييم", "الدليل من إجابته", "سؤال من واقع دوره", "سؤال من واقع كلامه", "تقييم اللجنة", "ملاحظات"], rows)


# ---------------------------------------------------------------------------
# ملف المتقدم
# ---------------------------------------------------------------------------
def build_applicant(p):
    rid = p["id"]
    role_key = APPLIED_MAP.get(p["r"], "data")
    role_name = ROLES[role_key]["name"]
    parts = []
    parts.append(masthead("ملف مقابلة فردي", p["n"], "تحليل الأدلة الفعلية من استمارة التسجيل + أسئلة مخصصة تكشف عمق الفهم والتنفيذ",
                          [p["r"], role_name, "ملف رقم %02d" % rid]))
    if p.get("group_ids"):
        _links = "، ".join('<a href="%02d.html">ملف %02d</a>' % (o, o) for o in p["group_ids"] if o != rid)
        parts.append('<div class="warn"><b>طلبات متعددة لنفس الاسم:</b> هذا المتقدم قدّم أكثر من مرة. التقييم والملخص والأسئلة في هذا الملف موحّدة مع ملفاته الأخرى: %s. راجع الطلبات معاً قبل القرار.</div>' % _links)
    parts.append('<div class="card tight"><div class="toc">' +
                 "".join('<a href="#s%d">%d. %s</a>' % (i, i, t) for i, t in enumerate(
                     ["البيانات الأساسية", "الملخص التنفيذي", "تحليل الخبرات", "تحليل المهارات", "مصفوفة ملاءمة الأدوار",
                      "الأسئلة الأساسية", "الأسئلة المخصصة", "أسئلة الأدوار البديلة", "نقاط التحقق", "التقييم النهائي"], 1)) +
                 "</div></div>")

    # 1
    basic = table(["الاسم", "الجامعة", "المحافظة", "الدور المتقدم له", "التخصص الفرعي"],
                  [[e(p["n"]), e(p.get("u") or "غير مذكور"), e(p.get("g") or "غير مذكور"), e(p["r"]), e(p.get("s") or "—")]])
    parts.append(sec(1, "البيانات الأساسية", basic + '<p class="mini">تم حذف الرقم القومي وبيانات الاتصال عمداً؛ لا حاجة لها أثناء المقابلة.</p>'))
    # 2
    parts.append(sec(2, "الملخص التنفيذي", '<p style="font-size:15px">%s</p>' % e(p["sm"])))
    # 3
    rows = [[e(a), e(b), e(c), e(d), e(f)] for a, b, c, d, f in p["ex"]]
    parts.append(sec(3, "تحليل الخبرات", table(["الخبرة المذكورة", "ما قاله المتقدم", "الكفاءة المرتبطة", "قوة الدليل", "سؤال المتابعة"], rows)))
    # 4
    rows = [[e(a), e(b), e(c), e(d), e(f)] for a, b, c, d, f in p["sk"]]
    parts.append(sec(4, "تحليل المهارات", table(["المهارة", "التقييم الذاتي", "الأدلة العملية", "مستوى الثقة", "ما يحتاج اختباراً"], rows)))
    # 5
    mrows = []
    for k in ROLE_ORDER:
        r, why = p["fm"][k]
        evi = " / ".join(x[0] for x in p["ex"][:2]) or "لا أدلة مرصودة"
        chk = ROLES[k]["q"][0][0]
        mrows.append([e(ROLES[k]["name"]), badge(r), e(why), e(evi), e(ROLES[k]["missing"]), e(chk)])
    parts.append(sec(5, "مصفوفة ملاءمة الأدوار الثمانية", table(["الدور", "التصنيف", "الأسباب والأدلة", "دليل من إجابته", "المهارات الناقصة", "سؤال تحقق"], mrows)))
    cand = [ROLES[k]["name"] for k in ROLE_ORDER if p["fm"][k][0] in ("مناسب بقوة", "مناسب مبدئياً")]
    parts.append('<div class="note"><b>الأدوار المرشح لها:</b> الأساسي المختار: %s%s</div>' %
                 (e(p["r"]), " — بدائل: " + e("، ".join(cand)) if cand else ""))
    # 6
    parts.append(sec(6, "الأسئلة الأساسية — " + role_name, baseq_html(role_key)))
    # 7
    qs = "".join(qbox(a, b, c, d, f, i) for i, (a, b, c, d, f) in enumerate(p["cq"], 1))
    parts.append(sec(7, "الأسئلة المخصصة من إجاباته الفعلية", qs))
    # 8
    if p.get("al"):
        ab = ""
        for role, why, qlist in p["al"]:
            ab += '<h3>%s</h3><p class="muted">%s</p>' % (e(role), e(why))
            for i, q in enumerate(qlist, 1):
                ab += qbox(q, "فرصة ترشيح بديل: " + role, "اختبار مدى ملاءمة الدور الآخر", "أدلة مرتبطة بمسؤوليات الدور البديل", "غياب أدلة على التنسيق/القيادة المطلوبة", i)
        parts.append(sec(8, "فرص الترشيح لأدوار أخرى", ab))
    else:
        parts.append(sec(8, "فرص الترشيح لأدوار أخرى", '<p class="muted">لا توجد أدلة كافية في الاستمارة لترشيح إضافي؛ يُعاد النظر بعد المقابلة.</p>'))
    # 9
    vf = "".join("<li>%s</li>" % e(x) for x in p["vf"])
    extra = ""
    if p.get("dup"):
        extra += '<div class="warn">%s</div>' % e(p["dup"])
    if p.get("note"):
        extra += '<div class="note">%s</div>' % e(p["note"])
    if p.get("portfolio"):
        extra += '<p class="mini">روابط مذكورة: %s</p>' % e(p["portfolio"])
    parts.append(sec(9, "نقاط يجب التحقق منها", "<ul>%s</ul>%s" % (vf, extra)))
    # 10
    sheet = interview_table(p, role_key)
    final = """<h3 style="margin-top:22px">التوصية النهائية (تُحدد بعد المقابلة)</h3>
<div class="formgrid">
<div><label>التوصية</label><select class="fill"><option>—</option><option>مناسب بقوة</option><option>مناسب مبدئياً</option><option>يحتاج تطوير</option><option>غير مناسب حالياً</option><option>إعادة مقابلة</option></select></div>
<div><label>الدور الموصى به</label><select class="fill"><option>—</option>%s</select></div>
</div><div style="margin-top:14px"><label>مبررات التوصية</label><textarea class="fill"></textarea></div>
<div class="note">كل مساحات التقييم فارغة عمداً؛ لا يوجد حكم نهائي مبني على الاستمارة وحدها.</div>""" % "".join(
        '<option>%s</option>' % e(ROLES[k]["name"]) for k in ROLE_ORDER)
    parts.append(sec(10, "جدول المقابلة والتقييم", sheet + final))
    return page("ملف المقابلة — " + p["n"], "".join(parts))


# ---------------------------------------------------------------------------
# بنك الأسئلة
# ---------------------------------------------------------------------------
def build_bank():
    body = [masthead("مرجع اللجنة", "بنك الأسئلة الأساسي للأدوار الثمانية",
                     "أسئلة ثابتة عملية لكل دور تغطي الفهم والتنفيذ وحل المواقف والفرق والتنسيق والقياس. تُطرح بعد قراءة ملف المتقدم، وتُستكمل بالأسئلة المخصصة.",
                     ["8 أدوار", "12 سؤالاً لكل دور", "مواقف واقعية"])]
    body.append('<div class="card tight"><div class="toc">' +
                "".join('<a href="#%s">%s</a>' % (k, e(v["name"])) for k, v in ROLES.items()) + "</div></div>")
    for k in ROLE_ORDER:
        r = ROLES[k]
        rs = "".join("<li>%s</li>" % e(x) for x in r["resp"])
        qs = "".join(qbox(q, "سؤال ثابت — " + r["name"], "قياس مهارات الدور", why, "إجابة إنشائية بلا موقف", i)
                     for i, (q, why) in enumerate(r["q"], 1))
        body.append('<section class="card" id="%s"><div class="sec-head"><span class="sec-num">%s</span><h2>%s</h2></div>'
                    '<h3>مسؤوليات الدور</h3><ul>%s</ul><h3 style="margin-top:18px">الأسئلة</h3>%s</section>' %
                    (k, e(r["code"]), e(r["name"]), rs, qs))
    return page("بنك الأسئلة الأساسي", "".join(body))


# ---------------------------------------------------------------------------
# الرئيسية + المقارنة + البدائل + المهارات
# ---------------------------------------------------------------------------
def top_for_role(k):
    seen = set()
    out = []
    for p in unique_people():
        if p["fm"][k][0] == "مناسب بقوة":
            out.append(p)
    return out


def build_index():
    strong_counts = {k: len(top_for_role(k)) for k in ROLE_ORDER}
    body = [masthead("لوحة اللجنة", "نظام تحليل المتقدمين — فريق الـ IT المركزي",
                     "%d تسجيلة تمثل %d اسماً (هناك طلبات مكررة لنفس المتقدم بأدوار مختلفة). تحليل فردي لكل تسجيلة، ومصفوفة مطابقة مع كل الأدوار، وأسئلة مبنية على إجابات فعلية لا على انطباع عام." % (N_RECORDS, N_NAMES),
                     ["%d تسجيلة / %d اسماً" % (N_RECORDS, N_NAMES), "8 أدوار", "تحليل + أسئلة مخصصة"])]
    stats = '<div class="grid g4">' + "".join(
        '<div class="stat"><div class="v">%d</div><div class="l">%s</div></div>' % (strong_counts[k], e(ROLES[k]["name"]))
        for k in ROLE_ORDER) + "</div>"
    dupgroups = [g for g, ms in GROUPS.items() if len(ms) > 1]
    dupnote = ("<div class='warn'>تكرار أسماء بطلبات مختلفة: %s. التقييم موحّد تلقائياً في ملفاتهم، ويعرضهم جدول المقارنة مرة واحدة لكل اسم." %
               e("، ".join("%s (ملفات %s)" % (ms[0]["n"], "، ".join("%02d" % m["id"] for m in ms)) for ms in (GROUPS[g] for g in dupgroups))))
    body.append(sec("A", "أقوى المتقدمين لكل دور (حسب الأدلة)", dupnote + stats))
    rows = []
    for p in PEOPLE:
        best = [ROLES[k]["name"] for k in ROLE_ORDER if p["fm"][k][0] == "مناسب بقوة"]
        rows.append([e("%02d" % p["id"]), '<a href="applicants/%02d.html">%s</a>' % (p["id"], e(p["n"])),
                     e(p["r"]), e("، ".join(best) or "—"), badge(p["fm"][APPLIED_MAP.get(p["r"], "data")][0]),
                     e(p["sm"][:120] + ("…" if len(p["sm"]) > 120 else ""))])
    body.append(sec("B", "دليل المتقدمين", '<p class="muted">استخدم مربع البحث أعلى الصفحة لتصفية المتقدمين بالاسم أو الدور أو أي كلمة في لمحته.</p>' +
                   table(["#", "الاسم (ملف المقابلة)", "الدور المختار", "أقوى أدوار أخرى", "تقييم الدور المختار", "لمحة"], rows)))
    cats = {
      "خبرة تقنية قوية": [p for p in PEOPLE if p["id"] in [3, 10, 13, 16, 21, 31, 36, 38, 51, 54, 55, 58, 59, 61, 62, 63, 65]],
      "خبرة إدارية وقيادية": [p for p in PEOPLE if p["id"] in [3, 8, 10, 25, 38, 40, 50, 54, 58, 59, 61, 63, 65]],
      "يجمع بين التقنية والإدارة": [p for p in PEOPLE if p["id"] in [3, 10, 13, 25, 38, 50, 54, 58, 59, 63, 65]],
      "قواعد بيانات وأتمتة": [p for p in PEOPLE if p["id"] in [3, 10, 13, 16, 21, 29, 36, 46, 55, 56, 58, 59, 63]],
      "تطوير الأنظمة": [],
    }
    cats.pop("تطوير الأنظمة")
    cats["تطوير الأنظمة"] = [p for p in PEOPLE if p["id"] in [2, 5, 22, 31, 37, 38, 45, 51, 57, 59, 63, 65]]
    cats["عمل مع المحافظات والنوادٍ"] = [p for p in PEOPLE if p["id"] in [3, 5, 7, 9, 10, 11, 13, 29, 30, 39, 46, 52, 55, 58, 59, 61, 65]]
    cats["قابلية للتطوير والتعلم"] = [p for p in PEOPLE if p["id"] in [1, 8, 12, 20, 24, 27, 33, 44, 56, 57, 60, 62, 64]]
    cat_html = ""
    for name, ps in cats.items():
        links = "، ".join('<a href="applicants/%02d.html">%s</a>' % (p["id"], e(p["n"])) for p in ps)
        cat_html += "<h3>%s</h3><p>%s</p>" % (e(name), links)
    body.append(sec("C", "تصنيفات سريعة للجنة", cat_html))
    body.append('<div class="card"><div class="toc"><a href="question_bank.html">بنك الأسئلة</a><a href="comparison.html">مصفوفة المقارنة</a><a href="alternatives.html">الترشيحات البديلة</a><a href="sector_applicants.html">متابعو القطاعات</a><a href="skills_gaps.html">المهارات والفجوات</a></div></div>')
    return page("الرئيسية — تحليل المتقدمين", "".join(body))


def build_comparison():
    body = [masthead("مقارنة", "مصفوفة مقارنة المتقدمين", "كل متقدم مقابل الأدوار الثمانية بناءً على أدلة الاستمارة فقط. الترتيب داخل كل دور مبني على التصنيف ثم على عدد الأدلة لا على طول الإجابة.",
                     ["8 مصفوفات", "%d ملفاً / %d شخصاً" % (N_RECORDS, len(unique_people())), "أدلة مرتبطة بالدور"])]
    for k in ROLE_ORDER:
        r = ROLES[k]
        ranked = sorted(unique_people(), key=lambda p: (0 if p["fm"][k][0] == "مناسب بقوة" else 1 if p["fm"][k][0] == "مناسب مبدئياً" else 2 if p["fm"][k][0].startswith("يحتاج") else 3 if p["fm"][k][0].startswith("غير مناسب") else 4, p["id"]))
        rows = []
        for p in ranked:
            g = group_of(p)
            gids = [o["id"] for o in GROUPS[g]] if g is not None and len(GROUPS[g]) > 1 else []
            dupmark = (" <span class='badge unknown'>%d طلبات</span>" % len(gids)) if gids else ""
            roles = e("، ".join(dict.fromkeys(o["r"] for o in GROUPS[g]))) if gids else e(p["r"])
            rows.append([e("%02d" % p["id"]), '<a href="applicants/%02d.html">%s</a>%s' % (p["id"], e(p["n"]), dupmark),
                         roles, badge(p["fm"][k][0]), e(p["fm"][k][1]), e(" / ".join(x[0] for x in p["ex"][:1]))])
        body.append('<section class="card"><div class="sec-head"><span class="sec-num">%s</span><h2>%s</h2></div>'
                    '<p class="muted">%s</p>%s</section>' % (e(r["code"]), e(r["name"]), "؛ ".join(e(x) for x in r["resp"]), table(["#", "المتقدم", "الدور/الأدوار المطلوبة", "التصنيف", "السبب", "دليل مختصر"], rows)))
    return page("مصفوفة المقارنة", "".join(body))


def build_alternatives():
    body = [masthead("فرص إضافية", "قائمة المتقدمين القابلين للترشيح لأدوار أخرى", "هؤلاء يستحقون التقييم في دور مختلف عن الذي اختاروه. لا نقل تلقائي؛ الأسئلة أدناه تساعد اللجنة على القرار.",
                     ["%d متقدماً" % len([p for p in unique_people() if p.get("al")])])]
    rows = []
    parts = []
    for p in unique_people():
        if not p.get("al"):
            continue
        rows.append([e("%02d" % p["id"]), '<a href="applicants/%02d.html">%s</a>' % (p["id"], e(p["n"])),
                     e(p["r"]), e("، ".join(a[0] for a in p["al"]))])
        inner = ""
        for role, why, qs in p["al"]:
            inner += "<h3>%s</h3><p class='muted'>%s</p>" % (e(role), e(why))
            inner += "".join("<p>• %s</p>" % e(q) for q in qs)
        parts.append('<section class="card"><div class="sec-head"><span class="sec-num">%02d</span><h2>%s</h2></div>%s</section>' % (p["id"], e(p["n"]), inner))
    body.append(sec("A", "القائمة", table(["#", "المتقدم", "الدور المختار", "أدوار تستحق التقييم"], rows)))
    body += parts
    return page("الترشيحات البديلة", "".join(body))


def build_skills():
    skills = ["Python", "Power BI", "Google Sheets", "KoboToolbox", "SQL", "Looker Studio", "Excel",
              "HTML/CSS/JavaScript", "React/Next", "ASP.NET/C#", "Node.js/NestJS", "شبكات وأمن",
              "إدارة فرق", "أتمتة/Apps Script", "AI", "تحليل بيانات", "دعم فني", "هندسة بيانات"]
    counts = Counter()
    for p in PEOPLE:
        blob = " ".join([p["sm"]] + [x[0] + x[1] + x[2] for x in p["ex"]] + [x[0] + x[1] + x[2] for x in p["sk"]])
        for s in skills:
            if s.lower() in blob.lower():
                counts[s] += 1
    rows = [[e(s), str(counts[s]), e("شائعة" if counts[s] >= 15 else "متوسطة" if counts[s] >= 8 else "نادرة")] for s in skills]
    body = [masthead("الفريق", "المهارات المشتركة والفجوات", "قراءة جماعية لما هو متوفر وما ينقص الفريق. الرصد مبني على تكرار الذكر في الاستمارات، لا على اختبار عملي.",
                     ["%d متقدماً" % len(PEOPLE)])]
    body.append(sec(1, "تكرار المهارات", table(["المهارة/المجال", "عدد المتقدمين الذين ذكروها", "التوزيع"], rows)))
    gaps = "".join("<h3>%s</h3><p>%s</p>" % (e(k), e(v["missing"])) for k, v in ROLES.items())
    body.append(sec(2, "الفجوات الحرجة حسب الدور", gaps))
    notes = """<ul>
<li>ارتفاع التقييم الذاتي دون مشروعات (Python وPower BI وLooker وKobo) يحتاج اختباراً عملياً إلزامياً.</li>
<li>ضعف واضح في توثيق النتائج وقياس الأثر؛ كثير من المتقدمين يذكرون 'تحسين' دون رقم أو مؤشر.</li>
<li>فجوة في مراجعة مخرجات الذكاء الاصطناعي لدى شريحة؛ البعض يذكر 'المراجعة' دون موقف محدد.</li>
<li>ندرة أدلة على إدارة الشكاوى وتذاكر الدعم رغم كثرة من اختاروا الدعم الفني.</li>
<li>غياب نماذج Power BI/DAX واضحة مقابل وفرة شيتات Google Sheets.</li>
<li>ضعف في إدارة قنوات المركزي/اللامركزي مقابل وفرة الحديث عن 'التعاون' بشكل عام.</li>
<li>حالات الاستمارة الفارغة أو المكررة تحتاج إعادة تعبئة قبل المقابلة: علي صبحي، عبدالله ياسر، محمد سيد جمعة، Bassem، الشيماء أبو الخير، بسمله أمير، عبدالرحمن قاعود، بلال أحمد (حقول رقمية تالفة).</li>
</ul>"""
    body.append(sec(3, "ملاحظات عامة للجنة", notes))
    return page("المهارات والفجوات", "".join(body))


# ---------------------------------------------------------------------------
# صفحة متتابعي القطاعات
# ---------------------------------------------------------------------------
def build_sector_page():
    """كل المتقدمين لدور متابع قطاع بالمحافظات، مع مرشحين إضافيين، كعناوين قابلة للضغط."""
    direct = [p for p in PEOPLE if p["r"] == "متابع قطاع بالمحافظات"]
    direct_ids = {p["id"] for p in direct}
    uniq = unique_people()
    strong = [p for p in uniq if p["fm"]["sector"][0] == "مناسب بقوة" and p["id"] not in direct_ids]
    initial = [p for p in uniq if p["fm"]["sector"][0] == "مناسب مبدئياً" and p["id"] not in direct_ids]

    def entry(p, note=""):
        link = "applicants/%02d.html" % p["id"]
        chip = badge(p["fm"]["sector"][0])
        return """<div class="qbox" data-name="%s">
<div class="qq"><a href="%s">%02d — %s</a> %s <span class="mini">· %s · %s</span></div>
<div class="qmeta"><div><b>لمحة</b>%s</div><div><b> سبب الترشيح للدور</b>%s</div></div>%s
</div>""" % (e(p["n"]), link, p["id"], e(p["n"]), chip, e(p.get("g") or "—"), e(p["r"]),
             e(p["sm"][:190] + ("…" if len(p["sm"]) > 190 else "")), e(p["fm"]["sector"][1]),
             ("<div class='note'>%s</div>" % e(note)) if note else "")

    dsec = "".join(entry(p, "تقدّم مباشر للدور") for p in direct)
    ssec = "".join(entry(p) for p in strong) or '<p class="muted">لا مرشحين إضافيين بقوة.</p>'
    isec = "".join(entry(p) for p in initial) or '<p class="muted">لا مرشحين مبدئيين إضافيين.</p>'

    body = [masthead("دليل الدور", "متابعو قطاع بالمحافظات — كل المتقدمين",
                     "اضغط على أي اسم لفتح ملف المقابلة الكامل: الأدلة، مصفوفة الأدوار، الأسئلة الثابتة والمخصصة، وجدول التقييم.",
                     ["%d تقدم مباشر" % len(direct), "%d مرشح قوي" % len(strong), "%d مرشح مبدئي" % len(initial)])]
    body.append('<div class="card tight"><div class="toc"><a href="index.html">الرئيسية</a><a href="comparison.html">مصفوفة المقارنة</a><a href="search.html">بحث عام</a></div>'
                '<p class="muted" style="margin-top:12px">استخدم مربع البحث أعلى الصفحة لتصفية الأسماء.</p></div>')
    body.append(sec("A", "المتقدمون المباشرون للدور (%d)" % len(direct), dsec))
    body.append(sec("B", "مرشحون إضافيون — مناسب بقوة (%d)" % len(strong), ssec))
    body.append(sec("C", "مرشحون إضافيون — مناسب مبدئياً (%d)" % len(initial), isec))
    return page("متابعو القطاعات", "".join(body))


# ---------------------------------------------------------------------------
# بحث عام
# ---------------------------------------------------------------------------
def build_search():
    data = []
    for p in PEOPLE:
        bits = [p["n"], p["r"], p.get("s", ""), p.get("u", ""), p.get("g", ""), p["sm"]]
        bits += [x for item in p["ex"] for x in item[:4]]
        bits += [x for item in p["sk"] for x in item[:4]]
        bits += [x for item in p["cq"] for x in item]
        bits += [x[1] for x in p["fm"].values()]
        for a in p.get("al", []):
            bits += [a[0], a[1]] + list(a[2])
        data.append({"id": p["id"], "n": p["n"], "r": p["r"], "text": " | ".join(str(x) for x in bits if x)})
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    ui = """<header class="masthead"><div class="shell"><div class="brand"><span class="dot"></span> صُنّاع الحياة / IT المركزي</div>
<div class="kicker">أداة اللجنة</div><h1>بحث عام في ملفات المتقدمين</h1>
<p class="lede">ابحث بالاسم أو الدور أو مهارة أو موقف أو نص سؤال. النتائج ترجع إلى ملف المقابلة الكامل.</p>
<div class="hero-meta"><span class="chip hot"> searching __N__ تسجيلة</span><span class="chip">اسم + دور + أدلة + أسئلة</span></div></div></header>
<div class="card">
<div class="grid g2">
<div><label>كلمة البحث</label><input class="srch" id="q" style="width:100%" placeholder="مثال: Power BI، كوبو، 800 متطوع، قيادة فريق..." oninput="go()"></div>
<div><label>الدور المختار</label><select class="srch" id="role" style="width:100%" onchange="go()"><option value="">كل الأدوار</option>__ROLES__</select></div>
</div>
<p class="muted" id="count" style="margin-top:14px"></p><div id="res"></div></div>
<script>
const DATA=__DATA__;
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function go(){
 var q=document.getElementById('q').value.trim().toLowerCase();
 var r=document.getElementById('role').value;
 var out=[];
 DATA.forEach(function(d){
   if(r&&d.r!==r)return;
   var i=q?d.text.toLowerCase().indexOf(q):0;
   if(q&&i<0)return;
   var snip=q?d.text.slice(Math.max(0,i-70),i+150):d.text.slice(0,220);
   out.push('<div class="qbox"><div class="qq"><a href="applicants/'+String(d.id).padStart(2,'0')+'.html">'+esc(d.n)+'</a> <span class="mini">· '+esc(d.r)+' · ملف '+d.id+'</span></div><div class="qmeta"><div><b>مقطع مطابق</b>'+esc(snip)+(q?' …':'')+'</div></div></div>');
 });
 document.getElementById('count').textContent='عدد النتائج: '+out.length+(out.length>40?' (عرض أول 40.result)':'');
 document.getElementById('res').innerHTML=out.slice(0,40).join('');
}
go();
</script>""".replace(" searching __N__", "بحث في %d" % N_RECORDS).replace("40.result", "40 نتيجة")
    roles = "".join('<option value="%s">%s</option>' % (e(k), e(k)) for k in
                    ["مسؤول النوادي", "مسؤول المحافظات", "متابع قطاع بالمحافظات", "Data Team",
                     "Operation Manager", "Software", "AI", "الدعم الفني", "Code Makers Program Leader"])
    ui = ui.replace("__ROLES__", roles).replace("__DATA__", payload)
    return page("بحث عام", ui, searchbox=False)


# ---------------------------------------------------------------------------
# تنفيذ
# ---------------------------------------------------------------------------
def main():
    for p in PEOPLE:
        (OUT / "applicants" / ("%02d.html" % p["id"])).write_text(build_applicant(p), encoding="utf-8")
    (OUT / "index.html").write_text(build_index(), encoding="utf-8")
    (OUT / "search.html").write_text(build_search(), encoding="utf-8")
    (OUT / "question_bank.html").write_text(build_bank(), encoding="utf-8")
    (OUT / "sector_applicants.html").write_text(build_sector_page(), encoding="utf-8")
    (OUT / "comparison.html").write_text(build_comparison(), encoding="utf-8")
    (OUT / "alternatives.html").write_text(build_alternatives(), encoding="utf-8")
    (OUT / "skills_gaps.html").write_text(build_skills(), encoding="utf-8")
    print("Generated:", len(PEOPLE), "applicant files + 6 system files")


if __name__ == "__main__":
    main()
