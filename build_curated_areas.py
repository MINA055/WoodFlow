import json
from pathlib import Path

GOVS = [
    ("EG01", "القاهرة", "Cairo"),
    ("EG02", "الإسكندرية", "Alexandria"),
    ("EG03", "بورسعيد", "Port Said"),
    ("EG04", "السويس", "Suez"),
    ("EG11", "دمياط", "Damietta"),
    ("EG12", "الدقهلية", "Dakahlia"),
    ("EG13", "الشرقية", "Sharkia"),
    ("EG14", "القليوبية", "Kalyoubia"),
    ("EG15", "كفر الشيخ", "Kafr El-Shikh"),
    ("EG16", "الغربية", "Gharbia"),
    ("EG17", "المنوفية", "Menoufia"),
    ("EG18", "البحيرة", "Behera"),
    ("EG19", "الإسماعيلية", "Ismailia"),
    ("EG21", "الجيزة", "Giza"),
    ("EG22", "بني سويف", "Beni Suef"),
    ("EG23", "الفيوم", "Fayoum"),
    ("EG24", "المنيا", "Menia"),
    ("EG25", "أسيوط", "Assiut"),
    ("EG26", "سوهاج", "Suhag"),
    ("EG27", "قنا", "Qena"),
    ("EG28", "أسوان", "Aswan"),
    ("EG29", "الأقصر", "Luxor"),
    ("EG31", "البحر الأحمر", "Red Sea"),
    ("EG32", "الوادي الجديد", "New Valley"),
    ("EG33", "مطروح", "Matrouh"),
    ("EG34", "شمال سيناء", "North Sinai"),
    ("EG35", "جنوب سيناء", "South Sinai"),
]

# The 185 centre/markaz names are taken from the user's supplied "قائمة مراكز مصر" PDF.
# Prefixes such as "مركز" and "قسم" are intentionally omitted from customer-facing labels.
CENTRES = {
"EG21": [
("البدرشين","Al Badrashein"),("الصف","Al Saff"),("أطفيح","Atfih"),("العياط","Al Ayyat"),("الواحات البحرية","Bahariya Oasis"),("منشأة القناطر","Manshaat Al Qanater"),("أوسيم","Oseem"),("كرداسة","Kerdasa"),("أبو النمرس","Abu El Nomros")],
"EG14": [
("بنها","Banha"),("قليوب","Qalyub"),("القناطر الخيرية","Al Qanater Al Khayreya"),("الخانكة","Al Khanka"),("كفر شكر","Kafr Shukr"),("طوخ","Tukh"),("شبين القناطر","Shibin Al Qanater")],
"EG02": [("برج العرب","Borg El Arab")],
"EG18": [
("دمنهور","Damanhur"),("كفر الدوار","Kafr El Dawwar"),("رشيد","Rashid"),("إدكو","Edku"),("أبو المطامير","Abu El Matamir"),("أبو حمص","Abu Hummus"),("الدلنجات","El Delengat"),("المحمودية","El Mahmoudia"),("الرحمانية","El Rahmaniya"),("إيتاي البارود","Itay El Barud"),("حوش عيسى","Hosh Eissa"),("شبراخيت","Shubrakhit"),("كوم حمادة","Kom Hamada"),("بدر","Badr"),("وادي النطرون","Wadi El Natrun")],
"EG33": [
("مرسى مطروح","Marsa Matrouh"),("الحمام","El Hammam"),("العلمين","El Alamein"),("الضبعة","El Dabaa"),("النجيلة","El Negaila"),("سيدي براني","Sidi Barrani"),("السلوم","El Salloum"),("سيوة","Siwa")],
"EG11": [
("دمياط","Damietta"),("فارسكور","Faraskur"),("كفر سعد","Kafr Saad"),("الزرقا","El Zarqa"),("كفر البطيخ","Kafr El Bateekh")],
"EG12": [
("المنصورة","Mansoura"),("طلخا","Talkha"),("ميت غمر","Mit Ghamr"),("دكرنس","Dekernes"),("أجا","Aga"),("منية النصر","Minyet El Nasr"),("السنبلاوين","El Sinbillawain"),("بني عبيد","Bani Ebeid"),("المنزلة","El Manzala"),("تمي الأمديد","Tami El Amdid"),("الجمالية","El Gamaliya"),("شربين","Sherbin"),("المطرية","El Matareya"),("بلقاس","Belqas"),("ميت سلسيل","Mit Salsil"),("محلة دمنة","Mahallet Demna"),("نبروه","Nabrouh")],
"EG15": [
("كفر الشيخ","Kafr El Sheikh"),("دسوق","Desouk"),("فوه","Fouh"),("مطوبس","Metoubes"),("البرلس","El Borollos"),("الحامول","El Hamoul"),("بيلا","Biala"),("الرياض","El Reyad"),("سيدي سالم","Sidi Salem"),("قلين","Qallin")],
"EG16": [
("طنطا","Tanta"),("المحلة الكبرى","El Mahalla El Kubra"),("كفر الزيات","Kafr El Zayat"),("زفتى","Zefta"),("السنطة","El Santa"),("قطور","Qutour"),("بسيون","Basyoun"),("سمنود","Samannoud")],
"EG17": [
("شبين الكوم","Shebin El Kom"),("السادات","Sadat City"),("منوف","Menouf"),("أشمون","Ashmoun"),("الباجور","El Bagour"),("قويسنا","Quesna"),("بركة السبع","Berket El Sab"),("تلا","Tala"),("الشهداء","El Shohada")],
"EG13": [
("الزقازيق","Zagazig"),("منيا القمح","Minya El Qamh"),("بلبيس","Belbeis"),("مشتول السوق","Mashtoul El Souk"),("أبو حماد","Abu Hammad"),("ههيا","Hehia"),("أبو كبير","Abu Kebir"),("فاقوس","Faqous"),("الإبراهيمية","El Ibrahimia"),("ديرب نجم","Diarb Negm"),("كفر صقر","Kafr Saqr"),("أولاد صقر","Awlad Saqr"),("الحسينية","El Husseiniya")],
"EG19": [
("الإسماعيلية","Ismailia"),("فايد","Fayed"),("القنطرة شرق","El Qantara Sharq"),("القنطرة غرب","El Qantara Gharb"),("التل الكبير","El Tal El Kebir"),("أبو صوير","Abu Suwir"),("القصاصين الجديدة","El Qassaseen El Gedida")],
"EG34": [
("العريش","El Arish"),("الشيخ زويد","Sheikh Zuweid"),("رفح","Rafah"),("بئر العبد","Bir El Abd"),("الحسنة","El Hasana"),("نخل","Nakhl")],
"EG22": [
("بني سويف","Beni Suef"),("الواسطى","El Wasta"),("ناصر","Nasser"),("إهناسيا","Ehnasia"),("ببا","Biba"),("سمسطا","Sumusta"),("الفشن","El Fashn")],
"EG23": [
("الفيوم","Fayoum"),("طامية","Tamia"),("سنورس","Sannuris"),("إطسا","Etsa"),("إبشواي","Ibshawai"),("يوسف الصديق","Youssef El Seddik")],
"EG24": [
("المنيا","Minya"),("العدوة","El Adwa"),("مغاغة","Maghagha"),("بني مزار","Beni Mazar"),("مطاي","Matay"),("سمالوط","Samalout"),("أبو قرقاص","Abu Qurqas"),("ملوي","Mallawi"),("دير مواس","Deir Mawas")],
"EG25": [
("أسيوط","Assiut"),("ديروط","Dairut"),("منفلوط","Manfalut"),("القوصية","El Qusiya"),("أبنوب","Abnub"),("أبو تيج","Abu Tig"),("الغنايم","El Ghanayem"),("ساحل سليم","Sahel Selim"),("البداري","El Badari"),("صدفا","Sidfa"),("الفتح","El Fath")],
"EG32": [
("الخارجة","El Kharga"),("باريس","Paris"),("الداخلة","El Dakhla"),("الفرافرة","El Farafra"),("بلاط","Balat")],
"EG26": [
("سوهاج","Sohag"),("أخميم","Akhmim"),("البلينا","El Balyana"),("المراغة","El Maragha"),("المنشأة","El Monshaa"),("دار السلام","Dar El Salam"),("جرجا","Girga"),("جهينة","Juhayna"),("ساقلته","Saqaltah"),("طما","Tama"),("طهطا","Tahta"),("العسيرات","El Osayrat")],
"EG27": [
("قنا","Qena"),("أبو تشت","Abu Tesht"),("نجع حمادي","Nag Hammadi"),("دشنا","Deshna"),("الوقف","El Waqf"),("قفط","Qift"),("نقادة","Naqada"),("قوص","Qus"),("فرشوط","Farshout")],
"EG29": [
("الزينية","Ezbet El Zeniya"),("البياضية","El Bayadieya"),("القرنة","El Qurna"),("أرمنت","Armant"),("الطود","El Tod"),("إسنا","Esna")],
"EG28": [
("أسوان","Aswan"),("دراو","Daraw"),("كوم أمبو","Kom Ombo"),("نصر النوبة","Nasr El Nuba"),("إدفو","Edfu")],
}

# Well-known city neighbourhoods supplement the 185-centre reference in highly urban governorates.
URBAN = {
"EG01": [("مدينة نصر","Nasr City"),("مصر الجديدة","Heliopolis"),("المعادي","Maadi"),("التجمع الخامس","Fifth Settlement"),("القاهرة الجديدة","New Cairo"),("الشروق","El Shorouk"),("الزمالك","Zamalek"),("وسط البلد","Downtown Cairo")],
"EG02": [("سموحة","Smouha"),("سيدي جابر","Sidi Gaber"),("ميامي","Miami"),("العصافرة","Asafra"),("المنتزه","Montaza"),("المندرة","Mandara"),("أبو قير","Abu Qir"),("العجمي","Agami"),("محرم بك","Moharam Bek"),("كرموز","Karmouz")],
"EG03": [("حي الشرق","El Sharq"),("حي العرب","El Arab"),("حي المناخ","El Manakh"),("حي الضواحي","El Dawahy"),("حي الزهور","El Zohour")],
"EG04": [("السويس","Suez"),("الأربعين","El Arbaeen"),("عتاقة","Ataqa"),("فيصل","Faisal")],
"EG21": [("مدينة 6 أكتوبر","6th of October City"),("الشيخ زايد","Sheikh Zayed"),("الهرم","El Haram"),("فيصل","Faisal"),("الدقي","Dokki"),("العجوزة","Agouza")],
"EG31": [("الغردقة","Hurghada"),("رأس غارب","Ras Gharib"),("سفاجا","Safaga"),("القصير","El Quseir"),("مرسى علم","Marsa Alam"),("الشلاتين","Shalateen")],
"EG35": [("شرم الشيخ","Sharm El Sheikh"),("الطور","El Tor"),("دهب","Dahab"),("نويبع","Nuweiba"),("سانت كاترين","Saint Catherine"),("طابا","Taba")],
}

# Areas in the 22-centre governorates plus their practical city areas where useful.
areas_by_gov = {}
for code, entries in CENTRES.items():
    areas_by_gov.setdefault(code, []).extend(entries)
for code, entries in URBAN.items():
    areas_by_gov.setdefault(code, []).extend(entries)

# The reference has one centre in Alexandria; the centre list plus the curated neighbourhoods are complete enough for delivery selection.
records = []
for gov_code, gov_ar, gov_en in GOVS:
    for index, (ar, en) in enumerate(areas_by_gov.get(gov_code, []), start=1):
        records.append({
            "governorate_code": gov_code,
            "governorate_ar": gov_ar,
            "governorate_en": gov_en,
            "name_ar": ar,
            "name_en": en,
            "sort_order": index,
        })

# Check the 185-centre reference count before adding urban-only delivery zones.
centre_count = sum(len(v) for v in CENTRES.values())
assert centre_count == 185, f"Expected 185 centres from reference; found {centre_count}"
# No duplicate Arabic names per governorate and no administrative prefixes in customer-facing names.
seen = set()
for row in records:
    key = (row["governorate_code"], row["name_ar"])
    assert key not in seen, f"Duplicate area: {key}"
    seen.add(key)
    assert not row["name_ar"].startswith(("مركز ", "قسم ")), row["name_ar"]

out = {
    "source_pdf": "601995560-قائمة-مراكز-مصر.pdf",
    "reference_center_count": centre_count,
    "curated_delivery_area_count": len(records),
    "governorates": [{"code": c, "name_ar": a, "name_en": e} for c,a,e in GOVS],
    "areas": records,
}
path = Path(__file__).parent / "store" / "data" / "egypt_admin" / "woodflow_delivery_areas.json"
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Wrote {path} with {len(GOVS)} governorates, {centre_count} referenced centres and {len(records)} total clean delivery areas.")
