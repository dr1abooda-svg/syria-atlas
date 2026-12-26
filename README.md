# أطلس سوريا

صفحة عربية تفاعلية ودليل جغرافي. الموقع ثابت ويمكن تشغيله محليًا عبر خادم HTTP بسيط. تخدم ملفات `data/` الدليل والخرائط مباشرة.

## البيانات

يتضمن قسم «المصادر والتغطية» في الصفحة شرحًا وحدودًا للتغطية. تاريخ سريان خريطة الحدود المعروضة هو ١٧ كانون الأول ٢٠٢٠. يستخدم الدليل أيضًا مراجع أحدث لإسناد التقسيمات وتصحيحها دون رسم حدود تقديرية. تظل الأسماء العامة في المصادر العامة مصنّفة مواضع حيث لا يتوفر نوع أدق.

- تُنسب بيانات OpenSyria إلى إصدار 0.1.5 ومصادره المذكورة في الدليل (CC BY 4.0).
- يعتمد ملف `data/directory.json` جزئيًا على تنزيل [جهات سورية](https://jihat.org/settlements) المؤرّخ في ٢٢ كانون الأول ٢٠٢٦. يتاح ملف قاعدة البيانات المشتقة بموجب [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)، مع نسب البيانات إلى مصادرها ومساهمي OpenStreetMap. يشمل الملف البيانات التي يستخدمها الأطلس كاملةً دون واجهة العرض.
- تستند الحدود إلى [OCHA / HDX](https://data.humdata.org/dataset/cod-ab-syr). تعرض الخريطة العامة بيانات [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/)، وعند التكبير تفاصيل الطرق والمياه من [مساهمي OpenStreetMap](https://www.openstreetmap.org/copyright) عبر [Geofabrik](https://download.geofabrik.de/asia/syria/index.html). تتاح قاعدة الخرائط المشتقة في `data/osm/` بموجب ODbL 1.0.
- تسجّل طبقة القرى التاريخية المواضع المصنّفة تاريخية أو مهجورة أو مدمّرة في [GeoNames](https://www.geonames.org/export/codes.html) داخل الحدود المرجعية، إلى جانب التوثيق التحريري الموجز في `scripts/places.json`. يُعد الوصف مرجعًا إلى تصنيف المصدر ولا يثبت وحده تاريخ التهجير أو سببه أو حالة السكن الراهنة.
- طبقة التضاريس مشتقة من [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/)، وطبقة القمم من GeoNames، وأمثلة المعالم من قائمة اليونسكو.

## تحديث ملفات الدليل والخريطة

يتطلب توليد الملفات Python مع shapely وpyshp وPillow وNumPy. ضع ملفات إصدار OpenSyria `localities.json` و`governorates.json` و`districts.json` و`subdistricts.json` وملف Leaflet 1.9.4 باسم `leaflet.tgz` في `.inputs/`. أضف تنزيل جهات سورية باسم `jihat.zip`، وحزمتَي GeoNames `SY.zip` و`IL.zip` باسمَي `geonames.zip` و`geonames-il.zip`. لا يُضمَّن مجلد التنزيلات في المستودع.

```text
python scripts/build_data.py path/to/ocha-syr-geojson.zip
python scripts/build_layers.py
python -m http.server 8000
```

يتوقع سكربت الطبقات أرشيفات Natural Earth المسمّاة `roads.zip` و`rivers.zip` و`lakes.zip` من طبقات 1:10m. يحمّل سكربت التضاريس بلاطات الارتفاع إلى مجلد الإدخال ثم ينتج صورة الخريطة المستخدمة.

تُبنى تفاصيل الطرق والمياه باستخدام `python scripts/build_osm.py` مع مكتبة osmium. ضع ملفَّي Geofabrik باسم `syria-latest.osm.pbf` و`neighbour-latest.osm.pbf` في مجلد الإدخال.

## النشر والقياس

مسار النشر هو GitHub Pages من جذر فرع `main`. رابط الموقع المستهدف مثبت في وسم الرابط الأساسي وخريطة الموقع. تضبط معرّفات القياس العامة في `analytics-config.js`. يبدأ التحميل بعد الموافقة، ويوقف سحبها القياس ويعيد تحميل الصفحة من دون سكربتات القياس. يمكن فحص التقرير الفوري بعد زيارة تجريبية عبر رابط الموقع المثبت.
