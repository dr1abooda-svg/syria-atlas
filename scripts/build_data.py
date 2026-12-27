"""Build the static atlas data from dated inputs. See README for sources."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import shutil
import tarfile
import unicodedata
from urllib.parse import quote
import zipfile

from match_census import CENSUS_SOURCE, matching_counts, ocha_rows, read_census

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / ".inputs"
DATA = ROOT / "data"
NATIONAL_GAZETTEER_VOLUMES = {"2": "الثاني", "3": "الثالث", "4": "الرابع", "5": "الخامس"}
ADMINISTRATIVE_SOURCE = "syria-admin-1952"
ADMINISTRATIVE_SCAN = "https://mc.dlib.nyu.edu/files/books/aub_aco004070/aub_aco004070_lo.pdf"
ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
EUPHRATES_STUDY = "https://damascusinstitute.org/wp-content/uploads/2022/07/%D8%B1%D8%AD%D9%84%D8%A9-%D8%A7%D9%84%D8%BA%D9%85%D8%B1-1.pdf"

LINKS = {
    "opensyria": ["OpenSyria، إصدار 0.1.5 (تموز ٢٠٢٦)، CC BY 4.0", "https://opensyria.org/datasets/geography"],
    "boundaries": ["OCHA / HDX، الحدود الإدارية، تاريخ سريان ملف العرض ١٧ كانون الأول ٢٠٢٠", "https://data.humdata.org/dataset/cod-ab-syr"],
    "hdx-syr-populated-places": ["OCHA / HDX، دليل التجمعات السكانية", "https://data.humdata.org/dataset/syrian-arab-republic-pop-places"],
    "geonames-sy": ["GeoNames، دليل الأسماء الجغرافية، CC BY 4.0", "https://www.geonames.org/export/"],
    "wikidata": ["Wikidata، بيانات CC0", "https://www.wikidata.org/wiki/Wikidata:Licensing"],
    "geoboundaries-syr": ["geoBoundaries، الحدود الإدارية", "https://www.geoboundaries.org/"],
    "uscb-syria-population": ["البيانات الإدارية والسكانية المؤرخة، HDX", "https://data.humdata.org/dataset/syria-subnational-boundaries-and-tabular-data"],
    CENSUS_SOURCE: ["المكتب المركزي للإحصاء السوري، تعداد السكان والمساكن ٢٠٠٤، جداول نشرها تيم بيسبياتوف", "https://pop-stat.mashke.org/syria-census-2004.htm"],
    "tirej-kurdo": ["تيريج عفرين، قرى ناحية بلبل، كردو، ٢٠١٣", "https://www.tirejafrin.com/site/kura%20afrin%20%20%20bilbile%20-%20Kurdo.htm"],
    "daraa-press-jubeiliye": ["درعا برس، توثيق قرية الجبيلية في ريف نوى", "https://daraapress.com/%D9%86%D9%88%D8%A7%D8%AD%D9%8A-%D9%88%D9%82%D8%B1%D9%89-%D8%AF%D8%B1%D8%B9%D8%A7/%D8%A7%D9%84%D8%AC%D8%A8%D9%8A%D9%84%D9%8A%D8%A9/"],
    "north-press-afnan-cotton": ["نورث برس، زراعة القطن في ريف الرقة الجنوبي، ٢٠٢٠", "https://npasyria.com/39606/"],
    "syria-census-2004-ariha": ["المكتب المركزي للإحصاء السوري، الجدول الأصلي لناحية مركز أريحا، تعداد ٢٠٠٤", "https://web.archive.org/web/20130206104040id_/http://www.cbssyr.org/new%20web%20site/General_census/census_2004/NH/TAB07-24-2004.htm"],
    "jihat": ["جهات سورية، دليل مقارن للأسماء والتبعية", "https://jihat.org/settlements"],
    "odbl": ["مساهمو OpenStreetMap، رخصة قاعدة البيانات المفتوحة ODbL 1.0", "https://www.openstreetmap.org/copyright"],
    "geofabrik": ["Geofabrik، ملفات سوريا والمنطقة المجاورة للطرق والمياه", "https://download.geofabrik.de/asia/syria/index.html"],
    "aleppo-admin": ["محافظة حلب، المناطق الإدارية", "https://news.aleppo.gov.sy/regions/"],
    "marsad": ["المرصد، خريطة الجولان السوري المحتل", "https://golan-marsad.org/wp-content/uploads/Map-arabic-24.1.pdf"],
    "marsad-communities-en": ["المرصد ونزيه بريك، كتيّب توثيق التجمعات المدمّرة في الجولان", "https://golan-marsad.org/wp-content/uploads/2025/09/map-book-ENG-25092025.pdf"],
    "marsad-communities-ar": ["المرصد ونزيه بريك، التجمعات السكنية التي هُدمت في الجولان، النسخة العربية", "https://golan-marsad.org/wp-content/uploads/2021/12/map-book-2.pdf"],
    "syria-gazetteer-1945": ["دليل أسماء أماكن سوريا المأهولة، مصلحة الخرائط الفرنسية في المشرق، ١٩٤٥", "https://tpsalomonreinach.mom.fr/files/original/7fe0d2f82ee6a43ce8fff0d629c7b7b731203242.pdf"],
    "ayyub-syriac-names": ["برصوم يوسف أيوب، الأصول السريانية في أسماء المدن والقرى السورية، طبعة ٢٠٠٠", "https://www.syriac-eschool.com/wp-content/uploads/2022/03/4-3.pdf"],
    **{
        f"national-gazetteer-{volume}": [
            f"المعجم الجغرافي للقطر العربي السوري، المجلد {title}",
            "https://archive.org/details/SYR1992ARAR/" + quote(f"المعجم الجغرافي للقطر العربي السوري - المجلد {title}", safe=""),
        ] for volume, title in NATIONAL_GAZETTEER_VOLUMES.items()
    },
    "habbuba-tell-encyclopedia": ["الموسوعة العربية، تل حبوبة الكبيرة", "https://arab-ency.com.sy/overview/159971"],
    "euphrates-resettlement": ["حسن عبد الله الخلف، رحلة الغمر، دراسة اجتماعية إحصائية (٢٠٢٢)", EUPHRATES_STUDY],
    "euphrates-sites-map": ["الهيئة العامة لمشروع الفرات، خريطة المواقع الأثرية، منشورة في دراسة رحلة الغمر", EUPHRATES_STUDY + "#page=8"],
    "euphrates-survey": ["توني ويلكنسون، مسح مواقع بحيرة الفرات، منشورات معهد الدراسات الشرقية بجامعة شيكاغو (٢٠٠٤)", "https://isac-assets.s3.amazonaws.com/isac-publications/OIP124.pdf#page=311"],
    "euphrates-historic-map-north": ["خدمة الخرائط الأمريكية، لوحة جرابلس من سلسلة سوريا ١:٢٠٠٬٠٠٠، أربعينيات القرن العشرين", "https://commons.wikimedia.org/wiki/File:Map_by_the_US_Army_Map_Service_-_Djerablous_-_syria_200k_-_txu-pclmaps-oclc-6634114-djerablous-nj-37-3.jpg"],
    "euphrates-historic-map-south": ["خدمة الخرائط الأمريكية، لوحة الرصافة من سلسلة سوريا ١:٢٠٠٬٠٠٠، أربعينيات القرن العشرين", "https://commons.wikimedia.org/wiki/File:Map_by_the_US_Army_Map_Service_-_Ressafe_-_syria_200k_-_txu-pclmaps-oclc-6634114-ressafe-ni-37-21.jpg"],
    "dibsi-harvard": ["جامعة هارفارد، حفريات الإنقاذ في دبسي فرج", "https://whitelevy.fas.harvard.edu/dibsi-faraj-life-citadel-euphrates-results-rescue-excavation-tabqa-dam-project"],
    "dibsi-kelsey": ["متحف كيلسي بجامعة ميشيغان، تقرير حفريات دبسي فرج قبل الغمر", "https://lsa.umich.edu/content/dam/kelsey-assets/kelsey-publications/pdfs/in-the-field.pdf#page=53"],
    "tell-fray-location": ["دليل Pleiades، موقع تل الفرّي التقريبي", "https://pleiades.stoa.org/places/687315572"],
    "euphrates-rescue-excavations": ["تقرير إنقاذ آثار الفرات، المجلس الدولي للمعالم والمواقع، ص ٦٦", "https://www.icomos.org/public/monumentum/vol17/vol17_3.pdf#page=10"],
    "tell-selenkahiye-study": ["قاعدة الأدلة النباتية الأثرية في شرق المتوسط والشرق الأدنى، تل سلنقاهية", "https://ademnes.de/db/site.php?s=872"],
    "tell-selenkahiye-location": ["دليل Pleiades، الموضع التقريبي لتل سلنقاهية", "https://pleiades.stoa.org/places/598359946"],
    "tell-anab-al-safina": ["صحيفة روناهي، تل عناب السفينة والمدافن البيزنطية التي غمرتها المياه", "https://ronahi.net/?p=13360"],
    "amnesty-north-2015": ["منظمة العفو الدولية، النزوح القسري وعمليات هدم المنازل في شمال سوريا، ٢٠١٥", "https://www.amnesty.org/en/wp-content/uploads/sites/9/2021/05/MDE2425032015ARABIC.pdf"],
    "east-ghouta-bahariyeh": ["زمان الوصل، تقرير سيريا ريبورت عن هدم المباني في البحارية", "https://www.zamanalwsl.net/news/article/136003"],
    "east-ghouta-marj": ["سوريا اليوم ٢٤، تقرير عن الدمار في قرى المرج بالغوطة الشرقية", "https://www.syria-today.org/قرى-في-غوطة-دمشق-ممسوحة-والسلطات-تمنع/"],
    "maaret-harma-return": ["سيريا ريبورت، العودة إلى معرّة حرمة وتحديات إعادة الإعمار", "https://hlp.syria-report.com/حقوق-السكن-والأراضي-والممتلكات/عودة-النازحين-الى-قرى-ريف-إدلب-الجنوبي/"],
    "maaret-harma-recovery": ["سانا، أولويات التعافي وإعادة الإعمار في معرّة حرمة، ٢٠٢٦", "https://sana.sy/services/2653104/"],
    "maarret-countryside-recovery": ["سانا، تفاوت العودة مع حجم الدمار في ريف معرّة النعمان، ٢٠٢٦", "https://sana.sy/locals/2479783/"],
    "idlib-villages-2019": ["الجزيرة، شهادات الأهالي العائدين إلى قرى شمال سوريا أثناء الهدنة، ٦ آب ٢٠١٩", "https://www.aljazeera.net/politics/2019/8/6/قرية-سواها-القصف-بالأرض-وجدها-أهلها"],
    "hama-villages-return": ["الجزيرة، عودة عائلات إلى قرى ريف حماة، ١٥ نيسان ٢٠٢٥", "https://www.aljazeera.net/politics/2025/4/15/ريف-حماة-المدمر-العودة-من-المخيمات"],
    "kafr-nabudah-return": ["سوريا ٢٤، آثار الدمار وعودة أسر إلى كفرنبودة", "https://www.sy-24.com/154218/"],
    "quniyah-dec-2026": ["أسوشيتد برس، عودة أهالٍ إلى القنية في إدلب، كانون الأول ٢٠٢٦", "https://apnews.com/article/826c066930cc8fae0c7bce9e65f0dfd3"],
    "rahha-water": ["الحوليات الأثرية العربية السورية، تقديس الماء في جنوبي سورية، قناة الرحى", "https://syrbook.gov.sy/wp-content/uploads/2023/07/Book712-713.pdf#page=186"],
    "kafr-1925": ["المركز الإسلامي للدراسات الاستراتيجية، معركة الكفر في الثورة السورية الكبرى", "https://www.iicss.iq/?id=4045"],
    "sheikh-saad-heritage": ["درعا ٢٤، آثار الشيخ سعد ومعالمها", "https://daraa24.org/الشيخ-سعد/"],
    "great-karatin-archaeology": ["صحيفة الثورة، كراتين الكبير والمدينة الأثرية شرقي المعرة", "https://thawra.sy/local/تاروتين-إمبوريوم-عنبر-للتجارة/"],
    "karatin-stephen-map": ["أطلس Vici، موضع كنيسة القديس إسطفانوس في تاروتيا", "https://vici.org/vici/69656"],
    "dalloza-map": ["أطلس Vici، الموقع المرجعي لدللوزة", "https://vici.org/vici/67716"],
    "hazarine-site-monitor": ["مبادرة حماية التراث، تقرير تل حزارين الأثري، نيسان ٢٠١٨", "https://hpi.tda-sy.org/ar/content/614/618/تقارير-مراقبي-الموقع/تل-حزارين-الأثري"],
    "bizzos-ifpo-photo": ["أرشيف المعهد الفرنسي للشرق الأدنى، توثيق كنيسة بيزوس وإحداثياتها", "https://commons.wikimedia.org/wiki/File:Syrie_du_Nord,_gouvernorat_d%27Idlib,_Ruweiha,_%C3%A9glise_de_Bissos_(M%C3%A9diHAL_3199696).jpg"],
    "marsad-suhaita": ["المرصد، الحق في التخطيط والسكن", "https://golan-marsad.org/ar/الحق-في-التخطيط-والسكن-2/"],
    "golan-encyclopedia": ["الموسوعة العربية، الجولان السوري المحتل", "https://arabica.dohainstitute.org/Pages/the-occupied-syrian-golan.aspx"],
    "golan-village-history": ["دراسة مستوطنات الجولان في أواخر العهد العثماني، وفيها الصرمان والمدارية", "https://ngsba.org/wp-content/uploads/2025/01/Excavations-at-Naaran-and-Farj_978-0-87820-241-6.pdf#page=53"],
    "naaran-excavations": ["كيت رافائيل، أعمال التنقيب في نعران وأطوار عمرانها", "https://ngsba.org/wp-content/uploads/2025/01/Excavations-at-Naaran-and-Farj_978-0-87820-241-6.pdf#page=90"],
    "ain-fit-cultural-map": ["اتجاهات، دراسة الموارد الثقافية والذاكرة المحلية لعين فيت", "https://ettijahat.org/uploads/research_booklet_1st_edition__ar_.pdf#page=12"],
    "deir-sras-testimony": ["عنب بلدي، شهادة أحد أهالي دير سراس عن تهجير القرية", "https://www.enabbaladi.net/808604/"],
    "marsad-buffer-settlements": ["المرصد، التجمعات السكنية في المنطقة العازلة، موقع القحطانية", "https://golan-marsad.org/wp-content/uploads/2025/10/The-Israeli-Occupation-The-residential-communities-in-the-buffer-zone.pdf#page=3"],
    "quneitra-buffer-north": ["نزيه بريك، المرصد، وصف تجمعات شمال القنيطرة، نيسان ٢٠٢٥", "https://golan-marsad.org/wp-content/uploads/2025/10/The-Israeli-Occupation-The-residential-communities-in-the-buffer-zone.pdf#page=2"],
    "quneitra-buffer-central": ["نزيه بريك، المرصد، وصف تجمعات وسط القنيطرة والرفيد، نيسان ٢٠٢٥", "https://golan-marsad.org/wp-content/uploads/2025/10/The-Israeli-Occupation-The-residential-communities-in-the-buffer-zone.pdf#page=3"],
    "quneitra-buffer-villages": ["نزيه بريك، المرصد، وصف قرى خان أرنبة وكودنة ومزارعها، نيسان ٢٠٢٥", "https://golan-marsad.org/wp-content/uploads/2025/10/The-Israeli-Occupation-The-residential-communities-in-the-buffer-zone.pdf#page=4"],
    "quneitra-buffer-south": ["نزيه بريك، المرصد، وصف قرى صيدا الجولان ووادي طعيم، نيسان ٢٠٢٥", "https://golan-marsad.org/wp-content/uploads/2025/10/The-Israeli-Occupation-The-residential-communities-in-the-buffer-zone.pdf#page=5"],
    "quneitra-salam-decision": ["سانا، قرار وزارة الإدارة المحلية والبيئة بتعديل الاسم العقاري إلى السلام، ٢٠٢٦", "https://sana.sy/locals/2559035/"],
    "quneitra-administrative-history": ["التاريخ السوري المعاصر، إحداث محافظة القنيطرة وتبعيتها الإدارية", "https://syrmh.com/2022/10/21/%D8%A7%D9%84%D8%AA%D9%82%D8%B3%D9%8A%D9%85%D8%A7%D8%AA-%D8%A7%D9%84%D8%A5%D8%AF%D8%A7%D8%B1%D9%8A%D8%A9-%D9%81%D9%8A-%D8%A7%D9%84%D9%82%D9%86%D9%8A%D8%B7%D8%B1%D8%A9/"],
    "quneitra-jabata-forest": ["عنب بلدي، محمية جباتا الخشب وطرنجة، ٢٠٢٢", "https://www.enabbaladi.net/555801/"],
    "quneitra-jabata-history": ["اكتشف سورية، جباتا الخشب وعمران السفوح الشرقية لجبل الشيخ", "https://www.discover-syria.com/bank/5014"],
    "quneitra-bir-ajam-history": ["عنب بلدي، تاريخ بئر عجم وعمرانها ومواضعها الطبيعية", "https://www.enabbaladi.net/835629/"],
    "quneitra-agriculture": ["اكتشف سورية، مديرية زراعة القنيطرة، جغرافية الزراعة في المحافظة", "https://www.discover-syria.com/print/14030"],
    "quneitra-cave-survey": ["اكتشف سورية، توثيق مغاور حضر وجبا", "https://www.discover-syria.com/print/14033"],
    "quneitra-khan-arnaba-history": ["المدن، القنيطرة وخانات طريق دمشق، ٢٠٢٦", "https://www.almodon.com/amp/culture/2026/02/02/%D8%A7%D9%84%D9%82%D9%86%D9%8A%D8%B7%D8%B1%D8%A9%D8%B9%D8%A7%D8%B5%D9%85%D8%A9-%D8%A7%D9%84%D8%B4%D8%AA%D8%A7%D8%AA-%D8%A7%D9%84%D8%B4%D8%B1%D9%83%D8%B3%D9%8A"],
    "quneitra-golan-agriculture": ["المرصد، المحميات الطبيعية وأراضي القرى السورية في الجولان المحتل", "https://golan-marsad.org/wp-content/uploads/2022/01/%D8%A7%D9%84%D9%85%D8%AD%D9%85%D9%8A%D8%A7%D8%AA-%D8%A7%D9%84%D8%B7%D8%A8%D9%8A%D8%B9%D9%8A%D8%A9-%D9%81%D9%8A-%D8%A7%D9%84%D8%AC%D9%88%D9%84%D8%A7%D9%86-%D8%A7%D9%84%D9%85%D8%AD%D8%AA%D9%84.docx.pdf#page=6"],
    "quneitra-banias-history": ["الموسوعة العربية، بانياس الجولان", "https://arab-ency.com.sy/details/14678"],
    "quneitra-banias-pleiades": ["دليل Pleiades، بانياس القديمة وقيصرية فيليبس", "https://pleiades.stoa.org/places/678324"],
    "quneitra-banias-excavations": ["حوليات الحفريات الأثرية، تقرير حرم بانياس بالقرب من المغارة", "https://hadashot.iaa.org.il/report_detail_eng.aspx?id=26675"],
    "quneitra-subayba-towers": ["موشيه هرتال وآخرون، تقرير حفريات برجي قلعة الصبيبة", "https://publications.iaa.org.il/iaareports/66/"],
    "quneitra-subayba-position": ["Mapcarta، الموقع المرجعي لقلعة الصبيبة استنادًا إلى OpenStreetMap", "https://mapcarta.com/W165391691"],
    "quneitra-ram-encyclopedia": ["موسوعة الآثار في سورية، بركة رام", "https://mail.arab-ency.com.sy/archeology/details/166295"],
    "quneitra-ram-excavations": ["نعمة غورين إنبار، الأدوات الحجرية في موقع بركة رام وإحداثيات التنقيب، ١٩٨٥", "https://www.persee.fr/doc/paleo_0153-9345_1985_num_11_1_4358"],
    "quneitra-khasfin-history": ["كميل ساري، خسفين، توثيق الشواهد التاريخية والبيزنطية", "https://haifanet.co.il/wp-content/uploads/2018/02/ZHARe00-3.pdf#page=27"],
    "quneitra-majduliya-history": ["أهلًا، تقرير ميداني عن مجدولية القديمة وينابيعها وعمرانها", "https://ahlan.co.il/full.php?id=87101"],
    "quneitra-dabura-history": ["آفاق البيئة والتنمية، الدبورة وآثار القرى المجاورة، ٢٠٢٣", "https://www.maan-ctr.org/magazine/article/4014/"],
    "ayn-al-arab-history": ["بي بي سي عربي، بدايات التجمّع ومحطة سكة الحديد في كوباني / عين العرب", "https://www.bbc.com/arabic/articles/c8j9pj0xjkdo"],
    "golan-settlements": ["الموسوعة العربية، الجولان", "https://arab-ency.com.sy/details/9925"],
    "ezks-displacement": ["سيامند حاجو وإيفا سافيلسبرغ، دراسة مقارنة للسكان والنزوح بين ٢٠١٠ و٢٠٢٣", "https://power-sharing-syria.ezks.org/wp-content/uploads/2024/07/All_AR.pdf"],
    "hasakah-amuda-1971": ["تبديل أسماء قرى في عامودا والقامشلي، الجريدة الرسمية السورية، العدد ٥٠ لعام ١٩٧١، في نسخة وثائقية", "https://www.kurdipedia.org/files/books/2018/174013.PDF?ver=132031480370000000#page=182"],
    "syrmh-amuda": ["التاريخ السوري المعاصر، عامودا وقائمة قرى الناحية في المعجم الجغرافي", "https://syrmh.com/2026/01/12/عامودة/"],
    "jazira-municipalities-1927": ["قرار تشكيل بلديات القامشلي وعامودا ورأس العين رقم ٦٩٨ لعام ١٩٢٧، التاريخ السوري المعاصر", "https://syrmh.com/2019/01/19/قرار-تأسيس-بلدات-القامشلي-وعامودا-ورأس-العين/"],
    "amuda-shajra-afp": ["وكالة الصحافة الفرنسية عبر البيان، شهادة من قرية شجرة عن اسم جولدارا", "https://www.albayan.ae/one-world/arabs/2016-10-24-1.2741208"],
    "amuda-sanjas-ark": ["آرك نيوز، شهادة عن قريتي راية خليل وراية غربي واسميهما السابقين", "https://www.arknews.net/ar/node/18983"],
    "darbasiyah-names": ["مركز توثيق الانتهاكات في شمال سوريا، الأسماء السابقة واللاحقة لقرى الدرباسية", "https://vdc-nsy.com/تعريب-أسماء-المدن-والقرى-الكردية-في-شم/تعريب-أسماء-قرى-مركز-وناحية-ـ-دربيسيي-ـ"],
    "qamishli-telhamis-names": ["مركز توثيق الانتهاكات في شمال سوريا، الأسماء السابقة واللاحقة لقرى القامشلي وتل حميس", "https://vdc-nsy.com/تعريب-أسماء-المدن-والقرى-الكردية-في-شم/تعريب-أسماء-قرى-مركز-وناحية-ـ-قامشلو-ـ-ا"],
    "bexce-archive": ["أرشيف عفرين، بخجة وأسماؤها البديلة", "https://www.afrinarchive.com/village_sites/B%C3%AAx%C3%A7e.html"],
    "afrin-archive": ["أرشيف عفرين، فهرس القرى ومراجع تاريخها المحلي", "https://www.afrinarchive.com/village-directory/village-directory.html"],
    "afrin-geography": ["محمد عبدو علي، جبل الكرد (عفرين)، دراسة جغرافية", "https://www.tirejafrin.com/wordpress/wp-content/uploads/tirej-archive/73/7304595f44568209875111368ed3e364afcac8f0dd13b2184894b4032590b46d.pdf"],
    "afrin-toponymy": ["محمد عبدو علي، أصل التسميات في منطقة جبل الكرد ومعانيها", "https://kulilk.com/portal/node/19013"],
    "jindires-2023-unosat": ["مركز الأمم المتحدة للأقمار الصناعية، تقييم أضرار زلزال جنديرس في ١١ شباط ٢٠٢٣", "https://unosat.org/products/3491"],
    "gindaros-iranica": ["الموسوعة الإيرانية، جنداروس وتوثيقها التاريخي", "https://www.iranicaonline.org/articles/gindaros/"],
    "gindaros-oxford": ["متحف الأشموليان، سجل العملات المكتشفة في تل جنديرس", "https://chre.ashmus.ox.ac.uk/hoard/20581"],
    "sqa-encyclopedia": ["الموسوعة العربية، السقيلبية", "https://arab-ency.com.sy/details/161691"],
    "masyaf-encyclopedia": ["الموسوعة العربية، مصياف", "https://arab-ency.com.sy/details/11383"],
    "masyaf-citadel": ["Archnet، توثيق قلعة مصياف", "https://next.archnet.org/sites/4143"],
    "deir-salib-churches": ["أوابد سورية، توثيق كنيستي دير الصليب", "https://monumentsofsyria.com/places/deir-soleib-west-church/"],
    "asharneh-excavations": ["ميشيل فورتان، نتائج بعثة التنقيب الكندية في تل العشارنة", "https://www.brepols.net/products/IS-9782503522913-1"],
    "asharneh-cdli": ["مبادرة المكتبة الرقمية للنصوص المسمارية، تل العشارنة وتونيب", "https://cdli.earth/proveniences/405"],
    "zayzun-ifrc": ["الاتحاد الدولي لجمعيات الصليب الأحمر والهلال الأحمر، تقرير الاستجابة لفيضانات زيزون، ٢٠٠٢", "https://www.ifrc.org/fr/docs?file=appeals%2F02%2F150202.pdf"],
    "zayzun-nasa": ["مرصد الأرض لدى ناسا، صور فيضانات سهل الغاب إثر انهيار سد زيزون", "https://science.nasa.gov/earth/earth-observatory/flooding-caused-by-the-collapse-of-the-zeyzoun-dam-syria-2508/"],
    "zayzun-new-map": ["سوريون من أجل الحقيقة والعدالة، خريطة موضع زيزون الجديدة", "https://stj-sy.org/wp-content/uploads/2019/04/Syria-Over-100-Houses-and-Shops-Seized-by-HTS-in-Rural-Hama.pdf#page=8"],
    "mashiak-resettlement": ["قاسيون، شهادات من المشيك عن انتقال أسر إلى زيزون الجديدة", "https://kassioun.org/syria/item/46463%3A20145"],
    "qolaydin-water": ["سانا، وضع محطة مياه قليدين في الخدمة التجريبية بعد تأهيلها", "https://sana.sy/governorates/hama/2508142/"],
    "hamoukar-survey": ["جيسون أور، مسح تل حموكار، دليل المواقع الأثرية، منشورات جامعة شيكاغو", "https://isac-assets.s3.amazonaws.com/isac-publications/oip137.pdf?VersionId=FwSASMALEKzBx.mgIl9i2RDpfGZUdy94"],
    "hamoukar-proto-urban": ["سلام القنطار ولاميا خالدي وجيسون أور، مسح خربة الفخار وتنقيباتها", "https://dash.harvard.edu/entities/publication/73120378-b62f-6bd4-e053-0100007fdf3b"],
    "malikiya-jica": ["الوكالة اليابانية للتعاون الدولي، دراسة المالكية ضمن تقرير الصرف الصحي في سوريا", "https://openjicareport.jica.go.jp/pdf/11879129_03.pdf#page=77"],
    "tigris-district-history": ["مهند الكاطع، منقار البطة والتطور العمراني في الجزيرة العليا، العربي القديم", "https://alarabialqadeem.com/menkarbth"],
    "yarubiyah-town-history": ["روناهي، تل كوجر وتاريخ موقع محطة القطار", "https://ronahi.net/?p=131873"],
    "ain-diwar-bridge": ["روس بيرنز، جسر عين ديوار، أوابد سورية", "https://monumentsofsyria.com/places/ain-divar-%D8%AF%D9%8A%D9%88%D8%A7%D8%B1-on-the-tigris-river/"],
    "nabboua-baladiya": ["صحيفة الفداء، النبوعة ضمن تجمعات بلدية مرداش في سهل الغاب", "https://t.me/s/fedaa7/40250"],
    "tirej-kokane": ["تيريج عفرين، كوكان فوقاني في ناحية معبطلي", "https://www.tirejafrin.com/wordpress/village/kura-afrin-mebetli-kokane-jorin/"],
    "tirej-dukkan": ["تيريج عفرين، دوكان (منلا خليل) في ناحية جنديرس", "https://www.tirejafrin.com/wordpress/village/kura-afrin-cindires-mile-xelila/"],
    "tirej-east-muhammadiya": ["تيريج عفرين، المحمدية الشرقية في ناحية جنديرس", "https://www.tirejafrin.com/wordpress/village/kura-afrin-cindires-mehmediye-shrqi/"],
    "tirej-west-muhammadiya": ["تيريج عفرين، المحمدية الغربية في ناحية جنديرس", "https://www.tirejafrin.com/wordpress/village/kura-afrin-cindires-mehmediye-xrqi/"],
    "tirej-ali-jaru-bulbul": ["تيريج عفرين، علي جارو في ناحية بلبل", "https://www.tirejafrin.com/wordpress/village/kura-afrin-bilbile-eilcara/"],
    "tirej-burj-sulayman": ["تيريج عفرين، برج سليمان في جبل سمعان", "https://www.tirejafrin.com/wordpress/village/kura-afrin-markaz-barj-suleman/"],
    "afrin-ubasi-geonames": ["GeoNames، سجل شيخ وباسي وأسماؤه البديلة", "https://www.geonames.org/164315/"],
    "afrin-ain-dara-dainst": ["المعهد الألماني للآثار، موضع تل عين دارة", "https://gazetteer.dainst.org/place/2348478"],
    "afrin-ain-dara-survey": ["بول زيمانسكي وإليزابيث ستون، مسح عين دارة في العصر الحديدي", "https://commons.library.stonybrook.edu/amar/375/"],
    "afrin-ain-dara-unes": ["لجنة التحقيق الدولية بشأن سوريا، توثيق التغيرات في موقع عين دارة، ٢٠٢٠", "https://digitallibrary.un.org/record/3880804/files/A_HRC_45_31-AR.pdf#page=26"],
    "afrin-cyrrhus-arscan": ["مختبر أبحاث الآثار وعلوم العصور القديمة، دراسة قلعة سيروس", "https://arscan.parisnanterre.fr/cyrrhus-study-of-the-citadel/"],
    "afrin-cyrrhus-wmf": ["صندوق الآثار العالمي، التوثيق الأثري لمدينة سيروس", "https://www.wmf.org/projects/cyrrhus-nebi-houri"],
    "afrin-cyrrhus-pleiades": ["Pleiades، الموضع المرجعي لمدينة سيروس", "https://pleiades.stoa.org/places/658446"],
    "afrin-cyrrhus-theatre-map": ["OpenStreetMap، موضع المسرح في سيروس", "https://www.openstreetmap.org/way/183192439"],
    "afrin-dederiyeh-excavation": ["البعثة السورية اليابانية، توثيق تنقيبات مغارة الديدرية، Paléorient، ١٩٩٩", "https://www.persee.fr/doc/paleo_0153-9345_1999_num_25_2_4691"],
    "afrin-qatma-station": ["GeoNames، موضع محطة قطمة", "https://www.geonames.org/165920/"],
    "afrin-wardiya-osm": ["OpenStreetMap، موضع الوردية باسمها المحلي خليل كولكو", "https://www.openstreetmap.org/node/4491493171"],
    "afrin-kokan-lower": ["تيريج عفرين، كوكان تحتاني وتوثيق مجاورتها للقرية الفوقانية", "https://www.tirejafrin.com/wordpress/village/kura-afrin-mebetli-kokane-jerin/"],
    "afrin-ain-hajar-east": ["تيريج عفرين، عين الحجر الشرقية ومزارع عين الحجر المجاورة", "https://www.tirejafrin.com/wordpress/village/kura-afrin-mebetli-ayin-hecer-sherbi/"],
    "afrin-ain-hajar-middle": ["فهرس قرى عفرين، موضع عين الحجر الوسطى", "https://www.afrinarchive.com/village_sites/Mala%20Xel%C3%AE%20P%C3%AEr%C3%AA.html"],
    "afrin-gewenda": ["فهرس قرى عفرين، كاوندة (البتراء) وموضعها في راجو", "https://www.afrinarchive.com/village_sites/Gewenda.html"],
    "afrin-shadiya-osm": ["OpenStreetMap، موقع الشديان (شاديا)", "https://www.openstreetmap.org/node/4491493176"],
    "afrin-ashraf-sherbanli": ["ريفنا، شربانلي في ناحية راجو ومجاورتها لكري", "https://rifanaa.com/town/sherbanli"],
    "afrin-tall-kashur": ["GeoNames، موضع تل كاشور", "https://www.geonames.org/12108577/"],
    "afrin-sorke-local": ["تيريج عفرين، سوركة وانتقال سكانها من تل كشور", "https://www.tirejafrin.com/wordpress/village/kura-afrin-reco-sorka/"],
    "afrin-arabli-geonames": ["GeoNames، موضع عربلي في ريف راجو", "https://www.geonames.org/8231833/"],
    "afrin-kel-ibo": ["فهرس قرى عفرين، الأقرع (كيل إيبو) في ناحية المعبطلي", "https://www.afrinarchive.com/village_sites/K%C3%AAl%20%C3%8Ebo.html"],
    "afrin-railway-historical": ["دراسة تاريخ منطقة كرد داغ والبلدات الواقعة على سكة حديد بغداد، معهد جنيف للدراسات العليا", "https://repository.graduateinstitute.ch/record/300187/files/9781474487986.pdf?ln=en#page=198"],
    "tirej-raju-villages": ["تيريج عفرين، قائمة قرى ومزارع ناحية راجو", "https://www.tirejafrin.com/wordpress/%D9%82%D8%B1%D8%A7%D9%86%D8%A7-%D8%A7%D9%84%D8%AC%D9%85%D9%8A%D9%84%D8%A9/%D9%82%D8%B1%D9%89-%D8%B1%D8%A7%D8%AC%D9%88/"],
    "afrin-ali-beski": ["تيريج عفرين، علي بسكي والتجمعات المجاورة", "https://www.tirejafrin.com/wordpress/village/kura-afrin-reco-ali-baske/"],
    "afrin-simaq-local": ["فهرس قرى عفرين، موضع خراب سماق في ناحية راجو", "https://www.afrinarchive.com/village_sites/Xirab%20Simaq.html"],
    "afrin-attiya-local": ["تيريج عفرين، العطية (صاتيانلي)", "https://www.tirejafrin.com/wordpress/village/kura-afrin-mebetli-satiya/"],
    "tirej-samala-raju": ["تيريج عفرين، سمالك (الثلاثية) في ناحية راجو", "https://www.tirejafrin.com/wordpress/village/kura-afrin-reco-samalek/"],
    "tirej-dela": ["تيريج عفرين، داليانلي في ناحية المعبطلي", "https://www.tirejafrin.com/wordpress/village/kura-afrin-mebetli-dela/"],
    "tirej-kaxre": ["تيريج عفرين، ياخور (إيكي آخور) في ناحية المعبطلي", "https://www.tirejafrin.com/wordpress/village/kura-afrin-mebetli-kaxre/"],
    "tirej-sewiya": ["تيريج عفرين، اليتيمة (أوكسوزلي) في ناحية المعبطلي", "https://www.tirejafrin.com/wordpress/village/kura-afrin-mebetli-oksazle/"],
    "tirej-qope": ["تيريج عفرين، حمشتلك والقرى السابقة على المرتفع المجاور", "https://www.tirejafrin.com/wordpress/village/kura-afrin-reco-qopa/"],
    "hawar-castle-osm": ["OpenStreetMap، موضع قلعة هاوار", "https://www.openstreetmap.org/node/5674997521"],
    "bir-kannah-osm": ["OpenStreetMap، موضع بئر كنة في ريف حلب", "https://www.openstreetmap.org/node/571219888"],
    "fiq-history": ["فيق السورية، مراجع عن البلدة التاريخية", "https://en.wikipedia.org/wiki/Fiq%2C_Syria"],
    "al-aal-history": ["ميكروسيريا، توثيق صالون الجولان لقرية العال (٢٠١٨)", "https://microsyria.com/2018/02/18/صالون-الجولان-يقوم-بمسير-في-الأراضي-ال/"],
    "idlib-school-reopening": ["سانا، تأهيل مدرستي القنية واليعقوبية (٢٠٢٦)", "https://sana.sy/governorates/edlib/2585529/"],
    "idlib-villages-return": ["تلفزيون سوريا، عودة أهالٍ إلى الغسانية وقرى مجاورة (٢٠٢٥)", "https://www.syria.tv/وسط-احتفالات-شعبية-عودة-سكان-قرية-الغسانية-بريف-إدلب-بعد-غياب-13-عاماً"],
    "idlib-return-damage": ["أسوشيتد برس، عودة أهالٍ إلى معرة النعمان وكفر نبل (٢٠٢٥)", "https://apnews.com/article/96c6a9ac22bf85a553f2d2a0e7690078"],
    "maarret-damage": ["الشبكة السورية لحقوق الإنسان، توثيق الدمار والنزوح في معرة النعمان (٢٠٢٠)", "https://snhr.org/wp-content/pdf/english/The_destruction_of_the_cities_of_Maarat_al_Numan_and_the_observation_and_displacement_of_residents_is_a_clear_example_of_the_Syrian_regimes_en.pdf#page=11"],
    "jordan-sarhan": ["وزارة الداخلية الأردنية، قرى قضاء سما السرحان", "https://moi.gov.jo/AR/Pages/قضاء_السرحان"],
    "jordan-umm-jimal": ["وزارة الداخلية الأردنية، نظام التقسيمات الإدارية، قضاء أم الجمال", "https://moi.gov.jo/ebv4.0/root_storage/ar/eb_list_page/نظام_التقسيمات_الادارية-0.pdf#page=42"],
    "turkiye-reyhanli": ["قائمقامية الريحانية في هاتاي، دليل أحياء المقاطعة", "https://reyhanli.gov.tr/muhtarlar"],
    "iraq-rutba-walid": ["هيئة الإحصاء العراقية، التقديرات السكانية لناحية الوليد في قضاء الرطبة", "https://cosit.gov.iq/documents/AAS2020/1.pdf#page=12"],
    "iraq-zummar-walid": ["السومرية، توثيق اسم قرية الوليد في ناحية زمار بنينوى", "https://www.alsumaria.tv/news/65729"],
    "hasakah-decree-1962": ["المرسوم التشريعي رقم ٩٤ لعام ١٩٦٢، جدول قرى ناحية تل حميس", "https://www.bunud.ai/sy/laws/legislative-decree-94-1962"],
    "ocha-talbiseh-map": ["أوتشا، الخريطة المرجعية لناحية تلبيسة", "https://humanitarianatlas.org/syria/othermaps/homs/ocharosyr_talbiseh_subdistrict_SY040401.pdf#page=1"],
    "north-press-um-huwaysh": ["وكالة نورث برس، تقرير من قرية أم حويش في ريف عين عيسى", "https://npasyria.com/104209/"],
    "snhr-kafifeh": ["الشبكة السورية لحقوق الإنسان، توثيق يرد فيه اسما قريتي كفيفة وكور حسن", "https://news.snhr.org/ar/2019/10/27/قوات-سوريا-الديمقراطية-تقتل-مدنياً-في-9/"],
    "dgams-ali-kasun": ["المديرية العامة للآثار والمتاحف، بيان بشأن تل الشيخ علي في السلمية", "https://syrianmemory.org/archive/documents/6acbdc5acc35d05acbbd4649"],
    "burziya-encyclopedia": ["الموسوعة العربية، موسوعة الآثار في سورية، قلعة برزية", "https://arab-ency.com.sy/archeology/details/166287"],
    "iraq-faysh-khabur": ["المفوضية العليا المستقلة للانتخابات في العراق، مراكز محافظة دهوك", "https://ihec.iq/13743-2/"],
    "lebanon-kfar-nun": ["نقابة الطوبوغرافيين المجازين في لبنان، المناطق العقارية المعتمدة", "https://ogtl.org.lb/Details/1049/أسماء-المناطق-العقارية-المعتمدة"],
    "lebanon-morh": ["Falling Rain، مرح الوعرة في البقاع", "https://fallingrain.com/world/LE/08/Morh_el_Ouaarat.html"],
    "lebanon-ain-jawzeh": ["طوني مفرج، موسوعة قرى ومدن لبنان، عين جوزة في الطفيل", "https://lib.rafed.net/view.php?b_id=2598&page=203&type=c_fbook"],
    "geonames-tall-al-hajar": ["Mapcarta / GeoNames، تل الحجر تحتاني وأسماؤها البديلة", "https://mapcarta.com/ar/12672342"],
    "osm-al-raqbah": ["OpenStreetMap، عرقوبة (الرقبة)", "https://www.openstreetmap.org/way/349109458"],
    "osm-kharayih": ["OpenStreetMap، خرايح دحم", "https://www.openstreetmap.org/node/572541487"],
    ADMINISTRATIVE_SOURCE: ["مديرية الإحصاء السورية، التقسيمات الإدارية في الجمهورية السورية (١٩٥٢)", "https://sites.dlib.nyu.edu/viewer/api/embed/aub_aco004070"],
    "ibn-hani-memory": ["الذاكرة السورية، أحداث ١٨ آب ٢٠١٣ في ريف اللاذقية", "https://syrianmemory.org/daily-events/event/6314dc91678e1e0001044b18"],
    "arab-al-mulk-sana": ["سانا، زراعة القمح في سهل جبلة (٢٠٢٦)", "https://sana.sy/economy/syrian-economy/2498954/"],
    "paltos-study": ["Karen Radner وAlexander Vacek، دراسة عن الساحل السوري القديم (٢٠٢٣)", "https://epub.ub.uni-muenchen.de/96053/7/96053.pdf#page=27"],
    "halluz-sana": ["سانا، زيارة أهالي حللوز لقريتهم بعد النزوح", "https://sana.sy/locals/2402590/"],
    "unesco": ["اليونسكو، قائمة التراث العالمي في سوريا", "https://whc.unesco.org/en/statesparties/sy"],
    "unesco-damascus": ["اليونسكو، مدينة دمشق القديمة", "https://whc.unesco.org/en/list/20/"],
    "damascus-unesco-survey": ["اليونسكو وإيكوموس، تقرير بعثة دمشق القديمة والأحياء خارج السور، ٢٠٠٨", "https://whc.unesco.org/document/100687#page=9"],
    "damascus-unesco-report": ["اليونسكو، تقرير الحفاظ على دمشق القديمة، مشروع ترميم السور وأعمال حي الجورة", "https://whc.unesco.org/document/191557#page=43"],
    "damascus-urban-growth": ["المعهد الفرنسي للشرق الأدنى، دراسة التوسع العمراني لدمشق", "https://www.ifporient.org/sites/default/files/Damas_la_tentaculaire_version_PDF.pdf#page=2"],
    "damascus-faubourgs": ["المعهد الفرنسي للشرق الأدنى، أطلس أحياء دمشق التاريخية خارج السور", "https://www.ifporient.org/978-2-35159-164-2/"],
    "damascus-urban-map": ["أوتشا، خريطة مدينة دمشق المرجعية للأحياء، ٢٠١٧", "https://humanitarianatlas.org/syria/atlasmaps/ocharosyr-atlas2017-damascus-city-satellite.pdf"],
    "damascus-historical-dict-1": ["قتيبة الشهابي، معجم دمشق التاريخي، الجزء الأول", "https://lib.rafed.net/view.php?b_id=2777&type=c_fbook"],
    "damascus-historical-dict-2": ["قتيبة الشهابي، معجم دمشق التاريخي، الجزء الثاني", "https://lib.rafed.net/view.php?b_id=2778&type=c_fbook"],
    "damascus-sidi-amoud-un": ["أنس سوفان، دراسة آثار قصف حي سيدي عامود سنة ١٩٢٥، وثائق اليونسكو", "https://whc.unesco.org/document/139964#page=10"],
    "damascus-sidi-amoud-icomos": ["إيكوموس، تاريخ حي سيدي عامود وإعادة عمرانه باسم الحريقة", "https://civvih.icomos.org/wp-content/uploads/2022/06/CIVVIH-Newsletter-No-21.pdf#page=22"],
    "damascus-umayyad-mosque": ["موسوعة الآثار في سورية، الجامع الأموي بدمشق", "https://www.arab-ency.com.sy/archeology/details/166106"],
    "damascus-citadel": ["موسوعة الآثار في سورية، قلعة دمشق", "https://www.arab-ency.com.sy/archeology/details/167065"],
    "damascus-khan-asad": ["موسوعة الآثار في سورية، خان أسعد باشا", "https://arab-ency.com.sy/archeology/details/166638"],
    "damascus-azm-palace": ["الموسوعة العربية، قصر العظم", "https://arab-ency.com.sy/details/161955"],
    "damascus-hejaz-station": ["موسوعة الآثار في سورية، مبنى محطة الحجاز", "https://arab-ency.com.sy/archeology/details/166798"],
    "damascus-takiyya": ["الموسوعة العربية، التكية السليمانية", "https://www.arab-ency.com.sy/details/10492"],
    "damascus-bimaristan": ["موسوعة الآثار في سورية، البيمارستانات", "https://www.arab-ency.com.sy/archeology/details/166421"],
    "damascus-aqqad-house": ["مؤسسة ديفيد، التوثيق المعماري وترميم بيت العقاد", "https://legacy.davidmus.dk/en/exhibitions/previous/bayt_al-aqqad_-_et_hus_i_damaskus/exhibition/rebuilding-and-renovation"],
    "damascus-straight-street": ["دليل معالم دمشق القديمة، الشارع المستقيم", "https://www.lovedamascus.com/en/what-to-see/tourist-attractions/shaghour-jowani/004ta015/straight-street"],
    "damascus-bab-sharqi": ["دليل معالم دمشق القديمة، الباب الشرقي", "https://www.lovedamascus.com/en/what-to-see/tourist-attractions/bab-touma/001ta002/bab-sharqi"],
    "damascus-bab-sharqi-position": ["المعهد الألماني للآثار، موقع الباب الشرقي", "https://gazetteer.dainst.org/place/2321577"],
    "damascus-bab-kisan": ["دليل معالم دمشق القديمة، باب كيسان وكنيسة القديس بولس", "https://www.lovedamascus.com/ar/what-to-see/tourist-attractions/bab-touma/001ta010/bab-kissan-and-saint-paul-chapel"],
    "damascus-saladin-tomb": ["دليل معالم دمشق القديمة، ضريح صلاح الدين", "https://lovedamascus.com/ar/what-to-see/tourist-attractions/al-hamidiya/007ta025/salah-eddines-mausoleum"],
    "damascus-tayruzi-mosque": ["موسوعة الآثار في سورية، جامع التوريزي", "https://www.arab-ency.com.sy/archeology/details/166547"],
    "damascus-maktab-anbar": ["موسوعة الآثار في سورية، الزخارف العثمانية في مكتب عنبر", "https://arab-ency.com.sy/archeology/details/170535/2026"],
    "damascus-maktab-anbar-history": ["فينيكس، قصر يوسف أفندي عنبر في محلة الخراب", "https://www.feneks.net/society/heritage/79974-2025-07-12-09-19-21"],
    "damascus-jobar-synagogue-position": ["ويكي بيانات، الموضع المرجعي لكنيس جوبر", "https://www.wikidata.org/wiki/Q6206772"],
    "damascus-sidi-amoud-position": ["المعهد الألماني للآثار، حي الحريقة ومحلة سيدي عامود السابقة", "https://gazetteer.dainst.org/place/2349931"],
    "damascus-straight-street-position": ["المعهد الألماني للآثار، نقطة مرجعية للشارع المستقيم", "https://gazetteer.dainst.org/place/2331806"],
    "damascus-yarmouk-unrwa": ["الأونروا، نبذة عن مخيم اليرموك ومراحل النزوح والعودة", "https://www.unrwa.org/where-we-work/our-locations/syria/yarmouk-camp"],
    "damascus-yarmouk-2015": ["الأونروا، توثيق نزوح اللاجئين والمدنيين من اليرموك في ٢٠١٥", "https://www.unrwa.org/crisis-in-yarmouk"],
    "damascus-jobar-damage": ["مبادرة REACH وبرنامج UNOSAT، أطلس الأضرار في المدن السورية، جوبر", "https://www.humanitarianlibrary.org/sites/default/files/2020/10/reach_thematic_assessment_syrian_cities_damage_atlas_march_2019_reduced_file_size_1.pdf#page=13"],
    "damascus-jobar-displacement": ["منظمة اليوم التالي، دراسة النزوح والعمران في حي جوبر", "https://tda-sy.org/wp-content/uploads/A-Familiar-Yet-A-New-Step-by-the-Syrian-Regime-Towards-Seizing-the-Properties-of-the-Displaced.pdf#page=3"],
    "damascus-jobar-synagogue": ["أسوشيتد برس، تقرير عن كنيس جوبر التاريخي وأضرار الحرب", "https://apnews.com/article/5ce2e3900c62792072836274b3aaf75e"],
    "damascus-demolitions-hrw": ["هيومن رايتس ووتش، توثيق هدم منازل في أحياء دمشق، ٢٠١٢–٢٠١٣", "https://www.hrw.org/report/2014/01/30/razed-ground/syrias-unlawful-neighborhood-demolitions-2012-2013"],
    "damascus-access-hrw": ["هيومن رايتس ووتش، توثيق النزوح والهدم والعوائق أمام العودة، ٢٠١٨", "https://www.hrw.org/news/2018/10/16/syria-residents-blocked-returning"],
    "damascus-housing-history": ["سيريا ريبورت، تاريخ نشوء مناطق السكن غير المنظّم في دمشق", "https://hlp.syria-report.com/hlp/explained-informal-housing-areas-in-damascus/"],
    "damascus-basateen-urban-plan": ["سيريا ريبورت، التحول العمراني في المزة وكفر سوسة بموجب المرسوم ٦٦", "https://hlp.syria-report.com/hlp/thirteen-years-since-decree-no-66-damascus-residents-still-feel-the-ripple-effects/"],
    "damascus-sarouja-fire": ["الجزيرة، توثيق أضرار حريق ساروجا، تموز ٢٠٢٣", "https://www.aljazeera.net/culture/2023/7/18/%D8%AD%D8%B1%D9%8A%D9%82-%D9%8A%D8%AF%D9%85%D9%91%D8%B1-%D9%85%D9%86%D8%B2%D9%84%D8%A7%D9%8B-%D8%AA%D8%B1%D8%A7%D8%AB%D9%8A%D8%A7%D9%8B-%D9%88%D8%B3%D8%B7-%D8%AF%D9%85%D8%B4%D9%82"],
    "unesco-aleppo": ["اليونسكو، مدينة حلب القديمة", "https://whc.unesco.org/en/list/21/"],
    "unesco-palmyra": ["اليونسكو، موقع تدمر", "https://whc.unesco.org/en/list/23/"],
    "unesco-mari-dura": ["اليونسكو، ماري ودورا أوروبوس في القائمة التمهيدية", "https://whc.unesco.org/en/tentativelists/5702/"],
    "dura-yale": ["جامعة ييل، حفريات دورا أوروبوس", "https://duraeuropos.artgallery.yale.edu/"],
    "deir-terqa-fieldwork": ["مجلة الآثار الحيوية في الشرق الأدنى، حفريات ترقا وإحداثياتها المنشورة", "https://www.anthropology.uw.edu.pl/02/bne-02-03.pdf#page=2"],
    "deir-terqa-encyclopedia": ["الموسوعة العربية، العشارة وترقا", "https://arab-ency.com.sy/details/160240"],
    "deir-qraya-excavations": ["التقرير النهائي لحفريات ترقا، آثار تل القرايا", "https://undena.com/EL-UP/Edited_PDF/BM32.PDF#page=5"],
    "deir-qraya-position": ["دليل Pleiades، إحداثيات تل القرايا", "https://pleiades.stoa.org/places/114195450"],
    "deir-circesium-syriaca": ["المعجم الجغرافي السرياني، قرقيسيا عند ملتقى الخابور والفرات", "https://syriaca.org/place/62"],
    "deir-circesium-map": ["دليل ToposText، نقطة آثار قرقيسيا قرب البصيرة", "https://topostext.org/place/352404FCir"],
    "deir-rahba-encyclopedia": ["موسوعة الآثار في سورية، قلعة الرحبة", "https://arab-ency.com.sy/archeology/details/167137"],
    "deir-rahba-position": ["ويكي بيانات، إحداثيات قلعة الرحبة", "https://www.wikidata.org/wiki/Q1309261"],
    "deir-sin-excavations": ["مجلة الآثار الحيوية في الشرق الأدنى، تل السن وإحداثيات الحفريات", "https://www.anthropology.uw.edu.pl/13/bne-13-06.pdf#page=1"],
    "deir-sin-barcelona": ["جامعة برشلونة، حفريات مدافن تل السن البيزنطية", "https://web.ub.edu/es/web/actualitat/w/nuevos-descubrimientos-en-la-necropolis-del-yacimiento-bizantino-de-tell-es-sin-en-siria-"],
    "deir-masaikh-fieldwork": ["وزارة الثقافة الفرنسية، حفريات تل المصايخ ومنطقة العشارة", "https://archeologie.culture.gouv.fr/proche-orient/en/ashara-and-its-region"],
    "deir-masaikh-position": ["دليل Pleiades، موضع تل المصايخ ومدينة كار آشور ناصر بال", "https://pleiades.stoa.org/places/418374056"],
    "deir-sheikh-hamad-excavations": ["جامعة برلين الحرة، مشروع حفريات تل الشيخ حمد", "https://www.geschkult.fu-berlin.de/en/e/vaa/forschung/projekte_abgeschlossen/tell_schech_hamad/index.html"],
    "deir-sheikh-hamad-position": ["مبادرة التراث الثقافي التابعة لـ ASOR، موضع تل الشيخ حمد", "https://www.asor.org/wp-content/uploads/2019/09/ASOR_CHI_Weekly_Report_09r.pdf#page=44"],
    "deir-atiq-fieldwork": ["جامعة برشلونة، تقرير التنقيب في تل قبر أبو العتيق", "https://www.ub.edu/ipoa/wp-content/uploads/2021/09/20112AuOrMontero.pdf#page=1"],
    "deir-atiq-position": ["دليل Pleiades، موضع تل قبر أبو العتيق", "https://pleiades.stoa.org/places/943360975"],
    "deir-kasra-excavations": ["يعرب العبد الله، أعمال البعثة السورية في تل الكسرة، ٢٠٠٦–٢٠١٠", "https://revistas.fcsh.unl.pt/res/article/download/581/497#page=1"],
    "deir-baghuz-archaeology": ["موسوعة الآثار في سورية، تل الباغوز ومدافنه", "https://arab-ency.com.sy/archeology/details/166245"],
    "deir-baghuz-burials": ["جامعة شيكاغو، مخطط مقبرة الباغوز ودراسة مدافنها", "https://oi.uchicago.edu/sites/default/files/uploads/shared/docs/SAOC59.pdf#page=167"],
    "deir-bukamal-encyclopedia": ["الموسوعة العربية، البوكمال وتاريخ نشأتها قرب موضع النحّامة", "https://arab-ency.com.sy/details/1107"],
    "deir-bukamal-history": ["التاريخ السوري المعاصر، جغرافية البوكمال ونشأة المدينة", "https://syrmh.com/2023/11/24/البوكمال/"],
    "deir-bridge-heritage": ["أرشيف التراث السوري، تاريخ الجسر المعلّق في دير الزور", "https://syrian-heritage.org/historic-cable-stayed-bridge-of-dayr-az-zawr/"],
    "deir-bridge-position": ["دليل Bridgemeister، موضع الجسر المعلّق فوق الفرات", "https://upc.bridgemeister.com/pic.php?pid=3698"],
    "deir-bridge-damage": ["الشبكة السورية لحقوق الإنسان، تقرير يوثّق انهيار الجسر المعلّق في أيار ٢٠١٣", "https://snhr.org/wp-content/pdf/english/Deir_EzZour_A_Limb_severed_Governorate_en.pdf#page=15"],
    "deir-displacement-ocha": ["أوتشا، إحاطة ٢٧ آذار ٢٠١٩ عن النزوح والدمار في هجين والباغوز", "https://www.unocha.org/publications/report/syrian-arab-republic/behalf-under-secretary-general-humanitarian-affairs-and-emergency-2"],
    "deir-displacement-unicef": ["اليونيسف، بيان ٣١ كانون الثاني ٢٠١٩ عن النزوح من منطقة هجين", "https://www.unicef.org/press-releases/violence-displacement-and-harsh-conditions-syria-kill-over-30-children-december"],
    "buqras-encyclopedia": ["موسوعة الآثار في سورية، تل بقرص", "https://arab-ency.com.sy/archeology/details/166333"],
    "halabiya-encyclopedia": ["موسوعة الآثار في سورية، حلبية", "https://arab-ency.com.sy/archeology/details/166865"],
    "zalabiya-excavations": ["مجلة RES Antiquitatis، نتائج التنقيب في زلبية", "https://research.unl.pt/ws/portalfiles/portal/78259895/RES4_2022.pdf#page=45"],
    "amrit-encyclopedia": ["الموسوعة العربية، عمريت", "https://arab-ency.com.sy/details/12152"],
    "kazel-aub": ["متحف الجامعة الأمريكية في بيروت، حفريات تل كزل", "https://www.aub.edu/museum_archeo/Pages/fieldwork.aspx"],
    "apamea-encyclopedia": ["الموسوعة العربية، أفامية", "https://arab-ency.com.sy/details/1095"],
    "qarqur-harvard": ["برنامج وايت وليفي بجامعة هارفارد، مشروع نشر حفريات تل قرقور", "https://whitelevy.fas.harvard.edu/tell-qarqur-publication-project"],
    "qatna-encyclopedia": ["موسوعة الآثار في سورية، القصر الملكي في قطنة", "https://arab-ency.com.sy/archeology/details/166340"],
    "aswad-harvard": ["برنامج وايت وليفي بجامعة هارفارد، مشروع نشر حفريات تل أسود", "https://whitelevy.fas.harvard.edu/publication-neolithic-site-tell-aswad-damascus-region-syria"],
    "ramad-maaarefa": ["مجلة المعرفة، قرى العصر الحجري الحديث في محيط دمشق، ٢٠٢٢", "https://syrbook.gov.sy/wp-content/uploads/2022/08/almaarifanet.pdf#page=143"],
    "ramad-damascus-museum": ["الموسوعة العربية، مقتنيات المتحف الوطني في دمشق", "https://arab-ency.com.sy/details/16105"],
    "ramad-excavations": ["هنري دو كونتنسون، تقرير مواسم التنقيب الأولى في تل الرماد", "https://www.persee.fr/doc/crai_0065-0536_1966_num_110_4_12044"],
    "ramad-dai-position": ["المعهد الألماني للآثار، موقع تل الرماد", "https://gazetteer.dainst.org/doc/2043157.html"],
    "rif-sakka-encyclopedia": ["الموسوعة العربية، تل سكا", "https://arab-ency.com.sy/details/161155"],
    "rif-sakka-position": ["أطلس Vici، موضع تل سكا", "https://vici.org/vici/41139?lang=fr"],
    "rif-khazzami-encyclopedia": ["موسوعة الآثار في سورية، تل الخزامي", "https://www.arab-ency.com.sy/archeology/details/166962"],
    "rif-khazzami-position": ["المعهد الألماني للآثار، الموضع التقريبي لتل الخزامي", "https://gazetteer.dainst.org/doc/2359415.html"],
    "rif-abila-pleiades": ["دليل Pleiades، آبيلا في وادي بردى", "https://pleiades.stoa.org/places/677993"],
    "rif-abila-tombs": ["المعهد الألماني للآثار، المدافن الصخرية في آبيلا", "https://gazetteer.dainst.org/doc/2407054.html"],
    "rif-fijeh-temple-position": ["المعهد الألماني للآثار، مبنى عين الفيجة القديم", "https://gazetteer.dainst.org/doc/2407055.html"],
    "rif-dumeir-temple-position": ["المعهد الألماني للآثار، معبد الضمير", "https://gazetteer.dainst.org/doc/2734708.html"],
    "rif-dumeir-temple-architecture": ["روس بيرنز، معبد الضمير الروماني، أوابد سورية", "https://monumentsofsyria.com/places/dumeir-%D8%A7%D9%84%D8%B6%D9%85%D9%8A%D8%B1-roman-temple/"],
    "rif-jandal-position": ["المعهد الألماني للآثار، قلعة الجندل", "https://gazetteer.dainst.org/doc/2281677.html"],
    "rif-jandal-site": ["أطلس Vici، آثار قلعة الجندل", "https://vici.org/vici/70006/?lang=en"],
    "rif-mar-musa-archaeology": ["مجلة Antiquity، دراسة أبنية دير مار موسى الحبشي", "https://www.cambridge.org/core/journals/antiquity-project-gallery/article/monastery-of-st-moses-the-abyssinian-deir-mar-musa-alhabashi-syria/1E9071CEC6AE093B8285B72ED718694F"],
    "rif-mar-musa-position": ["المعهد الألماني للآثار، موقع كنيسة دير مار موسى", "https://gazetteer.dainst.org/doc/2348304.html"],
    "rif-salihiyeh-survey": ["جامعة روما سابينزا، دراسة تل الصالحية وعمارة اللبن، ص ١٧٨ من الملف", "https://iris.uniroma1.it/retrieve/ac9d34ad-9567-40ec-90df-0938a4f06619/Tesi_dottorato_DeVito.pdf#page=178"],
    "rif-salihiyeh-excavations": ["مجلة Syria، مراجعة تقرير حفريات تل الصالحية", "https://www.persee.fr/doc/syria_0039-7946_1960_num_37_1_5453_t1_0170_0000_2"],
    "rif-salihiyeh-position": ["دليل OpenBible الجغرافي، إحداثيات تل الصالحية", "https://www.openbible.info/geo/modern/mfbfdc1/tell-el-salihiye"],
    "rif-ghoraife-excavations": ["هنري دو كونتنسون، نتائج التنقيب في تل غريفة، ١٩٧٦", "https://www.persee.fr/doc/bspf_0249-7638_1976_num_73_3_8419"],
    "rif-ghoraife-lithics": ["المديرية العامة للآثار والمتاحف والمعهد الفرنسي، الأدوات الحجرية في تل غريفة، ١٩٧٥", "https://www.persee.fr/doc/paleo_0153-9345_1975_num_3_1_4207"],
    "rif-humayra-encyclopedia": ["موسوعة الآثار في سورية، تل حميرة", "https://www.arab-ency.com.sy/archeology/details/170290"],
    "rif-barada-pax": ["مشروع مراقبة الحصار، التقرير السادس عن ظروف بلدات وادي بردى، ص ٤٥", "https://protectionofcivilians.org/wp-content/uploads/reports/siege-watch-6-pax-tsi.pdf#page=45"],
    "rif-barada-un": ["الأمم المتحدة، تقرير الأمين العام عن كانون الثاني ٢٠١٧، وثيقة S/2017/144، ص ٣", "https://www.securitycouncilreport.org/atf/cf/%7B65BFCF9B-6D27-4E9C-8CD3-CF6E4FF96FF9%7D/s_2017_144.pdf#page=3"],
    "rif-displacement-amnesty": ["منظمة العفو الدولية، تقرير النزوح القسري في سياق اتفاقات المصالحة، ٢٠١٧", "https://www.amnesty.org/en/wp-content/uploads/2021/05/MDE2473092017ENGLISH.pdf"],
    "brak-cambridge": ["جامعة كامبريدج، تاريخ السكن في تل براك", "https://www.tellbrak.mcdonald.cam.ac.uk/occupation.html"],
    "urkesh-excavations": ["بعثة تنقيب تل موزان، موجز عن أوركيش القديمة", "https://urkesh.org/urkesh_at_a_glance/at%20a%20glance.pdf#page=1"],
    "urkesh-field-guide": ["جورجيو بوتشيلاتي ومريلين كيلي بوتشيلاتي، الدليل العربي لموقع تل موزان", "https://urkesh.org/pdf/arabic%20guide%20r730.pdf#page=5"],
    "urkesh-cdli": ["مبادرة المكتبة الرقمية للنصوص المسمارية، أوركيش وتل موزان", "https://cdli.earth/proveniences/254"],
    "tell-leilan-expedition": ["مشروع تل ليلان، جامعة ييل، مسح إقليم تل ليلان", "https://leilan.yale.edu/works-progress/tell-leilan-region-survey"],
    "shubat-enlil-history": ["لورين ريستفت وهارفي فايس، شوبات إنليل، موسوعة الآشوريات", "https://leilan.yale.edu/sites/default/files/publications/article-specific/ristvet_and_weiss_2012_shubat-enlil_rla.pdf#page=2"],
    "tell-arbid-survey": ["أركاديوش سولتيسياك، تقرير حفريات تل عربيد ١٩٩٦–٢٠١٠", "https://anthropology.uw.edu.pl/04/bne-04-03.pdf#page=2"],
    "tell-arbid-abyad-report": ["إينا ماتيتشيوكوفا، تقرير التنقيب الأولي في تل عربيد الأبيض", "https://starfos.tacr.cz/en/vysledky-vyzkumu/RIV%2F00216224%3A14210%2F10%3A00047799"],
    "tell-arbid-abyad-location": ["قاعدة بيانات المواضع الأثرية Memosphere، إحداثيات تل عربيد الأبيض من NERD", "https://www.fossilized.org/memosphere/locality_list_full.php"],
    "chagar-bazar-fieldwork": ["مجموعة دراسات العصر الحجري الحديث، جامعة برشلونة المستقلة، فخار حلف في شاغر بازار", "https://ddd.uab.cat/pub/llibres/2018/266429/worlatneocerancmes_a2018.pdf#page=71"],
    "chagar-bazar-cdli": ["مبادرة المكتبة الرقمية للنصوص المسمارية، شاغر بازار وأشناكم", "https://cdli.earth/proveniences/136"],
    "tell-mohammed-diyab": ["المركز الوطني الفرنسي للبحث العلمي، بعثة تل محمد دياب الأثرية", "https://proclac.cnrs.fr/projets/projets-mesopo/tmd/"],
    "tell-mohammed-diyab-location": ["مبادرة التراث السوري لدى ASOR، وصف تل محمد دياب وإحداثياته", "https://www.asor.org/wp-content/uploads/2019/09/ASOR_CHI_Weekly_Report_09r.pdf#page=51"],
    "khabur-1941": ["القرار رقم ١٢ لعام ١٩٤١ بإنشاء ناحية الخابور، أوراق عصبة الأمم المنشورة لدى الذاكرة الكردية", "https://kurdishmemory.org/nass/97-alashuriyun-ala-alkhabour/"],
    "khabur-settlement-1938": ["عصبة الأمم، توثيق استقرار اللاجئين الآشوريين على الخابور، المكتبة الوطنية الاسكتلندية", "https://deriv.nls.uk/dcn23/1946/0365/194603659.23.pdf#page=93"],
    "khabur-villages-map": ["أوتمار أورينغ، خريطة قرى الخابور نقلًا عن برنامج CAPNI، مؤسسة كونراد أديناور", "https://www.kas.de/documents/252038/4521287/The%2BSituation%2Band%2BProspects%2Bof%2BChristians%2Bin%2BNorth%2Band%2BNorth-East%2BSyria.pdf/b2a2e1b4-2427-10d4-a9a2-d0eb2bd578e9?version=1.0#page=31"],
    "khabur-damage-survey": ["أوتمار أورينغ، توثيق أضرار القرى والكنائس على الخابور، مؤسسة كونراد أديناور", "https://www.kas.de/documents/252038/4521287/The%2BSituation%2Band%2BProspects%2Bof%2BChristians%2Bin%2BNorth%2Band%2BNorth-East%2BSyria.pdf/b2a2e1b4-2427-10d4-a9a2-d0eb2bd578e9?version=1.0#page=32"],
    "khabur-iwpr-2015": ["معهد صحافة الحرب والسلام، شهادات من قرى الخابور في شباط ٢٠١٥", "https://www.ecoi.net/en/document/1054217.html"],
    "khabur-ap-2025": ["أسوشيتد برس، شهادات من تل طال وتل نصري بعد عشر سنوات من أحداث الخابور", "https://apnews.com/article/83185a04f26a5b939609a55985a2ed3f"],
    "khabur-qawmi-villages": ["إسحق قومي، القرى المسيحية في الجزيرة السورية، قسم قرى الخابور", "https://www.ahewar.org/debat/show.art.asp?aid=693588"],
    "khabur-tell-tamer-gazetteer": ["اكتشف سورية، بلدة تل تمر وقائمة القرى والمزارع التابعة لناحيتها", "https://www.discover-syria.com/bank/4663"],
    "khabur-shamiyah-gazetteer": ["اكتشف سورية، تل شامية في ناحية تل تمر", "https://www.discover-syria.com/bank/4754"],
    "khabur-wardiyat-monastery": ["نورث برس، دير السيدة العذراء قرب تل ورديات وإيواء الأسر النازحة", "https://npasyria.com/en/55925/"],
    "khabur-fire-2019": ["تلفزيون الخبر، توثيق أضرار الحريق في قرى الخابور في حزيران ٢٠١٩", "https://alkhabar-sy.com/archives/57776"],
    "ambashi-encyclopedia": ["موسوعة الآثار في سورية، خربة الأمباشي", "https://arab-ency.com.sy/archeology/details/166183"],
    "shaara-arscan": ["مختبر آثار العالم القديم ArScAn، مسح شعارة الأثرية في اللجاة", "https://arscan.parisnanterre.fr/shaara-2/"],
    "shaara-lcp": ["مشروع فخاريات بلاد الشام، سجل موقع شعارة القديمة", "https://www.levantineceramics.org/sites/2076-sa-ara-al-qadima-saara-sharah"],
    "safita-seismology": ["كازمير وماجور، دراسة برج صافيتا والقرى المتروكة في جبال الساحل، ٢٠١٥", "https://comptes-rendus.academie-sciences.fr/geoscience/articles/10.1016/j.crte.2015.06.011/"],
    "safita-field-survey": ["غنوة سابا، مسح عاصور وبجمعاش في ريف صافيتا، ٢٠٢٥", "https://irjss.com/index.php/journal/article/download/14/14#page=5"],
    "safita-tower-dainst": ["دليل المعهد الألماني للآثار، برج صافيتا", "https://gazetteer.dainst.org/place/2757454"],
    "safita-major-coast": ["بالاش ماجور، القرى الريفية في الساحل السوري في القرنين الثاني عشر والثالث عشر", "https://btk.ppke.hu/storage/tinymce/uploads/eki/02.pdf?u=1c6ENU"],
    "hosn-suleiman-encyclopedia": ["موسوعة الآثار في سورية، حصن سليمان (بيتوكايكيه)", "https://arab-ency.com.sy/archeology/details/166844"],
    "hosn-suleiman-map": ["OpenStreetMap، مجمع بيتوكايكيه الأثري", "https://www.openstreetmap.org/way/207400665"],
    "sibbeh-cave": ["فينكس، وصف مغارة سبة في ريف صافيتا، ٢٠٢٢", "https://feneks.net/society/heritage/60042-2022-10-12-16-41-13"],
    "ayn-qadib-tombs": ["صحيفة السوري، المدافن المنحوتة في عين القضيب، ٢٠٢٣", "https://alsori.net/?p=18569"],
    "ambashi-administration": ["اكتشف سورية، التبعية الإدارية لخربة الأمباشي", "https://www.discover-syria.com/bank/3329"],
    "upper-jazira-history": ["المركز الكردي للدراسات، التحولات الحدودية ونشأة مدن الجزيرة العليا في عشرينيات القرن العشرين", "https://nlka.net/eng/the-blurred-syrian-turkish-borders-in-upper-jazira-1920-1929/"],
    "syria-cities-encyclopedia": ["الموسوعة العربية، شبكة المدن السورية", "https://arab-ency.com.sy/details/160732"],
    "al-bab-encyclopedia": ["الموسوعة العربية، الباب", "https://mail.arab-ency.com.sy/details/2395"],
    "safira-administration": ["محافظة حلب، منطقة السفيرة", "https://news.aleppo.gov.sy/regions/منطقة-السفيرة/"],
    "safira-stelae": ["إدوارد ليبينسكي، دراسة نقوش السفيرة الآرامية", "https://aramean-dem.org/English/History/Edward%20Lipinski/8-Arpad%20or%20bet%20gus.pdf#page=11"],
    "sarrin-mosaics": ["المكتبة الوطنية الفرنسية، سجل موقع صرّين ودراسة فسيفسائه", "https://catalogue.bnf.fr/ark%3A/12148/cb12489612m"],
    "sarrin-syriaca": ["الدليل السرياني للمواضع، صرّين", "https://syriaca.org/place/655"],
    "aleppo-sarrin-tomb-photo": ["أرشيف التراث السوري والمعهد الألماني للآثار، توثيق المدفن البرجي في صرّين", "https://syrian-heritage.org/roman-tower-tomb-in-sarrin/"],
    "aleppo-sarrin-bell": ["غرترود بيل، أوصاف المدافن البرجية في صرّين ومخططاتها، ص ٦٩ من الملف", "https://ignca.gov.in/Asi_data/33695.pdf#page=69"],
    "aleppo-qara-khamis": ["دراسة حفريات تل قره قوزاق وتل خميس وإحداثياتها، مجلة Horticulturae، ٢٠٢٣", "https://www.mdpi.com/2311-7524/9/7/803#sec2-1"],
    "aleppo-qara-excavations": ["مراجعة الأنشطة الأثرية في سوريا، نتائج الموسم الرابع في تل قره قوزاق", "https://www.ancientportsantiques.com/wp-content/uploads/Documents/PLACES/Levant/Syrie-Maqdissi1993.pdf#page=63"],
    "aleppo-amarnah-excavations": ["المركز البولندي لآثار المتوسط بجامعة وارسو، تقرير أعمال تل العمارنة", "https://pcma.uw.edu.pl/wp-content/uploads/pam/PAM_2000_XII/73.pdf#page=2"],
    "aleppo-amarnah-mosaic": ["فراس الحاج علي، دراسة فسيفساء كنيسة تل العمارنة وإحداثيات الموقع", "https://btk.ppke.hu/storage/tinymce/uploads/dissertation_firas_alhaj_ali.pdf?u=1ia+pB#page=119"],
    "aleppo-qitar-excavations": ["معهد جامعة شيكاغو، تقرير موسم حفريات تل القطار لعام ١٩٨٧", "https://isac.uchicago.edu/sites/default/files/uploads/shared/docs/ar/81-90/86-87/86-87_AnnualReport.pdf#page=38"],
    "aleppo-qitar-harvard": ["برنامج وايت وليفي بجامعة هارفارد، تل القطار وإحداثياته التقريبية", "https://whitelevy.fas.harvard.edu/sites/g/files/omnuum3196/files/whitelevy/files/sample_abstract_2020.pdf#page=1"],
    "aleppo-qitar-position": ["دليل Ancient Locations، نقطة تل القطار على الفرات", "https://ancientlocations.net/folder/2"],
    "aleppo-hadidi-encyclopedia": ["موسوعة الآثار في سورية، تل حديدي (آزو)", "https://mail.arab-ency.com.sy/archeology/details/166811"],
    "aleppo-hadidi-position": ["قاعدة الآثار النباتية ADEMNES، نقطة تل حديدي", "https://www.ademnes.de/db/site.php?s=837"],
    "aleppo-hadidi-salvage": ["جامعة ويسكونسن–ميلووكي، حفريات إنقاذ تل حديدي وغمر جزء من الموقع", "https://bpb-us-w2.wpmucdn.com/sites.uwm.edu/dist/7/429/files/2025/09/artifact-31-1.pdf#page=11"],
    "aleppo-jaade-lyon": ["إريك كوكينيو، وزارة الثقافة الفرنسية، حفريات جعدة المغارة", "https://archeologie.culture.gouv.fr/proche-orient/en/village-djade-el-mughara"],
    "aleppo-jaade-field": ["إريك كوكينيو، تقرير ميداني عن موقع جعدة المغارة على الفرات", "https://www.persee.fr/doc/mom_1274-6525_1998_act_28_1_1103"],
    "aleppo-kosak-tokyo": ["المتحف الجامعي بجامعة طوكيو، حفريات الإنقاذ في تل قوساق شمالي وخرائطه", "https://www.um.u-tokyo.ac.jp/people/lab_nishiaki/tell_kosak_shamali.html"],
    "aleppo-hajj-encyclopedia": ["موسوعة الآثار في سورية، تل الحاج في حوض الخفسة", "https://arab-ency.com.sy/archeology/details/166780"],
    "aleppo-khafsa-1970": ["الجريدة الرسمية السورية، قرار إعادة إحداث بلدية الخفسة، العدد ١١ لعام ١٩٧٠، ص ٢٩ من الملف", "https://odd.syria-report.com/wp-content/uploads/2021/03/1970-03-25-Issue11-Part1.pdf#page=29"],
    "aleppo-khafsa-unhcr": ["المفوضية السامية للأمم المتحدة لشؤون اللاجئين، الخفسة والعودة إلى القرى، تقرير ٢٠١٨", "https://reporting.unhcr.org/sites/default/files/UNHCR%202018%20End%20of%20Year%20report%20ARB.pdf#page=45"],
    "manbij-encyclopedia": ["الموسوعة العربية، منبج", "https://arab-ency.com.sy/details/11382"],
    "suwayda-encyclopedia": ["الموسوعة العربية، السويداء ومدن جبل العرب", "https://arab-ency.com.sy/details/160708"],
    "darayya-encyclopedia": ["موسوعة الآثار في سورية، داريا", "https://arab-ency.com.sy/archeology/details/170466/2024"],
    "muadamiyat-al-sham": ["الجزيرة، معضمية الشام وتاريخ عمرانها وبساتينها", "https://www.aljazeera.net/encyclopedia/2016/5/22/معضمية-الشام"],
    "daraa-encyclopedia": ["موسوعة الآثار في سورية، درعا", "https://arab-ency.com.sy/archeology/details/167037"],
    "daraa-2011": ["الجزيرة، درعا ودورها في احتجاجات ٢٠١١", "https://www.aljazeera.net/encyclopedia/2014/11/13/درعا"],
    "deir-ez-zor-encyclopedia": ["الموسوعة العربية، دير الزور", "https://mail.arab-ency.com.sy/details/10451"],
    "deir-bridge-heritage": ["أرشيف التراث السوري، الجسر المعلّق التاريخي في دير الزور", "https://syrian-heritage.org/ar/الجسر-المعلق-التاريخي-في-مدينة-دير-الز/"],
    "salamiyah-encyclopedia": ["الموسوعة العربية، سلمية", "https://www.arab-ency.com.sy/details/10757"],
    "hama-encyclopedia": ["الموسوعة العربية، حماة ونواعير العاصي", "https://arab-ency.com.sy/details/5745"],
    "hama-1982": ["منظمة العفو الدولية، شهادات ناجين من أحداث حماة عام ١٩٨٢", "https://www.amnesty.org/en/latest/news/2012/02/syria-years-hama-survivors-recount-horror/"],
    "homs-archaeology": ["موسوعة الآثار في سورية، حمص", "https://arab-ency.com.sy/archeology/details/170430"],
    "qadesh-oxford": ["جامعة أكسفورد، مشروع دراسة بقايا النباتات في تل النبي مند", "https://tnm.arch.ox.ac.uk/project.html"],
    "qadesh-vici": ["دليل Vici، موضع قادش في تل النبي مند", "https://vici.org/vici/21291"],
    "nabi-mando-sana": ["سانا، تل قادش وقرية تل النبي مندو في منطقة القصير", "https://sana.sy/tourism/2358834/"],
    "krak-unesco-map": ["اليونسكو، الخرائط والإحداثيات الرسمية لقلعة الحصن", "https://whc.unesco.org/en/list/1229/maps/"],
    "homs-citadel-excavations": ["مؤسسة ماكس فان برشم، تقرير حفريات قلعة حمص", "https://maxvanberchem.org/en/scientific-activities/projects/archeology/11-archeologie/49-the-excavations-at-homs-citadel"],
    "homs-citadel-dai": ["دليل المعهد الأثري الألماني، موضع قلعة حمص", "https://gazetteer.dainst.org/doc/2359999.html"],
    "rastan-arethusa-syriaca": ["المعجم الجغرافي السرياني، أريثوزا والرستن", "https://syriaca.org/place/27"],
    "rastan-arethusa-topostext": ["دليل ToposText، نقطة أريثوزا في الرستن", "https://topostext.org/place/349357UAre"],
    "rastan-arethusa-excavations": ["صحيفة العروبة، مكتشفات تل الرستن وتاريخ أريثوزا", "https://ouruba.alwehda.gov.sy/?p=157472"],
    "rastan-overview": ["الجزيرة، مدينة الرستن وموقعها وسدها على العاصي", "https://www.aljazeera.net/encyclopedia/2014/11/13/الرستن"],
    "mishrifeh-qatna-encyclopedia": ["الموسوعة العربية، قطنا القديمة وبلدة المشرفة", "https://arab-ency.com.sy/details/161581"],
    "qaryatayn-ads": ["خدمة البيانات الأثرية البريطانية، أرشيف حفريات دير مار إليان وواحة القريتين", "https://archaeologydataservice.ac.uk/archives/view/dmeap_ahrb_2004/index.cfm"],
    "qaryatayn-tell-exeter": ["جامعة إكستر، توثيق تل القريتين الأثري", "https://architectureandasceticism.exeter.ac.uk/items/show/317"],
    "qaryatayn-return-ap": ["أسوشيتد برس، شهادات العائلات العائدة إلى القريتين في حزيران ٢٠٢٥", "https://apnews.com/article/e681c510049b1928652bb3ec8a8ca6ff"],
    "mar-elian-unesco": ["اليونسكو، بيان توثيق تدمير دير مار إليان في آب ٢٠١٥", "https://whc.unesco.org/en/news/1338"],
    "mar-elian-vici": ["دليل Vici، موضع دير مار إليان في القريتين", "https://vici.org/vici/23631/"],
    "mar-elian-eparchy": ["أبرشية حمص وحماة والنبك للسريان الكاثوليك، دير مار إليان وإعادة إعماره", "https://syrcathoms.com/en/monastery-of-mar-elian"],
    "qdeir-excavations": ["مجلة Paléorient، حفريات الكدير الأول ومشاغل الأدوات الصوّانية", "https://www.persee.fr/doc/paleo_0153-9345_1986_num_12_2_4408"],
    "qdeir-floor-study": ["دورية علوم الآثار والأنثروبولوجيا، أطوار السكن وأرضيات الكدير في العصر الحجري الحديث", "https://doi.org/10.1007/s12520-025-02283-7"],
    "qdeir-kowm-survey": ["أوليفييه أورانش، مسح تاريخ العمران في الكوم والكدير وخريطة الواحة", "https://publication.doa.gov.jo/uploads/publications/129/SHAJ_5-307-319.pdf#page=1"],
    "idlib-city-encyclopedia": ["الموسوعة العربية، مدينة إدلب", "https://arab-ency.com.sy/details/1119"],
    "jableh-theatre": ["موسوعة الآثار في سورية، مسرح جبلة", "https://arab-ency.com.sy/archeology/details/166613"],
    "latakia-historical-names": ["الموسوعة البريطانية، اللاذقية، طبعة ١٩١١", "https://en.wikisource.org/wiki/1911_Encyclop%C3%A6dia_Britannica/Latakia"],
    "latakia-encyclopedia": ["الموسوعة العربية، اللاذقية", "https://arab-ency.com.sy/details/10655"],
    "tabqa-encyclopedia": ["الموسوعة العربية، مدينة الثورة", "https://arab-ency.com.sy/details/15980"],
    "raqqa-museum-history": ["متحف الرقة، تاريخ المدينة ومحيطها الأثري", "https://raqqa-museum.com/ar/تاريخ/"],
    "raqqa-encyclopedia": ["الموسوعة العربية، الرقة", "https://arab-ency.com.sy/details/160500"],
    "hajar-aswad-study": ["مجلة الجولان، الحجر الأسود في جنوب دمشق", "https://joulan.maysaloon.fr/articles/1000012"],
    "hajar-aswad-returns": ["سيريا ريبورت، عودة سكان إلى أحياء في الحجر الأسود", "https://hlp.syria-report.com/حقوق-السكن-والأراضي-والممتلكات/السماح-بالعودة-إلى-أحياء-جديدة-في-الحج/"],
    "douma-history": ["الجزيرة، دوما في الغوطة الشرقية", "https://www.aljazeera.net/encyclopedia/2018/4/8/دوما-عروس-الغوطة-المستهدفة-بالحصار-وبالغازات-السامة"],
    "douma-opcw": ["منظمة حظر الأسلحة الكيميائية، نتائج التحقيق في واقعة دوما", "https://www.opcw.org/media-centre/news/2023/01/opcw-releases-third-report-investigation-and-identification-team"],
    "harasta-yakut": ["ياقوت الحموي، مدخل حرستا في معجم البلدان", "https://thahabi.org/book/3129/read/772"],
    "sayyida-zaynab-bbc": ["بي بي سي عربي، مقام السيدة زينب ونشأة المدينة", "https://www.bbc.com/arabic/articles/c8rx375k717o"],
    "jarmana-sana": ["سانا، جرمانا وتاريخ عمرانها", "https://sana.sy/locals/2214627/"],
    "yabrud-encyclopedia": ["الموسوعة العربية، يبرود وملاجئ وادي سكفتا", "https://arab-ency.com.sy/details/162960"],
    "yabrud-monuments": ["أوابد سورية، معبد يبرود وكنيسة قسطنطين وهيلانة", "https://monumentsofsyria.com/places/yabrud/"],
    "tartus-encyclopedia": ["الموسوعة العربية، طرطوس وأرواد", "https://arab-ency.com.sy/details/10293"],
    "tartus-cathedral": ["متحف بلا حدود، كاتدرائية طرطوس ومتحفها", "https://explore.museumwnf.org/themes/t-1/c-sy/l-205/m-991"],
    "quneitra-city-encyclopedia": ["الموسوعة العربية، القنيطرة", "https://arab-ency.com.sy/details/12854"],
    "quneitra-un-survey": ["الأمم المتحدة، تقرير المسح الميداني للأضرار في مدينة القنيطرة", "https://digitallibrary.un.org/record/153855/files/A_31_218-EN.pdf#page=48"],
    "maaloula-patriarchate": ["بطريركية أنطاكية للروم الأرثوذكس، معلولا ودير مار تقلا", "https://old.antiochpatriarchate.org/en/print/page/149/"],
    "maaloula-sana": ["سانا، العمارة والتراث الآرامي في معلولا", "https://sana.sy/en/tour-syria/2344536/"],
    "saydnaya-patriarchate": ["بطريركية أنطاكية للروم الأرثوذكس، دير سيدة صيدنايا", "https://old.antiochpatriarchate.org/en/page/دير-سيدة-صيدنايا-البطريركي/146/"],
    "ras-al-ayn-encyclopedia": ["الموسوعة العربية، رأس العين", "https://arab-ency.com.sy/details/10535"],
    "baniyas-archaeology": ["موسوعة الآثار في سورية، بانياس الساحل", "https://mail.arab-ency.com.sy/archeology/details/166254"],
    "safita-castle-study": ["مجلة علوم الأرض لأكاديمية العلوم الفرنسية، دراسة برج صافيتا", "https://comptes-rendus.academie-sciences.fr/geoscience/articles/10.1016/j.crte.2015.06.011/"],
    "barad-archaeology": ["موسوعة الآثار في سورية، براد", "https://arab-ency.com.sy/archeology/details/166269"],
    "dana-archaeology": ["موسوعة الآثار في سورية، آثار الدانا وسهلها", "https://mail.arab-ency.com.sy/archeology/details/167022"],
    "tell-halaf-berlin": ["متحف الشرق الأدنى في برلين، مشروع تل حلف", "https://www.smb.museum/en/museums-institutions/vorderasiatisches-museum/collection-research/research/tell-halaf/"],
    "tell-halaf-tuebingen": ["جامعة توبنغن، حفريات تل حلف قرب رأس العين", "https://uni-tuebingen.de/en/110021"],
    "marqab-encyclopedia": ["الموسوعة العربية، قلعة المرقب", "https://arab-ency.com.sy/details/161587"],
    "marqab-archaeological-location": ["دليل الآثار الزلزالية في حوض البحر الميت، موضع قلعة المرقب", "https://deadseaquake.info/EarthquakeCatalogOfTheDeadSea/Sites/Archaeo/alMarqabCitadel.html"],
    "shaghur-bakas-hpi": ["مبادرة حماية التراث، تقرير موقع قلعة الشغور وبكاس", "https://hpi.tda-sy.org/en/content/614/625/site-monitor-reports/site-monitoring-report-the-castle-of-al-shugoor-%E2%80%93-bakas"],
    "shaghur-bakas-location": ["دليل سوريا المصوّر، إحداثيات موقع قلعة الشغور", "https://syriaphotoguide.com/qalaat-al-shaghur-قلعة-الشغور/"],
    "ariha-city-encyclopedia": ["الموسوعة العربية، أريحا في محافظة إدلب", "https://arab-ency.com.sy/details/1145"],
    "termanin-encyclopedia": ["الموسوعة العربية، ترمانين وديرها القديم", "https://arab-ency.com.sy/details/15040"],
    "azaz-archaeology": ["موسوعة الآثار في سورية، أعزاز (خزازو)", "https://arab-ency.com.sy/archeology/overview/166532"],
    "zabadani-encyclopedia": ["الموسوعة العربية، الزبداني", "https://arab-ency.com.sy/details/16265"],
    "barda-fijeh-encyclopedia": ["الموسوعة العربية، نبع عين الفيجة وقناته القديمة", "https://arab-ency.com.sy/details/161299"],
    "jubbaadin-language": ["غطاس عيد، النظام الصوتي لآرامية معلولا، المقدمة (٢٠٢٤)", "https://www.degruyterbrill.com/document/doi/10.1515/9783111447124-001/pdf?licenseType=open-access#page=1"],
    "sarkha-return": ["سوريا ٢٤، بخعة (الصرخة) والعودة بعد النزوح، ١٩ آب ٢٠٢٥", "https://www.sy-24.com/159396/"],
    "sarkha-damage": ["عنب بلدي، الدمار يمنع سوريين من العودة إلى منازلهم", "https://www.enabbaladi.net/730206/"],
    "jisr-archaeology": ["موسوعة الآثار في سورية، جسر الشغور", "https://arab-ency.com.sy/archeology/details/166700"],
    "harim-archaeology": ["موسوعة الآثار في سورية، قلعة حارم", "https://arab-ency.com.sy/archeology/details/166785"],
    "marmarita-sana": ["سانا، مرمريتا في وادي النصارى بريف حمص", "https://sana.sy/en/economic/2352271/"],
    "kafr-nouran-return": ["فوكس حلب، عودة أهالٍ إلى كفر نوران في عام ٢٠٢٠", "https://focusaleppo.com/2020/11/04/قرية-كفرنوران-عودة-للسكان-وغياب-للخدم/"],
    "ebla-sapienza": ["جامعة سابينزا في روما، البعثة الأثرية الإيطالية في إبلا", "https://dipantichita.web.uniroma1.it/en/italian-archaeological-mission-syria-ebla-syria"],
    "ebla-unimi": ["جامعة ميلانو، موقع إبلا في تل مرديخ", "https://orienteantico.unimi.it/en/ebla-landscape/ebla-mardikh/"],
    "emar-fu-berlin": ["جامعة برلين الحرة، البعثة الأثرية في إيمار", "https://www.geschkult.fu-berlin.de/en/e/altorient/forschungsprojekte/forschung/abgeschlossen_Emar/index.html"],
    "emar-oracc": ["مدوّنة النصوص المسمارية المفتوحة، موضع إيمار", "https://oracc.museum.upenn.edu/geonames/cbd/qpn/x000000970.html"],
    "abu-hureyra-excavation": ["جامعة شيكاغو، تقرير حفريات تل أبي هريرة", "https://oi.uchicago.edu/sites/default/files/uploads/shared/docs/ar/71-80/72-73/72-73_Abu_Hureyra.pdf#page=1"],
    "abu-hureyra-research": ["دراسة في مجلة تاريخ النباتات وعلم الآثار النباتي، موقع تل أبي هريرة وزراعته", "https://link.springer.com/article/10.1007/s00334-023-00945-x"],
    "mureybet-harvard": ["برنامج وايت وليفي بجامعة هارفارد، نشر حفريات تل المريبط", "https://whitelevy.fas.harvard.edu/publications/le-site-neolithique-de-tell-mureybet-syrie-du-nord-en-hommage-jacques-cauvin"],
    "mureybet-animal-remains": ["دراسة بقايا الحيوانات في تل المريبط", "https://media.electre-ng.com/extraits/extrait-id/6487d593f58c3900a5433cc9150e645be9a9148d74e015c92d975e5c0efedd44.pdf#page=4"],
    "mureybet-van-loon-position": ["بيير دوكوس، تل المريبط، إحداثيات موريتس فان لون المنشورة في تقرير الحفريات", "https://excerpts.numilog.com/books/9782222023548.pdf#page=4"],
    "mureybet-getty": ["معهد غيتي للأبحاث، موقع المريبط في قاموس الأسماء الجغرافية", "https://www.getty.edu/vow/TGNFullDisplay?subjectid=6004034"],
    "mureybet-exoriente": ["جمعية إكس أورينته، موضع تل المريبط في قاعدة تأريخ العصر الحجري الحديث", "https://www.exoriente.org/associated_projects/ppnd_site.php?s=44"],
    "sabi-abyad-excavations": ["متحف الآثار الوطني في لايدن، تقرير حفريات تل صبي أبيض الأول وإحداثياته", "https://www.rmo.nl/wp-content/uploads/2022/01/2014-Palma-11-Excavations-at-Late-Neolithic-Tell-Sabi-Abyad-Syria.pdf#page=21"],
    "hammam-turkman-leiden": ["جامعة لايدن، بعثة تل حمام التركمان", "https://www.universiteitleiden.nl/en/research/research-projects/archaeology/tell-hammam-syria"],
    "hammam-turkman-ademnes": ["قاعدة ADEM NES، موضع تل حمام التركمان وأطوار الاستيطان", "https://www.ademnes.de/db/site.php?s=840"],
    "hammam-turkman-encyclopedia": ["موسوعة الآثار في سورية، تل حمام التركمان", "https://arab-ency.com.sy/archeology/details/166879"],
    "damishliyya-survey": ["بيتر أكرمانس، مسح العصر الحجري الحديث في وادي البليخ وحفريات تل الدامشلية", "https://www.persee.fr/doc/paleo_0153-9345_1989_num_15_1_4490?pageId=T1_123"],
    "damishliyya-encyclopedia": ["موسوعة الآثار في سورية، تل الدامشلية", "https://www.arab-ency.com.sy/archeology/overview/167018"],
    "bia-encyclopedia": ["موسوعة الآثار في سورية، تل البيعة وتوتول", "https://arab-ency.com.sy/archeology/details/166413"],
    "bia-asor-position": ["مبادرة التراث الثقافي التابعة لـ ASOR، إحداثيات تل البيعة في تقرير ٣٠ أيلول ٢٠١٤", "https://www.asor.org/wp-content/uploads/2019/09/ASOR_CHI_Weekly_Report_09r.pdf#page=61"],
    "jerf-lyon": ["دانييل ستوردور وتوما مارغيرون، موضع جرف الأحمر وعمارته", "https://www.persee.fr/doc/mom_1274-6525_1998_act_28_1_1102?pageId=T2_94"],
    "jerf-inundation": ["مجلة علم الآثار، توثيق غمر قرية جرف الأحمر عام ١٩٩٩", "https://archive.archaeology.org/0011/abstracts/farmers.html"],
    "jurn-before-dam": ["أرشيف التراث السوري، قرية جرن كبير قبل غمرها بمياه سد تشرين", "https://syrian-heritage.org/das-dorf-jurn-kabir-vor-seiner-flutung-durch-den-tishrin-staudamm/"],
    "tishrin-flooded-villages": ["وكالة هاوار، أسماء قرى سهل الفرات التي غمرها خزان تشرين وشهادات سكانها (٢٠٢١)", "https://hawarnews.com/ar/162140556050392"],
    "boraz-village-life": ["وكالة أنباء المرأة، شهادات عن قرية بوراز قبل غمرها (٢٠٢٣)", "https://jinhaagency.com/ar/alhyat/qryt-bwraz-mn-alqry-alryqt-walqdymt-fy-mqatt-kwbany-35662?page=204"],
    "tishrin-reservoir-map": ["مساهمو OpenStreetMap، مضلع بحيرة تشرين", "https://www.openstreetmap.org/relation/1142386"],
    "jurn-archaeology": ["موسوعة الآثار في سورية، تل جرن كبير", "https://arab-ency.com.sy/archeology/details/166693"],
    "jurn-eidem": ["جيسبر آيديم، أعمال الإنقاذ على الفرات وتوثيق غمر تل جرن كبير", "https://arpi.unipi.it/bitstream/11568/903766/1/Eidem.12.pdf#page=9"],
    "jurn-tell-location": ["دليل Ancient Locations، الموضع التقريبي لتل جرن كبير", "https://ancientlocations.net/folder/2"],
    "tishrin-ahmar-encyclopedia": ["موسوعة الآثار في سورية، تل أحمر (تل برسيب)", "https://arab-ency.com.sy/archeology/overview/166012"],
    "tishrin-ahmar-melbourne": ["جامعة ملبورن، أرشيف حفريات الإنقاذ في تل أحمر", "https://researchdata.edu.au/archaeological-excavations-tell-northern-syria/186567"],
    "tishrin-ahmar-lower-town": ["دراسة أثرية، غمر المدينة السفلى في تل أحمر وبقاء التل المرتفع", "https://fileserver-az.core.ac.uk/download/347187363.pdf#page=165"],
    "tishrin-banat-bazi": ["جامعة لودفيغ ماكسيميليان في ميونخ، تل البنات والمدينة السفلى وقلعة تل البازي", "https://www.en.vorderas-archaeologie.uni-muenchen.de/research/projekt_syrien/lage-und-beschreibung1/index.html"],
    "tishrin-banat-coordinates": ["مشروع خزف المشرق، موضع تل البنات", "https://www.levantineceramics.org/sites/1392-tall-al-banat"],
    "tishrin-banat-encyclopedia": ["موسوعة الآثار في سورية، تلول البنات والكبير", "https://arab-ency.com.sy/archeology/details/166357"],
    "tishrin-banat-burials": ["معهد دراسة الثقافات القديمة بجامعة شيكاغو، مدافن تل البنات وخريطة الموقع", "https://isac.uchicago.edu/sites/default/files/uploads/shared/docs/Publications/OIS/isacs16.pdf#page=140"],
    "tishrin-bazi-location": ["دليل Vici، الموضع التقريبي لقلعة تل البازي", "https://vici.org/vici/31743/?lang=en"],
    "tishrin-abr-yartah": ["طاهر يرته، حفريات قرية العصر الحجري الحديث في تل العبر ٣", "https://www.persee.fr/doc/paleo_0153-9345_2004_num_30_2_1017"],
    "tishrin-abr-location": ["قاعدة تأريخ العصر الحجري الحديث في الشرق الأدنى، تل العبر ٣", "https://www.exoriente.org/associated_projects/ppnd_site.php?s=87"],
    "tishrin-jaada-encyclopedia": ["موسوعة الآثار في سورية، تل جعدة المغارة", "https://arab-ency.com.sy/archeology/details/166725"],
    "tishrin-qumluq-archaeology": ["المعجم الآشوري، تل قوملُق ومسوحه الأثرية", "https://urkesh.org/EL2/Buccellati_and_Kelly-Buccellati_2007_Qurayya%2C_Tall_-_RLA.pdf#page=1"],
    "tishrin-qumluq-location": ["OpenStreetMap، سجل الموقع الأثري لتل قوملُق", "https://www.openstreetmap.org/node/11887319513"],
    "tishrin-halula-excavations": ["جامعة برشلونة، حفريات العصر الحجري الحديث في تل حالولة", "https://diposit.ub.edu/server/api/core/bitstreams/5d4aad28-2606-45bb-a6d3-ba89a4ecf813/content#page=1"],
    "tishrin-halula-location": ["دراسة أثرية منشورة عن تل حالولة وإحداثياته", "https://doi.org/10.1007/s12520-023-01730-7"],
    "najm-archnet": ["أرك نت، قلعة نجم وتوثيق مراحل ترميمها التاريخية", "https://www.archnet.org/sites/17022"],
    "androna-oxford": ["جامعة أكسفورد، حفريات أندرونا ودراسة إدارة المياه", "https://www.arch.ox.ac.uk/androna-andarin-oxford-project"],
    "androna-heidelberg": ["جامعة هايدلبرغ، بعثة التنقيب في الأندرين الأثرية", "https://www.arch.uni-heidelberg.de/de/grabungen-in-al-andarin-androna-1997-2007-2010"],
    "androna-location": ["دليل المعهد الألماني للآثار، موقع الأندرين", "https://gazetteer.dainst.org/doc/2296221.html"],
    "ras-maarra-history": ["تعريف بموقع رأس المعرة واسمها التاريخي", "https://www.alkawthartv.ir/news/240855"],
    "mushrifat-abu-jabbar-gazetteer": ["GeoNames، سجل مشرفة أبو جبار", "https://www.geonames.org/167117/"],
    "tall-kawran-gazetteer": ["GeoNames، سجل تل كوران وأسمائه", "https://www.geonames.org/163479/"],
    "jabburin-gazetteer": ["GeoNames، سجل التجمع السكني جبورين (تل جبورين)", "https://www.geonames.org/11432612/"],
    "kurkat-mapping": ["ويكيبيديا، موضع الكركات وتبعيتها في قلعة المضيق", "https://en.wikipedia.org/wiki/Al-Kurkat"],
    "unesco-bosra": ["اليونسكو، بصرى القديمة", "https://whc.unesco.org/en/list/22/"],
    "unesco-fortresses": ["اليونسكو، قلعة الحصن وقلعة صلاح الدين", "https://whc.unesco.org/en/list/1229/"],
    "latakia-cities": ["محافظة اللاذقية، عرض جغرافي وثقافي لمدن المحافظة", "https://latakia.gov.sy/cultural-overview?filter=cities"],
    "latakia-landmarks": ["محافظة اللاذقية، دليل المعالم الطبيعية والثقافية", "https://latakia.gov.sy/tourist"],
    "kesab-raa": ["مؤسسة أبحاث العمارة الأرمنية، مواقع ومعالم منطقة كسب", "https://armenianarchitecture.org/en/locationsprint/2036"],
    "syrmh-kesab": ["التاريخ السوري المعاصر، كسب ومزارعها في المعجم الجغرافي", "https://syrmh.com/2023/10/21/كسب/"],
    "kesab-history-museum": ["متحف ومعهد الإبادة الأرمنية، تاريخ كسب والقرى المحيطة", "https://www.genocide-museum.am/eng/28.03.2014.php"],
    "nabayn-gazette-2022": ["الجريدة الرسمية السورية، العدد ٢٣ لعام ٢٠٢٢، تنظيم طرق قرية النبعين", "https://odd.syria-report.com/wp-content/uploads/2021/03/2022-06-22-Issue23-Part1.pdf#page=6"],
    "qarah-duran-guide": ["ComeSyria، توثيق قرية قره دوران وكنائسها وعلاقتها بالسمرا", "https://comesyria.com/ar/amakin/qaryat-qarah-duran-kasab"],
    "samra-guide": ["دليل روح سوريا، السمرا في ناحية كسب", "https://govisitsyria.com/destinations/latakia-samra/"],
    "unesco-villages": ["اليونسكو، قرى شمال سوريا القديمة", "https://whc.unesco.org/en/list/1348/"],
    "unesco-villages-eval-3": ["إيكوموس، تقييم قرى شمال سوريا القديمة، جبل سمعان وجبل الزاوية", "https://whc.unesco.org/archive/advisory_body_evaluation/1348.pdf#page=3"],
    "unesco-villages-eval-4": ["إيكوموس، تقييم قرى شمال سوريا القديمة، جبل الزاوية والجبل الأعلى وجبل باريشا", "https://whc.unesco.org/archive/advisory_body_evaluation/1348.pdf#page=4"],
    "bara-heritage": ["أرشيف التراث السوري، البارة الأثرية في جبل الزاوية", "https://syrian-heritage.org/ar/البارة-في-جبل-الزاوية-أكبر-المستوطن/"],
    "refade-encyclopedia": ["موسوعة الآثار في سورية، رفادة", "https://arab-ency.com.sy/archeology/details/167160"],
    "kharab-shams-encyclopedia": ["موسوعة الآثار في سورية، خراب شمس", "https://www.arab-ency.com.sy/archeology/details/166952"],
    "dar-qita-encyclopedia": ["موسوعة الآثار في سورية، دار قيتا", "https://arab-ency.com.sy/archeology/details/167015"],
    "dehes-archaeology": ["أوابد سورية، قرية داحس الأثرية", "https://monumentsofsyria.com/places/dayhis-or-dehes-داحس/"],
    "zawiya-park-four": ["جمعية سوريون من أجل التراث، توثيق قرى متنزه جبل الزاوية الأثري رقم ٤", "https://syriansforheritage.org/?lang=ar&p=4258"],
    "zawiya-park-five": ["جمعية سوريون من أجل التراث، توثيق متنزه رويحة وجرادة", "https://syriansforheritage.org/?lang=ar&p=4382"],
    "al-ala-park-six": ["جمعية سوريون من أجل التراث، توثيق متنزه الجبل الأعلى", "https://syriansforheritage.org/?lang=ar&p=3866"],
    "wastani-park-eight": ["جمعية سوريون من أجل التراث، توثيق متنزه الجبل الوسطاني", "https://syriansforheritage.org/?lang=ar&p=3059"],
    "pleiades": ["Pleiades، دليل المواضع القديمة، المساهمون، CC BY 3.0", "https://pleiades.stoa.org/downloads"],
    "dainst": ["iDAI.gazetteer، المعهد الألماني للآثار، CC BY", "https://gazetteer.dainst.org/"],
    "syriaca": ["The Syriac Gazetteer، الدليل السرياني للمواضع، Syriaca.org، CC BY", "https://syriaca.org/geo/about.html"],
    "leilan-ar": ["اكتشف سورية، موقع تل ليلان", "https://www.discover-syria.com/bank/1019"],
    "qarqbizeh-ar": ["أرشيف التراث السوري، الكنيسة البيزنطية في قرقبيزه", "https://syrian-heritage.org/ar/بقايا-الكنيسة-البيزنطية-في-قرقبيزه/"],
    "qarqbizeh-archnet": ["Archnet، قرقبيزة", "https://www.archnet.org/sites/16849"],
    "sharik-history": ["صهيب محمد المقداد، خربة الشريك، التاريخ السوري المعاصر", "https://syrmh.com/2019/11/01/خربة-الشريك/"],
    "sharik-hawran": ["مؤسسة نبأ، قرى حوران من الاندثار إلى الإعمار والتنظيم", "https://nabaa-sy.online/2021/10/قرى-حوران-من-الاندثار-إلى-الإعمار-والت/"],
    "serjilla-tsukuba": ["جامعة تسوكوبا، دراسة توثيق سرجيلا", "https://rcwasia.hass.tsukuba.ac.jp/conservation/pub_serjilla_en.pdf#page=9"],
    "serjilla-unesco": ["اليونسكو، سرجيلا في ملف ترشيح قرى شمال سوريا القديمة", "https://whc.unesco.org/document/169002#page=84"],
    "baqirha-encyclopedia": ["موسوعة الآثار في سورية، باقرحا", "https://www.arab-ency.com.sy/archeology/details/166248"],
    "baqirha-pleiades": ["Pleiades، باقرحا", "https://pleiades.stoa.org/places/658401"],
    "natural-earth": ["Natural Earth، بيانات خرائط مفتوحة للاستخدام العام 1:10m", "https://www.naturalearthdata.com/about/terms-of-use/"],
    "terrain": ["Mapzen / AWS، نموذج الارتفاعات", "https://registry.opendata.aws/terrain-tiles/"],
    "world-bank": ["البنك الدولي، بيانات سوريا", "https://data.worldbank.org/country/syrian-arab-republic"],
}


def read(name):
    return json.loads((INPUT / f"{name}.json").read_text(encoding="utf-8"))


def write(name, records):
    (DATA / name).write_text(
        json.dumps(records, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


def convert(record, kind=None):
    coordinates = record.get("centroid") or {}
    place = {
        "id": record["id"],
        "ar": record["name"].get("ar"),
        "en": record["name"].get("en"),
        "type": kind or record.get("kind", "locality"),
        "g": record.get("governorateId"),
        "d": record.get("districtId"),
        "n": record.get("subdistrictId"),
        "code": record.get("externalIds", {}).get("ochaPcode"),
        "lat": coordinates.get("latitude"),
        "lon": coordinates.get("longitude"),
        "aliases": list(dict.fromkeys(entry["value"] for entry in record.get("aliases", []))),
        "sources": record.get("sourceIds", []),
        "population": record.get("population"),
        "area": record.get("area"),
    }
    return {key: value for key, value in place.items() if value is not None and value != []}


def clean(value):
    value = unicodedata.normalize("NFKD", value or "")
    return "".join(char for char in value.casefold() if char.isalnum()).replace("ى", "ي").replace("ة", "ه")


def separation(lat1, lon1, lat2, lon2):
    north = (lat1 - lat2) * 111.2
    east = (lon1 - lon2) * 111.2 * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot(north, east)


def candidate_names(record):
    labels = [record.get("ar"), record.get("en"), *record.get("aliases", [])]
    return {name for label in labels if label
            for variant in [label, *re.split(r"_|\s+[-–]\s+", label)]
            if (name := clean(variant))}


def candidate_review(item, objects, by_governorate, actual_governorate, coastal_records, *, distinct=False):
    lat, lon = item["latitude"], item["longitude"]
    gcode = item["governorate_pcode"]
    labels = candidate_names({"ar": item.get("name_ar"), "en": item.get("name_en"),
                              "aliases": item.get("alternate_names_ar", []) + item.get("alternate_names_en", [])})
    near_existing = False
    point_g = actual_governorate(lat, lon)
    local_records = by_governorate.get(gcode, [])
    if point_g and point_g != gcode:
        local_records = [*local_records, *by_governorate.get(point_g, [])]
    for other in local_records:
        if other.get("lat") is None or other.get("lon") is None:
            continue
        if abs(other["lat"] - lat) > .018 or abs(other["lon"] - lon) > .018:
            continue
        distance = separation(other["lat"], other["lon"], lat, lon)
        if distance < .9 and labels.intersection(candidate_names(other)):
            return "candidate_duplicate", None
        if distance < .22:
            near_existing = True
    if near_existing and not distinct:
        return "near_existing", None
    source_ids = [r["source_id"] for r in item["sources"] if r["source"] == "OpenStreetMap (HOT/HDX)"]
    for key in source_ids:
        obj = objects.get(key)
        if not obj or obj.get("abandoned") or obj["place"] not in {"city", "town", "village"}:
            continue
        name = clean(item.get("name_ar"))
        if not name or name not in {clean(obj["ar"]), clean(obj["name"])}:
            continue
        obj_lat, obj_lon = obj["coordinates"]
        if separation(obj_lat, obj_lon, lat, lon) > .65:
            continue
        if item.get("geonames_feature_code") in {"PPLQ", "PPLH", "PPLW"}:
            return "historic_conflict", None
        mapped_governorate = actual_governorate(obj_lat, obj_lon)
        if mapped_governorate is None and coastal_records.get(item["id"]) == key and gcode == "SY06":
            return "mapped_coastal", (key, obj)
        if mapped_governorate != gcode:
            return "border_mismatch", None
        return "mapped_added", (key, obj)
    return "source_disagreement", None


def read_source_areas(boundary_path, level, codes=None):
    from shapely.geometry import shape
    from shapely.validation import make_valid

    with zipfile.ZipFile(boundary_path) as archive:
        features = json.loads(archive.read(f"syr_admin{level}.geojson"))["features"]
    field = f"adm{level}_srcid"
    return {code: make_valid(shape(row["geometry"])) for row in features
            if (code := row["properties"][field]) and (codes is None or code in codes)}


def integrate_jihat(admin, localities, governorate_areas, reviews):
    from shapely.geometry import Point

    def actual_governorate(lat, lon):
        point = Point(lon, lat)
        matches = [code for code, area in governorate_areas.items() if area.covers(point)]
        return matches[0] if len(matches) == 1 else None

    evidence = read("osm-place-evidence")
    with zipfile.ZipFile(INPUT / "jihat.zip") as archive:
        path = next(name for name in archive.namelist() if name.endswith(".json"))
        source = json.loads(archive.read(path))
    codes = {row["code"]: row for row in admin if row.get("code")}
    pending = ("خان شيخون", "دير حافر", "الأتارب")
    district_by_label = {}
    for row in source["admin_units"]["districts"]:
        label = row["admin2Name_ar"]
        code = row["admin2Pcode"]
        if code in codes:
            district_by_label[row["admin1Pcode"], label] = codes[code]
        elif label in pending:
            entry = {
                "id": "district-" + clean(row["admin2Name_en"]), "ar": label,
                "en": row["admin2Name_en"], "type": "district",
                "g": codes[row["admin1Pcode"]]["id"], "sources": ["jihat"]
            }
            if label in pending[1:]:
                entry["sources"].append("aleppo-admin")
            admin.append(entry)
            district_by_label[row["admin1Pcode"], label] = entry

    revised_nahiyas = {}
    for item in source["admin_units"]["subdistricts"]:
        if item["admin2Name_ar"] not in pending:
            continue
        gcode = item["admin1Pcode"]
        district = district_by_label[gcode, item["admin2Name_ar"]]
        label = item["admin3Name_ar"]
        code = item["admin3Pcode"]
        if "غير محسومة" in label:
            continue
        if code in codes:
            converted = codes[code]
            converted["d"] = district["id"]
            converted["sources"] = list(dict.fromkeys([*converted.get("sources", []), "jihat"]))
        else:
            converted = {"id": "subdistrict-" + clean(item["admin3Name_en"]), "ar": label,
                         "en": item["admin3Name_en"], "type": "subdistrict",
                         "g": district["g"], "d": district["id"], "sources": ["jihat"]}
            admin.append(converted)
        revised_nahiyas[district["id"], label] = converted
        if "مركز" in label and "lat" in converted:
            district.update(lat=converted["lat"], lon=converted["lon"])

    by_code = {row["code"]: row for row in localities if row.get("code")}
    by_reference = {}
    existing_by_name = {}
    by_governorate = {}
    governorate_codes = {row["id"]: row["code"] for row in admin if row["type"] == "governorate"}

    def index(row):
        by_reference[row.get("code") or row["id"]] = row
        by_governorate.setdefault(governorate_codes.get(row.get("g")), []).append(row)
        for label in {clean(row.get("ar")), clean(row.get("en"))} - {""}:
            existing_by_name.setdefault((row.get("g"), label), []).append(row)

    for row in localities:
        index(row)
    verified = Counter()
    pending_review = Counter()
    resolved_matches = []
    records = sorted(source["settlements"], key=lambda row: row["status"] != "confirmed_ocha")
    for item in records:
        code = item.get("location_pcode")
        governorate = codes.get(item["governorate_pcode"])
        if not governorate:
            verified["skipped_governorate"] += 1
            continue
        district = district_by_label.get((item["governorate_pcode"], item["district_ar"]))
        district = district or codes.get(item["district_pcode"])
        nahiya = revised_nahiyas.get((district["id"], item["subdistrict_ar"])) if district else None
        if not nahiya and "غير محسومة" not in item["subdistrict_ar"]:
            nahiya = codes.get(item["subdistrict_pcode"])
        if nahiya and district and nahiya.get("d") != district["id"]:
            nahiya = None
        record = by_code.get(code)
        route = None
        distinct_review = reviews.get("distinct", {}).get(item["id"])
        if not record:
            candidates = [
                *existing_by_name.get((governorate["id"], clean(item.get("name_ar"))), []),
                *existing_by_name.get((governorate["id"], clean(item.get("name_en"))), []),
            ]
            if any(candidate.get("lat") is not None and candidate.get("lon") is not None
                   and abs(candidate["lat"] - item["latitude"]) < .008
                   and abs(candidate["lon"] - item["longitude"]) < .008 for candidate in candidates):
                verified["candidate_duplicate"] += 1
                continue
            if item["status"] != "confirmed_ocha":
                if item["id"] in reviews["outside"]:
                    verified["outside_confirmed"] += 1
                    continue
                if item["id"] in reviews["existing"]:
                    resolved_matches.append((item["id"], reviews["existing"][item["id"]]))
                    verified["candidate_duplicate"] += 1
                    continue
                if item["id"] in reviews.get("historical", {}):
                    verified["historical_confirmed"] += 1
                    continue
                status, route = candidate_review(item, evidence["places"], by_governorate,
                                                 actual_governorate, reviews["coastal"],
                                                 distinct=distinct_review is not None)
                if status == "candidate_duplicate":
                    verified[status] += 1
                    continue
                if not route:
                    if distinct_review:
                        raise ValueError(f"Reviewed distinct settlement could not be mapped: {item['id']}")
                    pending_review[status] += 1
                    verified["awaits_review"] += 1
                    continue
            record = {"id": item["id"].lower(), "g": governorate["id"], "lat": item["latitude"],
                      "lon": item["longitude"], "sources": ["geofabrik", "odbl"] if route else ["hdx-syr-populated-places"]}
            if route:
                record["lat"], record["lon"] = route[1]["coordinates"]
                record["mapSource"] = "https://www.openstreetmap.org/" + route[0]
                verified["mapped_added"] += 1
                if status == "mapped_coastal":
                    record["approximateCoordinates"] = True
                    verified[status] += 1
                if distinct_review:
                    record["sources"].extend(distinct_review["sources"])
                    verified["distinct_confirmed"] += 1
            else:
                verified["added"] += 1
            if code:
                record["code"] = code
            localities.append(record)
        else:
            verified["matched"] += 1
        if district:
            record["d"] = district["id"]
        if nahiya:
            record["n"] = nahiya["id"]
        elif district and item["district_ar"] in pending:
            record.pop("n", None)
        record["ar"] = item["name_ar"]
        if item.get("name_en"):
            record.setdefault("en", item["name_en"])
        aliases = [*record.get("aliases", []), *item.get("alternate_names_ar", []),
                   *item.get("alternate_names_en", [])]
        record["aliases"] = list(dict.fromkeys(label for label in aliases if label))
        record["type"] = route[1]["place"] if route else item["type"] if item["type"] != "community" else record.get("type", "locality")
        if item.get("population") and item.get("population_year") and item.get("population_source"):
            record["population"] = {"value": item["population"], "year": item["population_year"],
                                    "sourceIds": ["jihat"], "note": item["population_source"]}
        if item.get("elevation_m") is not None:
            record["elevation"] = item["elevation_m"]
        record["sources"] = list(dict.fromkeys([*record.get("sources", []), "jihat"]))
        if code not in by_code:
            index(record)
    for item_id, match in resolved_matches:
        row = by_reference[match if isinstance(match, str) else match["ref"]]
        if isinstance(match, str):
            continue
        label = match["alias"]
        if label != row.get("ar") and label not in row.get("aliases", []):
            row.setdefault("aliases", []).append(label)
        source = match.get("source", "odbl")
        default_url = "https://www.openstreetmap.org/" + item_id.removeprefix("SY-OSM-").replace("-", "/", 1)
        row.setdefault("events", []).append({
            "label": f"يرد هذا الموضع أيضًا باسم «{label}»",
            "source": source, "url": match.get("url", default_url),
        })
        row["sources"] = list(dict.fromkeys([*row["sources"], source]))
    return verified, pending_review, evidence["snapshots"]


def update_vendor():
    (ROOT / "vendor").mkdir(exist_ok=True)
    with tarfile.open(INPUT / "leaflet.tgz") as archive:
        for name in ["LICENSE", "dist/leaflet.js", "dist/leaflet.css",
                     "dist/images/layers.png", "dist/images/layers-2x.png",
                     "dist/images/marker-icon.png", "dist/images/marker-icon-2x.png",
                     "dist/images/marker-shadow.png"]:
            destination = ROOT / "vendor" / name.removeprefix("dist/")
            destination.parent.mkdir(exist_ok=True)
            with archive.extractfile("package/" + name) as source, destination.open("wb") as output:
                shutil.copyfileobj(source, output)


def simplify_geometry(geometry, tolerance):
    try:
        from shapely.geometry import shape, mapping
    except ImportError:
        return geometry
    reduced = shape(geometry).simplify(tolerance, preserve_topology=True)
    return mapping(reduced)


def boundaries(path, admin):
    by_code = {row.get("code"): row["id"] for row in admin}
    with zipfile.ZipFile(path) as archive:
        for level in range(4):
            layer = json.loads(archive.read(f"syr_admin{level}.geojson"))
            for feature in layer["features"]:
                values = feature["properties"]
                field = f"adm{level}"
                feature["properties"] = {
                    "name": values.get(field + "_name1") or values.get(field + "_name"),
                    "id": by_code.get(values.get(field + "_srcid")),
                    "valid": values.get("valid_from"),
                }
                feature["geometry"] = simplify_geometry(feature["geometry"], [0.003, 0.002, 0.0013, 0.001][level])
            write(f"adm{level}.json", layer)


def historical_geonames(admin, localities, curated, governorate_areas):
    from shapely.geometry import Point
    from shapely.strtree import STRtree

    provinces = {row["code"]: row["id"] for row in admin if row["type"] == "governorate"}
    codes = [code for code in governorate_areas if code in provinces]
    tree = STRtree([governorate_areas[code] for code in codes])
    catalogue = {}
    for row in localities + curated:
        for label in [row.get("ar"), row.get("en")]:
            if label:
                catalogue.setdefault(clean(label), []).append(row)
    status = {
        "PPLH": "موضع تاريخي في دليل الأسماء",
        "PPLQ": "موضع مصنّف مهجورًا في دليل الأسماء",
        "PPLW": "موضع مصنّف مدمّرًا في دليل الأسماء",
    }
    source_classifications = {"PPLQ": "abandoned", "PPLW": "destroyed"}
    seen = set()
    for country, filename in [("SY", "geonames.zip"), ("IL", "geonames-il.zip")]:
        with zipfile.ZipFile(INPUT / filename) as archive, archive.open(country + ".txt") as source:
            for line in source:
                fields = line.decode("utf-8").rstrip().split("\t")
                code = fields[7]
                if code not in status or fields[0] in seen or fields[0] in {"12047680", "12148761"}:
                    continue
                lat, lon = float(fields[4]), float(fields[5])
                candidates = tree.query(Point(lon, lat), predicate="within")
                if not len(candidates):
                    continue
                gov = provinces[codes[int(candidates[0])]]
                labels = [word for word in fields[3].split(",") if word and not any("א" <= c <= "ת" for c in word)]
                ar = next((word for word in labels if any("ا" <= c <= "ي" for c in word)), None)
                matched = []
                for label in [fields[1], ar]:
                    matched.extend(catalogue.get(clean(label), []))
                existing = next((row for row in matched if row.get("g") == gov and (
                    (row in curated and "lat" not in row) or (
                        row.get("lat") is not None and row.get("lon") is not None and
                        abs(row["lat"] - lat) < .005 and abs(row["lon"] - lon) < .005
                    )
                )), None)
                seen.add(fields[0])
                url = "https://www.geonames.org/" + fields[0] + "/"
                if existing:
                    if existing["type"] == "historical" and "lat" not in existing:
                        existing.update(lat=lat, lon=lon, referenceUrl=url)
                        existing.setdefault("sources", []).append("geonames-sy")
                    elif existing["type"] != "historical":
                        existing["historicalNote"] = status[code] + " بحسب GeoNames. تُراجع الحالة الراهنة عند توفر مصدر أحدث."
                        existing["referenceUrl"] = url
                    if code in source_classifications:
                        classifications = existing.setdefault("historyStatus", [])
                        if source_classifications[code] not in classifications:
                            classifications.append(source_classifications[code])
                    continue
                description = {
                    "id": "historic-geonames-" + fields[0], "type": "historical",
                    "ar": ar, "en": fields[1], "aliases": labels[:14], "lat": lat, "lon": lon,
                    "g": gov, "summary": status[code] + " (GeoNames).",
                    "referenceUrl": url, "sources": ["geonames-sy"],
                }
                if code in source_classifications:
                    description["historyStatus"] = [source_classifications[code]]
                curated.append(description)
                for label in (ar, fields[1]):
                    if label:
                        catalogue.setdefault(clean(label), []).append(description)


def assign_historical_subdistricts(rows, admin, boundary_path):
    from shapely.geometry import Point
    from shapely.strtree import STRtree

    scopes = {row["code"]: row for row in admin if row["type"] == "subdistrict" and row.get("code")}
    areas = read_source_areas(boundary_path, 3)
    codes = list(areas)
    tree = STRtree(list(areas.values()))
    for row in rows:
        if (row["type"] != "historical" or row.get("n") or
                row.get("lat") is None or row.get("lon") is None):
            continue
        matches = tree.query(Point(row["lon"], row["lat"]), predicate="within")
        if len(matches) != 1:
            continue
        scope = scopes.get(codes[matches[0]])
        if not scope or row.get("g") != scope["g"] or row.get("d") not in (None, scope["d"]):
            continue
        row.update(d=scope["d"], n=scope["id"], administrativeBoundarySource="boundaries")
        sources = row.setdefault("sources", [])
        if "boundaries" not in sources:
            sources.append("boundaries")


def add_editorial_details(rows, enrichment):
    for row in rows:
        additions = enrichment.get(row.get("code")) or enrichment.get(row["id"], {})
        for key, value in additions.items():
            if key in {"sources", "aliases", "historyStatus"}:
                row[key] = list(dict.fromkeys([*row.get(key, []), *value]))
            elif key == "events":
                row.setdefault(key, []).extend(value)
            else:
                row[key] = value


def apply_reviewed_positions(rows, admin, boundary_path, reviews):
    from shapely.geometry import Point

    by_reference = {row.get("code") or row["id"]: row for row in rows}
    codes = {row["id"]: row["code"] for row in admin if row.get("code")}
    needed = {codes[by_reference[reference]["n"]] for reference in reviews}
    areas = read_source_areas(boundary_path, 3, needed)
    for reference, entry in reviews.items():
        row = by_reference[reference]
        lat, lon = entry["coordinates"]
        if not areas[codes[row["n"]]].covers(Point(lon, lat)):
            raise ValueError(f"Reviewed position is outside the assigned subdistrict: {reference}")
        row.update(lat=lat, lon=lon, approximateCoordinates=True)
        row.pop("mapSource", None)
        row.pop("elevation", None)
        source = entry["source"]
        row.setdefault("events", []).append({"label": entry["label"], "source": source, "url": entry["url"]})
        row["sources"] = list(dict.fromkeys([*row["sources"], source]))


def audit_ocha_codes(localities, locations, neighbourhoods):
    published = {row["code"] for row in localities if row.get("code")}
    audit = {}
    for rows, column, field in [
        (locations, "Location_Pcode", "locations"),
        (neighbourhoods, "Neighbourhood_Pcode", "neighbourhoods"),
    ]:
        codes = {row[column] for row in rows if row[column]}
        missing = sorted(codes - published)
        audit[field] = {"source": len(codes), "matched": len(codes) - len(missing), "missing": missing}
    return audit


def add_urban_areas(localities, neighbourhoods):
    source = "hdx-syr-populated-places"
    by_code = {row["code"]: row for row in localities if row.get("code")}
    for entry in neighbourhoods:
        if entry["admin1Pcode"] != "SY01":
            continue
        row = by_code[entry["Neighbourhood_Pcode"]]
        if row["type"] != "neighbourhood" or row["g"] != "sy-damascus":
            raise ValueError(f"Unexpected Damascus neighbourhood: {row['id']}")
        if entry["admin4Pcode"] == "C1002":
            row["urbanArea"] = "اليرموك"
        elif entry["areaPcode"] and entry["areaName_ar"]:
            row["urbanArea"] = entry["areaName_ar"]
        else:
            continue
        row["sources"] = list(dict.fromkeys([*row.get("sources", []), source]))
    yarmouk = by_code["C1002"]
    yarmouk["urbanArea"] = "اليرموك"
    yarmouk["sources"] = list(dict.fromkeys([*yarmouk.get("sources", []), source]))


def add_census_counts(units, rows, locations, neighbourhoods, reviewed, supplemental, verified_map_links):
    census_path = INPUT / "population-statistics-census-2004.htm"
    matched, audit, unresolved = matching_counts(census_path, locations, neighbourhoods, units, rows, reviewed,
                                                 supplemental=supplemental)
    census_keys = {(place.province, place.district, place.subdistrict, place.city, place.name, place.population): place
                   for _, place, _ in unresolved}
    atlas_rows = {row.get("code") or row["id"]: row for row in rows}
    for entry in verified_map_links:
        reference = entry.get("reference") or entry["settlement"]["id"]
        row = atlas_rows.get(reference)
        if reference in matched or not row or row["n"] != entry["scope"]:
            raise ValueError(f"Invalid or already matched census reference: {reference}")
        try:
            place = census_keys.pop(tuple(entry["census"]))
        except KeyError as error:
            raise ValueError(f"Missing or already matched census row for {reference}") from error
        evidence = f"https://www.openstreetmap.org/node/{entry['node']}"
        if row.get("mapSource") != evidence:
            row["censusMapSource"] = evidence
            row["sources"] = list(dict.fromkeys([*row.get("sources", []), "odbl"]))
        if place.name not in (row.get("ar"), *row.get("aliases", ())):
            row.setdefault("aliases", []).append(place.name)
        matched[reference] = place
        audit["neighbourhoods" if place.city else "localities"] += 1
        audit["unmatched"] -= 1
    links = {}
    replaced = 0
    for row in rows:
        place = matched.get(row.get("code") or row["id"])
        if place is None:
            continue
        links[place] = row["id"]
        previous = row.get("population")
        if not previous or previous["year"] == 2004:
            if previous and previous["value"] != place.population:
                replaced += 1
            row["population"] = {"value": place.population, "year": 2004,
                                 "sourceIds": list(dict.fromkeys([place.source, CENSUS_SOURCE]))}
        else:
            row["census2004"] = place.population
    audit["updatedFigures"] = replaced
    census_directory = []
    for place in read_census(census_path):
        entry = {
            "name": place.name, "province": place.province, "district": place.district,
            "subdistrict": place.subdistrict, "population": place.population,
        }
        if place.city:
            entry["city"] = place.city
        if place in links:
            entry["place"] = links[place]
        if place.source != CENSUS_SOURCE:
            entry["source"] = place.source
        census_directory.append(entry)
    if sum("place" in entry for entry in census_directory) != len(matched):
        raise ValueError("The census directory does not preserve all verified matches")
    write("census-2004.json", census_directory)
    return audit


def add_administrative_history(rows, pages):
    by_reference = {row.get("code") or row["id"]: row for row in rows}
    for page in pages:
        if "page" in page:
            citation = {"page": page["page"], "url": f"{ADMINISTRATIVE_SCAN}#page={page['page'] + 6}"}
        else:
            citation = {"documentPage": page["documentPage"], "url": f"{ADMINISTRATIVE_SCAN}#page={page['documentPage']}"}
        for reference, entry in page["places"].items():
            row = by_reference[reference]
            record = {
                **entry, "year": 1952, "district": page["district"], "subdistrict": page["subdistrict"],
                **citation,
            }
            if page.get("governorate"):
                record["governorate"] = page["governorate"]
            row.setdefault("administrativeHistory", []).append(record)
            row["sources"] = list(dict.fromkeys([*row["sources"], ADMINISTRATIVE_SOURCE]))
            if "documentPage" in page:
                names = [entry["name"], *entry.get("otherNames", [])]
                known_names = candidate_names(row)
                aliases = [name for name in names if clean(name) not in known_names]
                if aliases:
                    row["aliases"] = list(dict.fromkeys([*row.get("aliases", []), *aliases]))


def add_administrative_decisions(rows, decisions, *, source=ADMINISTRATIVE_SOURCE,
                                 issuer="وزارة الداخلية", document=ADMINISTRATIVE_SCAN):
    by_reference = {row["id"]: row for row in rows}
    by_reference.update((row["code"], row) for row in rows if row.get("code"))
    documented = set()
    for decision in decisions:
        page = decision["documentPage"]
        number = str(decision["decision"]).translate(ARABIC_DIGITS)
        labels = decision.get("statements", {}).copy()
        for reference, (old_names, new_names) in decision.get("renames", {}).items():
            row = by_reference[reference]
            former = " و".join(f"«{name}»" for name in old_names)
            adopted = " و".join(f"«{name}»" for name in new_names)
            labels[reference] = f"أقرّ قرار {issuer} رقم {number} تسمية {adopted} بدل {former}"
            row["aliases"] = list(dict.fromkeys([
                *row.get("aliases", []), *(name for name in old_names + new_names if name != row["ar"]),
            ]))
        for reference, label in labels.items():
            row = by_reference[reference]
            if reference in decision.get("statements", {}):
                label = f"{label} بموجب القرار رقم {number}"
            row.setdefault("events", []).append({
                "label": label,
                "date": decision["date"],
                "source": source,
                "documentPage": page,
                "url": f"{document}#page={page}",
            })
            row["sources"] = list(dict.fromkeys([*row["sources"], source]))
            documented.add(reference)
    return len(documented)


def add_golan_documentation(rows, entries):
    by_reference = {row.get("code") or row["id"]: row for row in rows}
    for reference, entry in entries.items():
        row = by_reference[reference]
        source = "marsad-communities-" + entry.get("edition", "en")
        url = f"{LINKS[source][1]}#page={entry['page']}"
        row.setdefault("events", []).append({
            "label": "أدرجه كتيّب المرصد ضمن التجمعات التي هُدمت بعد احتلال الجولان عام ١٩٦٧",
            "source": source, "documentPage": entry["page"], "url": url,
        })
        row["sources"] = list(dict.fromkeys([*row.get("sources", []), source]))
        row["historyStatus"] = list(dict.fromkeys([*row.get("historyStatus", []), "destroyed", "displaced"]))
        if entry.get("population") and not row.get("population"):
            row["population"] = {"value": entry["population"], "year": 1967, "sourceIds": [source],
                                 "note": entry.get("populationNote", "تقدير كتيّب المرصد")}


def add_gazetteer_attestations(rows, pages_by_place, source, label, year=None, page_path="#page={page}"):
    by_reference = {row.get("code") or row["id"]: row for row in rows}
    event = {"label": label, "source": source}
    if year is not None:
        event["year"] = year
    for reference, pages in pages_by_place.items():
        row = by_reference[reference]
        row.setdefault("events", []).extend({
            **event, "documentPage": page,
            "url": LINKS[source][1] + page_path.format(page=page, leaf=page - 1),
        } for page in pages)
        row["sources"] = list(dict.fromkeys([*row.get("sources", []), source]))


def add_1945_gazetteer(rows, references):
    by_reference = {row.get("code") or row["id"]: row for row in rows}
    source = "syria-gazetteer-1945"
    population_count = 0
    for reference, entry in references.items():
        row = by_reference[reference]
        page = entry["page"]
        label = "ورد الموضع في دليل أسماء أماكن سوريا"
        if name := entry.get("name"):
            label = f"ورد الموضع باسم «{name}» في دليل أسماء أماكن سوريا"
            if name != row.get("ar") and name not in row.get("aliases", []):
                row.setdefault("aliases", []).append(name)
        if "population" in entry:
            population = entry["population"]
            if not isinstance(population, int) or population < 0:
                raise ValueError(f"Invalid population figure in the 1945 gazetteer: {reference}")
            number = f"{population:,}".replace(",", "٬").translate(ARABIC_DIGITS)
            if name:
                label += f"، الذي أورد له عدد سكان قدره {number} نسمة"
            else:
                label = f"نشر دليل أسماء أماكن سوريا عدد سكان الموضع وقدره {number} نسمة"
            population_count += 1
        row.setdefault("events", []).append({
            "label": label, "source": source, "year": 1945,
            "documentPage": page, "url": f"{LINKS[source][1]}#page={page}",
        })
        row["sources"] = list(dict.fromkeys([*row["sources"], source]))
    return population_count


def add_national_gazetteer_profiles(rows, profiles):
    by_reference = {row.get("code") or row["id"]: row for row in rows}
    for reference, (volume, page, summary) in profiles.items():
        row = by_reference[reference]
        if row.get("summary"):
            raise ValueError(f"National gazetteer profile would replace an existing profile: {reference}")
        source = f"national-gazetteer-{volume}"
        event = next((event for event in row.get("events", [])
                      if event["source"] == source and event.get("documentPage") == page), None)
        if event is None:
            raise ValueError(f"Missing national gazetteer citation for {reference} at {volume}/{page}")
        row["summary"] = summary
        row["summaryReference"] = {"source": source, "url": event["url"]}


def add_resettlement_references(rows, references):
    by_code = {row["code"]: row for row in rows if row.get("code")}
    source = "euphrates-resettlement"
    recorded = set()
    for page, entries in references.items():
        for code, families in entries.items():
            row = by_code[code]
            if code in recorded or row["g"] != "sy-al-hasakah":
                raise ValueError(f"Invalid Euphrates resettlement reference: {code}")
            recorded.add(code)
            count = str(families).translate(ARABIC_DIGITS)
            row.setdefault("events", []).append({
                "label": f"بعد غمر أراضٍ في وادي الفرات، يوثّق ملحق الدراسة تخصيص أراضٍ في هذا الموضع لـ{count} أسرة خلال سبعينيات القرن العشرين",
                "source": source, "documentPage": int(page), "url": f"{EUPHRATES_STUDY}#page={page}",
            })
            row["sources"] = list(dict.fromkeys([*row["sources"], source]))
    return len(recorded)


def add_settlement_links(rows, pairs):
    by_reference = {row.get("code") or row["id"]: row for row in rows}
    for past, present, *labels in pairs:
        former = by_reference[past]
        destination = by_reference[present]
        if former["type"] != "historical" or destination["type"] == "historical":
            raise ValueError(f"Invalid historic settlement pair: {past}, {present}")
        to_present, to_past = labels[0] if labels else ("تجمّع مرتبط بعد الغمر", "الموضع القديم")
        former.setdefault("relatedPlaces", []).append({"id": destination["id"], "label": to_present})
        destination.setdefault("relatedPlaces", []).append({"id": former["id"], "label": to_past})


def add_displacement_references(rows, pages):
    by_code = {row["code"]: row for row in rows if row.get("code")}
    source = "ezks-displacement"
    seen = set()
    for page, codes in pages.items():
        for code in codes:
            if code in seen:
                raise ValueError(f"Duplicate displacement reference for {code}")
            seen.add(code)
            row = by_code[code]
            row.setdefault("events", []).append({
                "label": "أوردت دراسة ميدانية تقديراتٍ لمن نزحوا من هذا الموضع داخل سوريا أو غادروها بين ٢٠١١ و٢٠٢٣",
                "source": source, "url": f"{LINKS[source][1]}#page={page}",
            })
            row["historyStatus"] = list(dict.fromkeys([*row.get("historyStatus", []), "displaced"]))
            row["sources"] = list(dict.fromkeys([*row.get("sources", []), source]))
    return len(seen)


def add_afrin_references(rows, units, records):
    units_by_id = {row["id"]: row for row in units}
    for entry in records["settlements"]:
        area = units_by_id[entry["n"]]
        rows.append({
            **{key: value for key, value in entry.items() if key != "map"},
            "g": area["g"], "d": area["d"], "sources": ["odbl", "afrin-archive"],
            "mapSource": f"https://www.openstreetmap.org/{entry['map']}",
        })
    by_reference = {row.get("code") or row["id"]: row for row in rows}
    for reference, (filename, local_name) in records["references"].items():
        row = by_reference[reference]
        if row.get("d") != "sy-aleppo-afrin":
            raise ValueError(f"Afrin reference outside its district: {reference}")
        row["aliases"] = list(dict.fromkeys([*row.get("aliases", []), local_name]))
        row["localName"] = local_name
        row["localHistoryUrl"] = "https://www.afrinarchive.com/village_sites/" + quote(filename, safe="")
    return len(records["references"])


def add_reviewed_settlements(rows, admin, boundary_path, entries):
    from shapely.geometry import Point

    units = {unit["id"]: unit for unit in admin}
    codes = {units[entry["n"]]["code"] for entry in entries if "lat" in entry}
    areas = read_source_areas(boundary_path, 3, codes)
    for entry in entries:
        area = units[entry["n"]]
        lat, lon = entry.get("lat"), entry.get("lon")
        if (lat is None) != (lon is None):
            raise ValueError(f"Reviewed settlement needs both coordinates: {entry['id']}")
        if lat is not None and not areas[area["code"]].covers(Point(lon, lat)):
            raise ValueError(f"Reviewed settlement is outside the assigned subdistrict: {entry['id']}")
        assert set(entry["sources"]) <= LINKS.keys(), entry["id"]
        record = {**entry, "g": area["g"], "d": area["d"]}
        record.pop("censusName", None)
        rows.append(record)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("boundaries", type=Path)
    args = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    admin = []
    for name in ("governorate", "district", "subdistrict"):
        admin.extend(convert(row, name) for row in read(name + "s"))
    localities = [convert(row) for row in read("localities")]
    editorial = json.loads((ROOT / "scripts" / "places.json").read_text(encoding="utf-8"))
    mapped_review = editorial["mappedReview"]
    governorate_areas = read_source_areas(args.boundaries, 1)
    comparison, pending_review, snapshots = integrate_jihat(admin, localities, governorate_areas, mapped_review)
    afrin_references = json.loads((ROOT / "scripts" / "afrin-references.json").read_text(encoding="utf-8"))
    afrin_reference_count = add_afrin_references(localities, admin, afrin_references)
    kasab_places = json.loads((ROOT / "scripts" / "kasab-places.json").read_text(encoding="utf-8"))
    verified_map_links = json.loads((ROOT / "scripts" / "census-map-references.json").read_text(encoding="utf-8"))
    census_settlements = [entry["settlement"] for entry in verified_map_links if "settlement" in entry]
    add_reviewed_settlements(localities, admin, args.boundaries,
                             kasab_places + editorial["reviewedSettlements"] + census_settlements)
    add_editorial_details(localities, editorial["enrichment"])
    apply_reviewed_positions(localities, admin, args.boundaries, editorial["positionReview"])
    add_administrative_history(localities, editorial["administrativeHistory"])
    boundaries(args.boundaries, admin)
    historical_geonames(admin, localities, editorial["historical"], governorate_areas)
    add_editorial_details(editorial["historical"], editorial["enrichment"])
    historical_ids = {row["id"] for row in editorial["historical"]}
    localities.extend(editorial["historical"])
    for redundant, historical in editorial["historicalDuplicates"].items():
        record = next(row for row in localities if row["id"] == redundant)
        assert not record.get("code") and historical in historical_ids
        localities.remove(record)
    assert set(mapped_review.get("historical", {}).values()) <= {
        row["id"] for row in localities if row["type"] == "historical"
    }
    assign_historical_subdistricts(localities, admin, args.boundaries)
    add_golan_documentation(localities, editorial["golanDocumentation"])
    gazetteer_1945 = json.loads((ROOT / "scripts" / "gazetteer-1945.json").read_text(encoding="utf-8"))
    gazetteer_1945_population_count = add_1945_gazetteer(localities, gazetteer_1945)
    syriac_name_references = json.loads((ROOT / "scripts" / "syriac-name-references.json").read_text(encoding="utf-8"))
    add_gazetteer_attestations(localities, syriac_name_references, "ayyub-syriac-names",
                              "ورد اسم الموضع في كتاب برصوم أيوب", 2000)
    national_gazetteer = json.loads((ROOT / "scripts" / "national-gazetteer-references.json").read_text(encoding="utf-8"))
    for volume, references in national_gazetteer.items():
        add_gazetteer_attestations(localities, references, f"national-gazetteer-{volume}",
                                  f"ورد الموضع في المعجم الجغرافي السوري، المجلد {NATIONAL_GAZETTEER_VOLUMES[volume]}",
                                  page_path="/page/n{leaf}/mode/1up")
    gazetteer_profiles = json.loads((ROOT / "scripts" / "national-gazetteer-profiles.json").read_text(encoding="utf-8"))
    add_national_gazetteer_profiles(localities, gazetteer_profiles)
    displacement_references = json.loads((ROOT / "scripts" / "displacement-references.json").read_text(encoding="utf-8"))
    displacement_count = add_displacement_references(localities, displacement_references)
    resettlement_references = json.loads((ROOT / "scripts" / "euphrates-resettlement.json").read_text(encoding="utf-8"))
    resettlement_count = add_resettlement_references(localities, resettlement_references)
    add_settlement_links(localities, editorial["settlementLinks"])
    all_rows = admin + localities
    all_keys = {row["id"] for row in all_rows}
    assert len(all_keys) == len(all_rows)
    assert all(row.get(parent) in all_keys for row in localities
               for parent in ("g", "d", "n") if row.get(parent))
    assert all(link["id"] in all_keys for row in all_rows for link in row.get("relatedPlaces", ()))
    geographic_places = [row for row in localities if row["type"] not in {"historical", "context"}]
    counts = Counter(row["g"] for row in geographic_places)
    profiles = Counter(row["g"] for row in geographic_places if row.get("summary"))
    map_counts = Counter(row["g"] for row in geographic_places if row.get("lat") is not None and row.get("lon") is not None)
    historic_counts = Counter(row["g"] for row in localities if row["type"] == "historical")
    missing_names = Counter(row["g"] for row in localities if not row.get("ar"))
    locations, neighbourhoods = ocha_rows(INPUT / "ocha-settlements.xlsx")
    add_urban_areas(localities, neighbourhoods)
    ocha = audit_ocha_codes(localities, locations, neighbourhoods)
    supplemental_census = {ref.lower(): entry["censusName"] for ref, entry in mapped_review.get("distinct", {}).items()
                           if entry.get("censusName")}
    supplemental_census.update({entry["id"]: entry["censusName"] for entry in editorial["reviewedSettlements"]
                                if entry.get("censusName")})
    census_audit = add_census_counts(admin, localities, locations, neighbourhoods, editorial["censusReviewedNames"],
                                    supplemental_census, verified_map_links)
    administrative_references = json.loads((ROOT / "scripts" / "administrative-references-1952.json").read_text(encoding="utf-8"))
    add_administrative_history(localities, administrative_references)
    administrative_decisions = json.loads((ROOT / "scripts" / "administrative-decisions-1952.json").read_text(encoding="utf-8"))
    administrative_decision_count = add_administrative_decisions(all_rows, administrative_decisions)
    amuda_decisions = json.loads((ROOT / "scripts" / "administrative-decisions-1971.json").read_text(encoding="utf-8"))
    amuda_source = "hasakah-amuda-1971"
    amuda_decision_count = add_administrative_decisions(
        all_rows, amuda_decisions, source=amuda_source, issuer="وزارة الإدارة المحلية",
        document=LINKS[amuda_source][1].split("#", 1)[0],
    )
    write("directory.json", {"units": admin, "places": localities})
    write("metadata.json", {
        "sources": LINKS,
        "reviewedOn": editorial["reviewedOn"],
        "coverage": [{"name": row["ar"], "count": counts[row["id"]], "mapped": map_counts[row["id"]],
                      "profiles": profiles[row["id"]],
                      "historical": historic_counts[row["id"]], "missingArabic": missing_names[row["id"]]}
                     for row in admin if row["type"] == "governorate"],
        "count": sum(counts.values()),
        "profileCount": sum(profiles.values()),
        "historicalCount": sum(row["type"] == "historical" for row in localities),
        "historyStatusCounts": dict(Counter(status for row in localities for status in row.get("historyStatus", ()))),
        "administrativeHistoryCount": sum(bool(row.get("administrativeHistory")) for row in localities),
        "administrativeDecisionCount": administrative_decision_count,
        "amuda1971DecisionCount": amuda_decision_count,
        "golanDocumentationCount": len(editorial["golanDocumentation"]),
        "gazetteer1945Count": len(gazetteer_1945),
        "gazetteer1945PopulationCount": gazetteer_1945_population_count,
        "syriacNameReferenceCount": len(syriac_name_references),
        "nationalGazetteerCount": len({reference for volume in national_gazetteer.values() for reference in volume}),
        "displacementStudyCount": displacement_count,
        "euphratesResettlementCount": resettlement_count,
        "afrinReferenceCount": afrin_reference_count,
        "afrinAddedCount": len(afrin_references["settlements"]),
        "kasabAddedCount": len(kasab_places),
        "missingArabic": sum(not row.get("ar") for row in localities),
        "comparison": comparison,
        "reviewedPositionCount": len(editorial["positionReview"]),
        "pendingReview": pending_review,
        "reviewSources": sorted(set(mapped_review["outside"].values())),
        "mapSnapshots": snapshots,
        "ochaAudit": ocha,
        "censusAudit": census_audit,
        "notes": [
            "قورنت رموز الدليل الجغرافي OpenSyria 0.1.5 مع دليل جهات سورية (٢٢ كانون الأول ٢٠٢٦). تختلف فئات السجلات بين مدينة أو بلدة أو حيّ أو موضع عام، وقد تتضمن مواضع غير مأهولة حاليًا.",
            "بعض الأماكن موثّقة على OpenStreetMap. أُدرجت بعد مطابقة الاسم والإحداثيات والمحافظة وفحص التكرار. تظهر في بطاقاتها جهة التوثيق ورابط السجل الخرائطي. تشير علامة الموقع التقريبي إلى تفاوت دقة الإحداثيات في المصادر.",
            "تشمل مراجعة الحدود مواضع تسندها مراجع مستقلة إلى الأردن والعراق ولبنان وتركيا. استُخدمت حدود أوتشا الأصلية لفحص تبعية المواضع التاريخية القريبة من الحدود.",
            "يتضمّن الدليل الأتارب ودير حافر وخان شيخون، وتبقى طبقات الحدود المؤرّخة ظاهرة بمصدرها. قاعدة الأماكن المشتقة متاحة بموجب ODbL 1.0 مع نسب كل مصدر.",
            "تستند الطبقة التاريخية الأولية إلى تصنيفات GeoNames وإلى حالات ذات مراجع مستقلة. التصنيف الجغرافي لا يثبت سبب الإخلاء أو تاريخ الحدث أو حالة السكن الراهنة.",
            "تضم طبقة المعالم مواقع من اليونسكو وPleiades وiDAI.gazetteer. تشير النقاط إلى المواقع المرجعية للمعالم، وتُفصل هذه الطبقة عن إحصاء القرى والتجمعات.",
            "أرقام تعداد ٢٠٠٤ تاريخية. طوبقت أسماء التجمعات ضمن نواحيها والأحياء ضمن مدنها. تظهر أرقام السنوات الأخرى بتاريخها ومصدرها.",
            "تعرض تصفية أحياء دمشق النطاقات المحلية في جدول تجمعات أوتشا المؤرّخ. جُمعت الأحياء الثلاثة التابعة لتجمع اليرموك تحت اسمه، وتبقى بيانات النواحي والمناطق الإدارية متاحة في عوامل التصفية الأخرى.",
        ],
    })
    update_vendor()
    print(f"Directory: {len(admin)} units, {len(localities)} places")
    print(dict(comparison))
    print("2004 census:", census_audit)


if __name__ == "__main__":
    main()
