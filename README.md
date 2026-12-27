# أطلس سوريا

صفحة عربية تفاعلية ودليل جغرافي. الموقع ثابت ويمكن تشغيله محليًا عبر خادم HTTP بسيط. تخدم ملفات `data/` الدليل والخرائط مباشرة.

## البيانات

يتضمن قسم «المصادر والتغطية» في الصفحة شرحًا وحدودًا للتغطية. تاريخ سريان خريطة الحدود المعروضة هو ١٧ كانون الأول ٢٠٢٠. يستخدم الدليل أيضًا مراجع أحدث لإسناد التقسيمات وتصحيحها دون رسم حدود تقديرية. تظل الأسماء العامة في المصادر العامة مصنّفة مواضع حيث لا يتوفر نوع أدق.

- تُنسب بيانات OpenSyria إلى إصدار 0.1.5 ومصادره المذكورة في الدليل (CC BY 4.0).
- يعتمد ملف `data/directory.json` جزئيًا على تنزيل [جهات سورية](https://jihat.org/settlements) المؤرّخ في ٢٢ كانون الأول ٢٠٢٦. يتاح ملف قاعدة البيانات المشتقة بموجب [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)، مع نسب البيانات إلى مصادرها ومساهمي OpenStreetMap. يشمل الملف البيانات التي يستخدمها الأطلس كاملةً دون واجهة العرض.
- تستند الحدود إلى [OCHA / HDX](https://data.humdata.org/dataset/cod-ab-syr). تعرض الخريطة العامة بيانات [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/)، وعند التكبير تفاصيل الطرق والمياه من [مساهمي OpenStreetMap](https://www.openstreetmap.org/copyright) عبر [Geofabrik](https://download.geofabrik.de/asia/syria/index.html). تتاح قاعدة الخرائط المشتقة في `data/osm/` بموجب ODbL 1.0.
- تسجّل طبقة القرى التاريخية المواضع المصنّفة تاريخية أو مهجورة أو مدمّرة في [GeoNames](https://www.geonames.org/export/codes.html) داخل الحدود المرجعية، إلى جانب التوثيق التحريري الموجز في `scripts/places.json`. يُعد الوصف مرجعًا إلى تصنيف المصدر ولا يثبت وحده تاريخ التهجير أو سببه أو حالة السكن الراهنة.
- تحيل بطاقات مواضع في الجولان إلى صفحات [كتيّب المرصد](https://golan-marsad.org/wp-content/uploads/2025/09/map-book-ENG-25092025.pdf) عند تطابق الاسم والموقع. تظهر تقديرات السكان الواردة في الكتيّب مؤرّخة بعام ١٩٦٧. تحيل بطاقات أخرى إلى [دليل أسماء أماكن سوريا لعام ١٩٤٥](https://tpsalomonreinach.mom.fr/files/original/7fe0d2f82ee6a43ce8fff0d629c7b7b731203242.pdf) بعد مقارنة الأسماء وتحويل إحداثيات شبكة لامبرت إلى WGS84 ومراجعة الصفحة الأصلية.
- طبقة التضاريس مشتقة من [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/)، وطبقة القمم من GeoNames. تضم طبقة المعالم مواقع اليونسكو و[Pleiades](https://pleiades.stoa.org/downloads) ‏(CC BY 3.0) وإحداثيات المعالم المنشورة للعامة من [iDAI.gazetteer](https://gazetteer.dainst.org/) ‏(CC BY). تظهر المراجع المباشرة في بطاقات المواضع عند تطابق الاسم والموقع مع دليل المعهد الألماني للآثار أو مع [الدليل السرياني للمواضع](https://syriaca.org/geo/about.html) ‏(CC BY).
- تُراجع أسماء المواضع الإضافية وإحداثياتها وتصنيفها في نسخة OpenStreetMap عند مطابقتها مع قائمة جهات سورية. تبقى المواضع الملتبسة مع سجل قريب أو مع حدود المحافظات خارج الدليل حتى تتضح المطابقة، ويظهر عددها وأسباب تعليقها في تقرير التغطية.
- يسجّل `scripts/places.json` قرارات مراجعة المواضع خارج الحدود والإحالات إلى السجلات القائمة. يتضمن الدليل مواضع ساحلية ثبتت تسميتها وتبعيتها في دليل مديرية الإحصاء السوري لعام ١٩٥٢، مع إحداثيات وعناصر مرجعية من OpenStreetMap.
- تُطابق [جداول تعداد السكان والمساكن ٢٠٠٤ للمكتب المركزي للإحصاء السوري، التي نشرها تيم بيسبياتوف](https://pop-stat.mashke.org/syria-census-2004.htm) مع رموز أوتشا. يُراجع مجموع التجمعات مقابل إجمالي كل ناحية. يشترط التطابق الفريد داخل الناحية للتجمعات وداخل المدينة للأحياء. تُعرض الأرقام بتاريخها، وتبقى حالات التباس الأسماء دون إسناد.
- تتضمن المطابقة الإضافية للتعداد الأسماء البديلة المعروفة والفروق في أداة التعريف وتهجئات راجعها الأطلس. تُراجع المطابقة داخل الناحية أو المدينة، وتعطى الأولوية للسجلات المرتبطة سابقًا باسم مطابق.
- يحيل `scripts/displacement-references.json` إلى صفحات [دراسة المركز الأوروبي للدراسات الكردية](https://power-sharing-syria.ezks.org/wp-content/uploads/2024/07/All_AR.pdf#page=3) التي تسجّل تقديرات النزوح والمغادرة بين ٢٠١١ و٢٠٢٣ في جزء من قرى الشمال والشمال الشرقي. طوبقت الأسماء العربية، والأسماء الكردية أو البديلة عند توفرها، ضمن نطاق المنطقة في الدراسة. يربط الأطلس بالشاهد المؤرّخ لكل موضع، وتستند حالة السكن الراهنة إلى توثيق منفصل عند توافره.
- يسجّل `scripts/afrin-references.json` الإحالات إلى [فهرس قرى عفرين](https://www.afrinarchive.com/village-directory/village-directory.html) بعد مقارنة الأسماء والمواقع. نقاط التجمعات المضافة من نسخة OpenStreetMap المؤرّخة في ٢٥ كانون الأول ٢٠٢٦. أُدرجت النقطة عند توافق الفهرس وسجل الخريطة، والتحقق من تبعيتها لناحيتها وتمييزها عن التجمعات القريبة.

## تحديث ملفات الدليل والخريطة

يتطلب توليد الملفات Python مع shapely وpyshp وPillow وNumPy وopenpyxl. ضع ملفات إصدار OpenSyria `localities.json` و`governorates.json` و`districts.json` و`subdistricts.json` وملف Leaflet 1.9.4 باسم `leaflet.tgz` في `.inputs/`. أضف تنزيل جهات سورية باسم `jihat.zip`، وحزمتَي GeoNames `SY.zip` و`IL.zip` باسمَي `geonames.zip` و`geonames-il.zip`، وجدول [تجمعات أوتشا ٢٠٢٠](https://data.humdata.org/dataset/syrian-arab-republic-pop-places) باسم `ocha-settlements.xlsx`. يقارن برنامج التوليد الرموز المنشورة في جدول أوتشا مع نتائج الدليل ويعرض عدد المطابقات. لا يُضمَّن مجلد التنزيلات في المستودع.

احفظ صفحة جداول تعداد ٢٠٠٤ بترميز UTF-8 باسم `population-statistics-census-2004.htm` في مجلد المدخلات نفسه.

```text
python scripts/review_osm.py
python scripts/build_data.py path/to/ocha-syr-geojson.zip
python scripts/build_layers.py
python -m http.server 8000
```

يتوقع سكربت الطبقات أرشيفات Natural Earth المسمّاة `roads.zip` و`rivers.zip` و`lakes.zip` من طبقات 1:10m، وتنزيل [Pleiades GIS](https://atlantides.org/downloads/pleiades/gis/) باسم `pleiades-gis.zip`. يحمّل سكربت التضاريس بلاطات الارتفاع إلى مجلد الإدخال ثم ينتج صورة الخريطة المستخدمة.

لتحديث مرجع iDAI.gazetteer استخدم `python scripts/historical_sources.py .inputs/dainst-syria-public.json`. ضع ملفات XML من مجلد `data/places/tei` في [مستودع الدليل السرياني](https://github.com/srophe/syriaca-data/tree/05d74c295a59c7d7607829090a000fc2647944b6/data/places/tei) في أرشيف باسم `syriaca-site-records.zip` داخل مجلد المدخلات.

يتطلب فحص المواضع وبناء تفاصيل الطرق والمياه مكتبة osmium. ضع ملفَّي Geofabrik باسم `syria-latest.osm.pbf` و`neighbour-latest.osm.pbf` في مجلد الإدخال. يستخرج `review_osm.py` ملف الأدلة المسندة إلى عناصر OpenStreetMap، ويُعاد بناء طبقات الطرق والمياه باستخدام `python scripts/build_osm.py`.

## النشر والقياس

مسار النشر هو GitHub Pages من جذر فرع `main`. عنوان الصفحة الأساسي مثبت في وسم الرابط وفي خريطتي الموقع `sitemap.xml` و`sitemap.txt`. توفّر صيغة النص رابط الصفحة نفسه في أحد تنسيقات خرائط المواقع التي يدعمها Google. تضبط معرّفات القياس العامة في `analytics-config.js`. يبدأ التحميل بعد الموافقة، ويوقف سحبها القياس ويعيد تحميل الصفحة من دون سكربتات القياس. يمكن فحص التقرير الفوري بعد زيارة تجريبية عبر رابط الموقع المثبت.
