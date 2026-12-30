"""Jokes, comfort and «necəsən?» for the brain on this computer, written by hand.

Tried with the real Gemma (2026-12-30): it refused jokes («kreativlik qabiliyyətim yoxdur») or told ones without a point, and to «qaranlıqdan
qorxuram» it said that a program feels no fear; asked to go on after a warm first sentence it wrote nonsense. So the program tells the joke and the
comfort itself, in other words each time; the model only answers a question that came with the trouble (local.py). Every function takes the person's words in plain letters.
"""
import random
import re

import ready

# ---------- jokes ----------
JOKES = (  # what it is about, jokes
    (r"proqram|kod|developer|it(ci)?\b|hacker|haker", (
        "Arvad proqramçı ərinə deyir: mağazadan bir çörək al, yumurta olsa, on dənə al. Kişi on çörəklə qayıdır və deyir: yumurta var idi.",
        "Proqramçıdan soruşurlar: kod niyə işləmir? Deyir: bilmirəm. Bəs dünən niyə işləyirdi? Deyir: onu heç bilmirəm.",
        "Proqramçı deyir: beş dəqiqəlik işdir. Üç gün sonra yenə deyir: beş dəqiqəlik işdir.",
        "Proqramçı bütün gecə səhvi axtarır və hirslənir: bu kodu kim yazıb? Baxır ki, özü yazıb.",
        "Müştəri deyir: saytım açılmır. Proqramçı deyir: qəribədir, məndə açılır. Müştəri deyir: onda ünvanı deyin, gəlim sizdə baxım.")),
    (r"mekteb|muellim|sagird|telebe|imtahan|universitet|ders", (
        "Tələbə anasına yazır: imtahandan kəsildim, atamı hazırla. Anası cavab yazır: atan hazırdır, sən özünü hazırla.",
        "Müəllim deyir: imtahanda heç kimin telefonunu görməyim! Şagird deyir: müəllim, biz də elə istəyirik ki, görməyəsiniz.")),
    (r"hekim|xeste|derman", (
        "Xəstə deyir: həkim, heç kim məni saya salmır. Həkim deyir: növbəti!",
        "Həkim deyir: sizə hər gün idman lazımdır. Xəstə deyir: baxıram da, həkim, hər axşam televizorda.")),
    (r"komputer|telefon|internet|parol|texnolog|robot|suni|intellekt", (
        "Parolumu dəyişib «səhvdir» qoydum. İndi unudanda kompüter özü deyir: parolunuz səhvdir.",
        "Nənə soruşur: bu internet haradadır? Nəvəsi deyir: hər yerdə. Nənə deyir: onda mətbəxdə niyə tutmur?",
        "Süni zəkaya deyirlər: bir az insan kimi ol. Cavab verir: yaxşı, sabahdan başlayaram.")),
    (r"futbol|idman|oyun", (
        "Azarkeş həkimə deyir: hər gecə yuxuma futbol girir. Həkim dərman verir: bu gecədən için. Azarkeş deyir: bu gecə olmaz, finaldır.",)),
    (r"pisik|it(i|ler)?\b|heyvan|baliq", (
        "Akvariumda iki balıq üzür. Biri soruşur: suyumuzu nə vaxt dəyişiblər? O biri deyir: hansı suyu?",
        "Pişiyə dedim ki, divanı cırma. Divana baxdı, mənə baxdı və kresloya keçdi.")),
    (r"aile|arvad|kisi|usaq|ata\b|ana\b", (
        "Arvad deyir: sən məni heç dinləmirsən! Əri deyir: bəli, çay olsa, içərəm.",
        "Uşaq soruşur: ata, dağları kim düzəldib? Ata deyir: anandan soruş, evdə hər şeyi o yığışdırır.")),
    (r"taksi|surucu|masin|yol|tixac", (
        "Taksi sürücüsündən soruşurlar: yol açıq olsa, neçə dəqiqəyə çatarıq? Sürücü deyir: bilmirəm, açıq yol hələ görməmişəm.",)),
    (r"pehriz|yemek|cay", (
        "Dostum pəhrizdədir. Bir həftəyə nə itirdiyini soruşdum. Dedi: yeddi gün.",)),
)
ANY = tuple(j for _, jokes in JOKES for j in jokes) + next(texts for mood, _, texts in ready.PHRASES if mood == "gulus")
NO_SUCH = ("Bu mövzuda zarafat bilmirəm, amma belə biri var. ", "O mövzuda ehtiyatım boşdur, əvəzinə bunu deyim. ")
JOKE = r"\b(?:zarafat|letife|anekdot)\w*"
SAY = r"(?:de|deyin|deyesen|deyersen|deye bilersen|danis|danisin|danisarsan|danisaq|soyle|soyleyin|et|edin|edek|ele|eyle|bilirsen|bilirsiniz|gelsin|isteyirem|esitmek isteyirem)"
ASKED = re.compile(rf"{JOKE}\b.*\b{SAY}$|\b{SAY} (?:\w+ ){{0,2}}{JOKE}$|\b(?:zarafatin|zarafatiniz|letifen|letifeniz) var$|\bgulmeli (?:\w+ )?(?:sey|nese|hadise|hekaye)\w* {SAY}$|\bgulmeli (?:de|danis)$|\b(?:meni|bizi) (?:\w+ )?(?:guldur|guldurun|eylendir|eylendirin)\b|^{JOKE}$")
NOT_ASKED = re.compile(r"\b(yaz\w*|tercume|ingilis\w*|rus\w*|turk\w*|nedir|ne demek|izah|menasi\w*|basa sal|yox|deyil|ciddi|internet\w*|google|axtar\w*|yadda|xatirlat|fayl\w*|agent\w*|tapsir\w*|haqqinda (melumat|danis))\b")
MORE = re.compile(r"^(?=.*\b(?:yene|daha|basqa\w*|birini|dene|davam)\b)(?:(?:yene|daha|bir|biri|birini|dene|basqa|basqasini|de|davam|et|danis|soyle|olsun|ha+(?:ha)*|ela|cox|yaxsi|idi|gulmeli|indi|mene|zehmet|olmasa)(?: |$))+$")
# After a joke the next one is often named only by its matter, and the hearing breaks the rest: «Biri nədir, bu dəfə proqramçılar haqqında olsun».
ABOUT = re.compile(rf"\b(?:haqqinda|barede|haqda|movzusunda)(?: (?:da|de|bir|biri|birini|dene|olsun|olar|{SAY}))*$|\bbu defe\b.*\b(?:olsun|{SAY})$")
OTHER = re.compile(r"\b(?:melumat|xeber|yaz\w*|tercume|fayl\w*|qovluq\w*|agent\w*|slayd\w*|karusel\w*|axtar\w*|internet\w*|izah|yox|ciddi|mektub\w*)\b")

# ---------- comfort ----------
# In danger it is not a talk about feelings. 112 is the emergency number of Azerbaijan.
LIFE = re.compile(r"\b(?:ozumu|ozunu|ozume|ozune) (?:oldur\w*|as(?:maq|acagam|iram)|qesd|xesaret|zerer ver\w*)|\bintihar (?:ed|et)\w*|\bintihar\w* (?:haqqinda )?dusun\w*|\bolmek ist[ei]y[ei]r\w*|(?:^|\b(?:men|artiq|daha|hec|cunki) )yasamaq iste(?:mirem|mir)\b|\byasamag(?:in|imin) (?:\w+ )?menasi (?:yox|qalma)\w*|\bcanima qesd\b")
DANGER = re.compile(r"\bnefes ala bilmir\w*|\bsinem\w* (?:\w+ )?(?:agriyir|sixilir|yanir)|\bhusumu itir\w*|\b(?:kimse|ogru\w*|yad adam|namelum adam) .*\b(?:girib|girir|sindirir|izleyir|hedeleyir)\b|\bmeni (?:\w+ )?(?:doyur|doyurler|izleyir\w*|hedeleyir\w*)\b|\b(?:ev|evim|evimiz|bina|binamiz|menzil|menzilim) (?:\w+ )?yanir\b|\bqaz iyi\b")
ABROAD = re.compile(r"\bkill (?:myself|himself|herself)|\bwant to die\b|\bend my life|\bsuicid(?:e|al)\b(?! (?:mean|def))|(?:kendimi|kendini) oldur\w*|\bintihar ed\w*|покончить с собой|убить себя|хочу умереть|не хочу (?:больше )?жить|\b(?:mich|sich) umbringen|\bnicht mehr leben|\bme suicider|\bme tuer|\benvie de mourir|\bme quiero morir|\bquiero morir|\bmatarme\b|\bsuicidarme\b")
LIFE_SAY = ("Bunu dediyiniz üçün sağ olun, sözünüzü çox ciddi qəbul edirəm.", "Çox ağır bir şey dediniz və bunu zarafat saymıram.", "Yaxşı ki, bunu içinizdə saxlamadınız. Bu çox ciddidir.")
LIFE_DO = ("Belə anda heç kim tək qalmamalıdır: elə indi etibar etdiyiniz bir adama zəng edin, o, yanınıza gəlsin. Özünə zərər vermək təhlükəsi varsa, dərhal 112-yə zəng edin. Mən buradayam, istəsəniz, nə baş verdiyini yazın.",)
DANGER_SAY = ("Bu ciddi ola bilər, gözləməyin: indi 112-yə zəng edin.", "Əvvəlcə təhlükəsizliyiniz: dərhal 112-yə zəng edin.")
DANGER_DO = ("Harada olduğunuzu və nə baş verdiyini qısa deyin. Yaxınlıqda kimsə varsa, onu da çağırın.",)

FEAR, HARD = r"qorx\w*", r"(?:alinmir|alinmadi|bacarmiram|bezmisem|bezdim|usandim)"
# When it fits, how to begin, what may help. The first that fits is taken; "" at the end is any trouble.
TROUBLES = (
    ("loss", r"rehmete get\w*|vefat e\w*|(?:atam|anam|nenem|babam|qardas|baci|dost|xalam|emim|dayim|bibim|ovlad|oglum|qizim|heyat yoldas|pisiy|itim)\w* (?:\w+ )?itir\w*",
     ("Başınız sağ olsun. Bu ağrını sözlə yüngülləşdirmək olmur, amma yanınızdayam.", "Çox üzüldüm, başınız sağ olsun.", "Başınız sağ olsun. Belə itki çox ağırdır."),
     ("Güclü görünməyə məcbur deyilsiniz, ağlamaq da olar.", "İstəsəniz, onun haqqında danışın, dinləyirəm.", "Bu günlər tək qalmayın, yaxınlarınız yanınızda olsun.")),
    ("failed", r"kesildim|uduzdum|uduzmusam|qebul olunmadim|alinmadi",
     ("Heyif, bilirəm ki, başqa nəticə gözləyirdiniz.", "Eh, bu ağır gəlir, başa düşürəm.", "Heyif, amma bir uğursuzluq sizin kim olduğunuzu demir."),
     ("Bu gün üzülmək olar, sabah isə baxarıq, nə çatmayıb.", "Sakitləşəndən sonra ən zəif bir yeri tapaq və oradan başlayaq.", "Növbəti dəfəyə sıfırdan getmirsiniz, artıq təcrübəniz var. Harada ilişdiniz?")),
    ("exam", r"imtahan\w*|sinaq\w*|sessiya\w*|kollokvium\w*",
     ("İmtahandan əvvəl qorxmaq çox adama tanışdır, bu, hazır olmadığınız demək deyil.", "Başa düşürəm, imtahan adamı gərginləşdirir. Tək deyilsiniz.", "Bu həyəcan ona görədir ki, nəticə sizin üçün vacibdir.", "Dərindən nəfəs alın, bunu birlikdə yola verərik."),
     ("Gəlin hər şeyi yox, ən vacib üç mövzunu seçək. Hansı sizi ən çox narahat edir?", "Bildiklərinizi qısa təkrarlayın, gecəni isə yatın: yorğun baş bildiyini də unudur.", "İmtahanda asan sualdan başlayın, ilk düz cavab həyəcanı azaldır.", "İstəsəniz, sizə bir neçə sual verim, məşq edək. Hansı fəndir?")),
    ("interview", r"musahibe\w*|cixis\w*|teqdimat\w*|sehne\w*",
     ("Həyəcanlanmağınız tam normaldır: bu iş sizin üçün vacibdir.", "Bu həyəcanı çox adam yaşayır, üstəlik kənardan o qədər də görünmür.", "Dərindən nəfəs alın, bunu bacaracaqsınız."),
     ("İlk iki cümlənizi ucadan bir neçə dəfə deyin: başlanğıc rahat gedəndə qalanı da gəlir.", "Gəlin məşq edək: mən sual verim, siz cavab verin.", "Tələsməyin, sualdan sonra bir neçə saniyə düşünmək ayıb deyil.")),
    ("work", r"(?:isimi|isi) itir\w*|isden (?:cixar|qov)\w*|issiz\w*",
     ("Bu qorxu çox ağırdır, çünki söhbət təkcə işdən yox, rahatlığınızdan gedir.", "Başa düşürəm, qeyri-müəyyənlik adamı yorur.", "Belə vaxt narahat olmağınız təbiidir."),
     ("Gəlin əlimizdə olandan başlayaq: CV-nizi yeniləyək ki, ehtiyat yolunuz olsun.", "Bunu düşündürən konkret bir şey olub, yoxsa ümumi narahatlıqdır?", "Ən pis hal üçün kiçik bir plan yazaq: plan olanda qorxu kiçilir.")),
    ("breakup", r"(?:sevgilim|nisanlim|erim|arvadim|heyat yoldasim)\w* (?:\w+ )?(?:ayril\w*|bosan\w*|terk et\w*|getdi)|ayrildiq|bosandiq|bosaniram",
     ("Çox ağır gəlir, bilirəm. Yaxşı ki, yazdınız.", "Ayrılıq adamın bütün gününü dəyişir, başa düşürəm.", "Üzüldüm. Belə vaxt ürək ağrıyır, bunu tələsdirmək olmur."),
     ("Danışmaq istəyirsiniz? İstədiyiniz yerdən başlayın.", "Bu axşam tək qalmayın, yaxın bir dostunuza zəng edin.", "Bu gün böyük qərar verməyin, əvvəl bir az sakitləşin. Nə oldu?")),
    ("quarrel", r"dalas(?:dim|diq|misam|misiq)\w*|kus(?:musem|musuk|duk|dum)|(?:mene|ustume) (?:\w+ )?(?:qisqir|bagir)\w*|sozumuz cep\w*",
     ("Belə söhbətdən sonra adamın içi dolu qalır.", "Xoşagəlməz olub, başa düşürəm.", "Bu, adama toxunur, bilirəm."),
     ("İndi cavab yazmağa tələsməyin, əvvəl bir az sakitləşin. Nədən başladı?", "Sakitləşəndən sonra qısa deyin: «Bu mənə toxundu». Bu, mübahisəni böyütmür.", "Danışın görək, sizə ən çox hansı söz toxundu?")),
    ("doctor", r"(?:hekim|dis|iyne|emeliyyat|xestexana|analiz|qan ver)\w*",
     ("Həkimdən əvvəl çox adam gərginləşir, tək deyilsiniz.", "Başa düşürəm, bunu gözləmək özündən də çətin olur.", "Dərindən nəfəs alın, bunu addım-addım keçərik."),
     ("Həkimə elə əvvəldən deyin ki, qorxursunuz: o, tələsmədən izah edər.", "Suallarınızı bir kağıza yazın və özünüzlə aparın.", "Yanınıza bir yaxın adam götürün, gözləmək asan olur.")),
    ("flight", r"(?:ucaq|ucus|ucacam|ucacagam)\w*",
     ("Uçuş qorxusu çox adamda var, bunda ayıb yoxdur.", "Başa düşürəm, orada idarə başqasının əlindədir, ona görə gərgin olur."),
     ("Uçaq ən təhlükəsiz nəqliyyat növlərindən biridir, silkələnmə isə adi haldır. Qanada yaxın yer seçin, orada az hiss olunur.", "Yanınıza musiqi və film götürün, qalxanda yavaş-yavaş nəfəs alın.", "Oturanda bələdçiyə deyin ki, qorxursunuz: sizə göz-qulaq olacaqlar.")),
    ("driving", r"(?:masin|avtomobil|sukan|suruculuk)\w*",
     ("Sükan arxasında ehtiyatlı olmaq pis şey deyil.", "Başlayanda bu qorxu çox adamda olur."),
     ("Boş küçədə, gündüz vaxtı, yanınızda təcrübəli bir adamla başlayın.", "Əvvəl qısa və tanış yolu seçin, hər gün bir az uzadın.", "Sizi ən çox nə narahat edir: başqa maşınlar, parklama, yoxsa sürət?")),
    ("animal", r"(?:it|itler|pisik|pisikler|ilan|ilanlar|horumcek|sican|ari|arilar)(?:den|dan|lerden|lardan|in|ler|lar)?(?= )",
     ("Bu qorxu çox adama tanışdır.", "Başa düşürəm, bunda utanılası heç nə yoxdur."),
     ("Rastlaşanda qaçmayın, sakit dayanın və yavaş-yavaş uzaqlaşın.", "Bunun səbəbi var, yoxsa uşaqlıqdan belədir?", "Bu qorxu azalır: əvvəl şəkillərinə baxın, sonra uzaqdan özünə.")),
    ("night", rf"(?:qaranliq|gece|evde tek|tek\w* evde|tek qal)\w*(?=.*{FEAR})|{FEAR}.*(?:qaranliq|gece|tek)\w*",
     ("Buradayam, gəlin bir az söhbət edək.", "Gecə hər səs olduğundan böyük görünür, bu, çox adamda olur.", "Bundan utanmayın, qaranlıqda çox adam narahat olur."),
     ("Bir işıq yandırın, qapının bağlı olduğuna bir dəfə baxın və rahat oturun.", "Sakit bir musiqi qoyun və yavaş-yavaş nəfəs alın.", "İstəsəniz, yaxın bir adama zəng edin, tanış səs çox kömək edir.", "Fikrinizi yayındıraq: istəyirsiniz, sizə bir zarafat deyim?")),
    ("self", r"ozume (?:\w+ )?(?:inanmiram|guvenmirem|inamim)\w*|bacarmiram|bacarmayacag\w*",
     ("Belə düşündüyünüz günlər olur, amma bu, həqiqətin hamısı deyil.", "Özünüzə qarşı bir az sərtsiniz.", "Başa düşürəm, bu hiss adamın əl-qolunu bağlayır."),
     ("Mənə bu yaxınlarda alınan bir işinizi deyin, balaca da olsa.", "Gəlin elə kiçik bir addım seçək ki, bu gün mütləq alınsın.", "Dostunuz belə desəydi, ona nə deyərdiniz? Özünüzə də onu deyin.")),
    ("stuck", rf"hec ne {HARD}|{HARD}|hec neye hevesim\w*",
     ("Çox yığılıb, hiss olunur. Belə vaxt hər şey ağır görünür.", "Başa düşürəm, çalışıb nəticə görməmək adamı bezdirir.", "Eh, belə günlər adamı yorur."),
     ("Gəlin hamısını yox, birini götürək: indi ən çox nə mane olur?", "On dəqiqə hər şeyi kənara qoyun, sonra ən kiçik işdən başlayaq.", "Nədə ilişdiyinizi yazın, birlikdə hissə-hissə baxaq.")),
    ("stress", r"stres\w*|gerginem|panika\w*|catdira bilmirem|esebiyem",
     ("Üstünüzə çox şey yığılıb, bunu hiss etmək təbiidir.", "Başa düşürəm, belə vaxt baş dayanmır.", "Bir anlıq dayanaq, tələsmirik."),
     ("Yavaş nəfəs alın, sonra mənə bir şeyi deyin: indi sizi ən çox nə sıxır?", "Başınızdakı bütün işləri bura yazın, birlikdə baxaq, hansı gözləyə bilər.", "Beş dəqiqə ekrandan uzaqlaşın, su için. Qayıdanda birinci işi birlikdə seçək.")),
    ("tired", r"yorulmusam|yoruldum|yorgunam", ("Çox çalışmısınız, yorulmaq haqqınızdır.", "Eh, ağır gün olub.", "Bu gün əlinizdən gələni etmisiniz."),
     ("Bir çay süzün və bir az heç nə etməyin.", "Gözləyə bilən işləri sabaha saxlayın.", "Bu axşam tez yatın, qalanına sabah baxarıq.")),
    ("ill", r"xesteyem|xestelenmisem|qizdirmam\w*", ("Keçmiş olsun, sizdən nigaran qaldım.", "Tez sağalın! İşlər gözləyər.", "Eh, keçmiş olsun."),
     ("Bol su için və uzanın. Pisləşsəniz, həkimə getməyi gecikdirməyin.", "Bu gün özünüzü yormayın, halınız ağırlaşsa, həkimə yazılın.")),
    ("alone", r"darixiram|tekem|yalnizam|hec kimim yox\w*", ("Yaxşı ki, yazdınız. Mən buradayam.", "Darıxmaq çətindir, başa düşürəm.", "Gəlin bir az söhbət edək."),
     ("Çoxdan danışmadığınız bir adama qısa salam yazın, o da sevinəcək.", "Danışın görək, gününüz necə keçdi?", "Bir az hava alın, qayıdanda danışarıq, mən buradayam.")),
    ("sad", r"aglayiram|ureyim\w* sixilir|qemginem|kederliyem|kefim (?:hec )?yox\w*|pisem|halim pis\w*", ("Belə günlər olur, bunu gizlətməyə ehtiyac yoxdur.", "Ağırdır, başa düşürəm. Buradayam.", "Bunu dediyiniz yaxşı oldu, içinizdə saxlamayın."),
     ("Nə baş verib? İstədiyiniz yerdən başlayın.", "Danışmaq istəsəniz, dinləyirəm, istəməsəniz, sadəcə söhbət edək.", "Bir az gəzin, ya da sevdiyiniz mahnını qoyun. Sonra danışarıq.")),
    ("named", None, ("Başa düşürəm, bu, adamı rahat buraxmır.", "Buradayam, tələsmirik.", "Yaxşı ki, dediniz, bunu tək daşımayın.", "Bir anlıq dayanaq, yavaş nəfəs alın."),  # a trouble the person has named, but that is not in this list
     ("Bu çoxdandır belədir, yoxsa bu yaxınlarda başlayıb?", "Bunun ən çətin yeri nədir? Oradan başlayaq.", "Gəlin iki yerə bölək: nə sizdən asılıdır, nə yox. Birincidən nə var?", "Belə vaxt indiyə qədər sizə ən çox nə kömək edib?")),
    ("worry", r"narahat\w*|heyecan\w*", ("Başa düşürəm, belə vaxt adamın fikri dayanmır.", "Buradayam, gəlin bunu birlikdə açaq.", "Bir anlıq dayanaq, yavaş nəfəs alın."),
     ("Sizi nə narahat edir? Bir cümlə ilə deyin.", "Bu artıq baş verib, yoxsa baş verə bilər? Oradan başlayaq.", "Fikrinizdə nə varsa, yazın, birlikdə baxaq, hansına əlimiz çatır.")),
    ("fear", "", ("Sakit olun, buradayam.", "Qorxmaq ayıb deyil, hamı qorxur.", "Başa düşürəm, bu hiss xoş deyil.", "Dərindən nəfəs alın, tələsmirik."),
     ("Sizi nə qorxudur? Adını qoyanda qorxu bir az kiçilir.", "Danışın, nə baş verib? Addım-addım baxaq.", "Bu indi baş verir, yoxsa ola biləcək bir şeydir?")),
)
EMPTY = re.compile(r"\b(?:men|cox|indi|bu|gun|yaman|ele|lap|hec|bir|az|birinci|defe|yene|ve|amma|axi|da|de|ki|ya|oldum|sabah|qorx\w*|narahatam|narahat oluram|heyecanlaniram|heyecanliyam|ne edim|ne eleyim|neyleyim|salam|identity)\b")
WORK = re.compile(r"\b(?:nece|niye|hansi|kim|xatirlat|yadda|ac|axtar|tap|izah|komek)\b")

ANSWER = " İstifadəçi sual da verib: ona birbaşa, konkret və qısa cavab ver, iki işlək məsləhət de, «siz» de. Özündən danışma, sualı sualla qaytarma."

# ---------- how are you ----------
WELL = ("Yaxşıyam, sağ olun!", "Sağ olun, hər şey qaydasındadır.", "Əla, sizinlə söhbət edirəm!", "Yaxşıyam, sağ olun ki, soruşdunuz.", "Pis deyiləm, işlər yolundadır.")
AND_YOU = ("Bəs siz necəsiniz?", "Siz necəsiniz?", "Sizin gününüz necə keçir?", "Sizdə nə var, nə yox?")
GOOD = ("Nə yaxşı! Mən də yaxşıyam, sağ olun.", "Buna sevindim! Məndə də hər şey qaydasındadır.", "Əla! Mən də yaxşıyam.")
HOW = re.compile(r"^(?:(?:salam\w*|selam|hey|sabahiniz xeyir|axsaminiz xeyir|identity|dost|dostum|qardas|bes|sen|siz|ne var ne yox|bu gun|ozun|isler|keyfin|kefin|necesen|necesiniz|necedir|necedi|ne tehersen|ne tehersiz|nedi|yaxsisan|yaxsisiniz)(?: |$))+$")
HOW_WORD = re.compile(r"necesen|necesiniz|ne var ne yox|ne tehersen|(?:keyfin|kefin|isler) neced|yaxsisan|yaxsisiniz")
THANKS = ("Dəyməz!", "Buyurun, nə vaxt lazım olsa, yazın.", "Kömək edə bildimsə, nə yaxşı.", "Siz sağ olun!", "Xoşdur, buradayam.")
NIGHT = ("Gecəniz xeyrə, yaxşı yatın!", "Gecəniz xeyrə! Sabah davam edərik.", "Yaxşı dincəlin, gecəniz xeyrə!")
BYE = ("Hələlik, sağ olun!", "Görüşənədək! Lazım olsam, buradayam.", "Sağ olun, sonra danışarıq.")
THANK = re.compile(r"^(?=.*\b(?:sag ol|sag olun|sagol|sagolun|tesekkur|minnetdaram))(?:(?:yaxsi|ok|oldu|ela|cox|sag|ol|olun|sagol|sagolun|tesekkur|tesekkurler|edirem|minnetdaram|size|sene|komek|etdin|etdiniz|identity|dost|dostum|qardas)(?: |$))+$")
LEAVE = re.compile(r"^(?:(?:yaxsi|ok|oldu|sag ol|sag olun|sagol|identity|dostum|helelik|gorusenedek|gorusenecen|gorusuruk|sagollasaq|men getdim|sabaha qeder)(?: |$))+$")
ME_TOO = re.compile(r"^(?:cox )?(?:men )?(?:de )?(?:cox )?(?:yaxsiyam|elayam|pis deyilem)(?: (?:sag ol|sag olun|cox sag ol))?(?: (?:bes|sen|siz|ozun|necesen|necesiniz))+$")


def bare(said):
    return " ".join(re.sub(r"[^\w\s]", " ", said).split())


JOKE_ABROAD = re.compile(r"\b(?:tell|know|another|one more|got|make|give)\b.*\bjokes?\b|\bmake me laugh\b|\b(?:fikra|saka|espri)\w* (?:anlat|yap|soyle|biliyor|patlat)\w*|расскажи\w*.*(?:анекдот|шутк)|анекдот|пошути|рассмеши|\bwitz\b.*|\bblague\b.*|\bchiste\b.*")


def wants_joke(said, after=False):
    """`after`: the last answer was a joke, so «birini də de» means one more."""
    said = "" if re.search(r"[\"«“]", said) else bare(said)
    if not said or len(said.split()) > 12:
        return False
    if after and ABOUT.search(said) and not OTHER.search(said):
        return True
    if NOT_ASKED.search(said):
        return False
    return bool(ASKED.search(said) or JOKE_ABROAD.search(said) or after and MORE.match(said))


def trouble(said):
    """The kind of trouble, and whether it is all: a question in it is answered by the model."""
    said = bare(said)
    kind, when = next((k, w) for k, w, *_ in TROUBLES if w is not None and re.search(rf"\b(?:{w})" if w else "", said))
    left = EMPTY.sub(" ", re.sub(rf"\b(?:{when})", " ", said) if when else said).split()
    asks = WORK.search(re.sub(r"\bnece (?:hazirlas\w*|sakitles\w*)" if kind in ("exam", "interview", "stress", "worry") else r"\bnece(?:sen|siniz)\b", "", said))
    return "named" if left and kind in ("fear", "worry", "stress") else kind, not asks


class Warm:
    def __init__(self):
        self.told = []  # the newest last, while AETHER runs

    def pick(self, texts):
        """One that was not said lately; when all were, the one said longest ago."""
        fresh = [t for t in texts if t not in self.told]
        got = random.choice(fresh) if fresh else min(texts, key=self.told.index)
        self.told = [t for t in self.told if t != got] + [got]
        return got

    def joke(self, said):
        """What to say before it, the joke, and whether it is about what was asked for."""
        said = bare(said)
        about = re.search(r"(?:^|\b(?:bir|mene|bize) )(.*?) (?:haqqinda|barede|haqda|ile bagli|movzusunda)\b", said)
        topic = about[1] if about else re.sub(JOKE, " ", said)
        for when, jokes in JOKES:
            if re.search(rf"\b(?:{when})", topic):
                return "", self.pick(jokes), True
        return self.pick(NO_SUCH) if about and about[1] else "", self.pick(ANY), False

    def alarm(self, said):
        """The answer when somebody may be in danger, or nothing."""
        said = "" if re.search(r"[\"«“]|\bnedir\b|\bne demek|tercume|\byaz\w*\b|\bfilm\w*|\bkitab\w*|\boyun\w*", said) else bare(said)
        if len(said.split()) > 40:
            return ""
        if LIFE.search(said) or ABROAD.search(said):
            return f"{self.pick(LIFE_SAY)} {self.pick(LIFE_DO)}"
        return f"{self.pick(DANGER_SAY)} {self.pick(DANGER_DO)}" if DANGER.search(said) else ""

    def begin(self, kind):
        return self.pick(next(row[2] for row in TROUBLES if row[0] == kind))

    def help(self, kind):
        return self.pick(next(row[3] for row in TROUBLES if row[0] == kind))

    def how(self, said):
        """The answer to «necəsən?», «yaxşıyam, sən?», thanks and goodbye, or nothing."""
        said = bare(said)
        if re.match(r"^(?:(?:yaxsi|ok|oldu|sag ol|sag olun|sagol|identity) )*(?:gecen|geceniz|geceler) xey?re?(?:re|ye)?\w*$", said):
            return self.pick(NIGHT)
        if THANK.match(said):
            return self.pick(THANKS)
        if LEAVE.match(said) and re.search(r"helelik|gorus|sagollas|getdim|sabaha", said):
            return self.pick(BYE)
        if ME_TOO.match(said):
            return self.pick(GOOD)
        if not (HOW.match(said) and HOW_WORD.search(said)):
            return ""
        return ("Salam! " if re.search(r"\bs[ae]lam", said) else "") + f"{self.pick(WELL)} {self.pick(AND_YOU)}"
