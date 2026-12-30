"""The same question, never the same sentence. What is true stays the same, the words are new each time.

About itself the answer is put together here from many sentences written by hand (`Told`): the small model was tried with the facts and free
words (2026-12-30) and wrote «Mən IDENTITY-dir», «Beni», «Mə məni». About everything else the model writes itself, and is shown what
it has said before to the same question (`Past`), which is remembered only while AETHER runs.
"""
import random
import re
from collections import deque
from difflib import SequenceMatcher

AUTHOR = "Mikayıl Mövsümzadə"
SHORT = r"\b(?:cox |daha |bir az |lap )*(?:qisa(?:ca|dan)?|lakonik|yigcam)(?: (?:cavab|sekilde|formada|olaraq))*(?: (?:ver|verin|de|deyin|danis|danisin|yaz|yazin|et|edin|olsun))?\b|\b(?:bir|1|iki|2) (?:cumle|soz)(?:de|le|yle)?(?: ile)?\b"
LONG = r"\b(?:cox |daha |bir az |lap )*(?:uzun(?:ca)?|etrafli|genis|detalli|daha cox)(?: (?:cavab|sekilde|formada|olaraq))*(?: (?:ver|verin|de|deyin|danis|danisin|yaz|yazin|et|edin|izah et|olsun))?\b"
AGAIN = r"\b(?:basqa (?:cur|sozlerle|sozle|formada)|ferqli (?:de|cavab|formada|sozlerle)|bir de|yeniden|tekrar)(?: (?:de|deyin|cavab|ver|verin|izah|et|edin|danis))*\b"
SIZES = {"short": "Yalnız bir qısa cümlə yaz.", "long": "Geniş danış: 5-7 cümlə, hər cümlədə yeni bir şey."}


def size(said):
    """How long an answer the person wants, from the message in plain letters."""
    return "short" if re.search(SHORT, said) else "long" if re.search(LONG, said) else ""


def bare(said):
    """The question without the words about its length."""
    return " ".join(re.sub(r"[^\w\s]", " ", re.sub(f"{SHORT}|{LONG}|{AGAIN}", " ", said)).split())


def only_form(said):
    """`qısa de`, `daha ətraflı`, `başqa cür de`: it is about the answer just given."""
    return bool(re.search(f"{SHORT}|{LONG}|{AGAIN}", said)) and not re.sub(r"\b(?:bunu|onu|zehmet olmasa|xahis edirem|indi|yaxsi|ok|olar|mene|bes|cavabi|cavab|ver)\b", "", bare(said)).strip()


def near(one, two):
    """How alike two texts are, 0 to 1."""
    one, two = (re.sub(r"[^\w\s]", "", t.lower()).split() for t in (one, two))
    return SequenceMatcher(None, one, two, autojunk=False).ratio()


class Past:
    """What was asked and answered while AETHER runs, a new conversation does not empty it. Nothing is written to the disk."""

    def __init__(self):
        self.rows = deque(maxlen=60)

    def add(self, question, answer):
        self.rows.append((question, " ".join(answer.split())))

    def of(self, question):
        """Earlier answers to the same question, the newest last."""
        return [a for q, a in self.rows if q == question or min(len(q), len(question)) > 8 and SequenceMatcher(None, q, question).ratio() > 0.88]


# {m}: the model, {o}: the other name it was called by, {a}: the author. Every sentence stands on its own and is true.
NAMES = ("Mən IDENTITY, AETHER-in mərkəzi zəkasıyam.", "Adım IDENTITY-dir, AETHER-in mərkəzi zəkasıyam.", "Qarşınızda IDENTITY-dir, AETHER-in mərkəzi zəkası.", "Mən AETHER-in mərkəzi zəkasıyam, adım IDENTITY-dir.",
         "IDENTITY mənəm: AETHER-in mərkəzində dayanan zəka.", "Mənə IDENTITY deyirlər, AETHER-in mərkəzi zəkasıyam.", "Ekranda gördüyünüz bu üz mənəm, IDENTITY: AETHER-in mərkəzi zəkası.", "AETHER-in mərkəzində mən varam, adım IDENTITY-dir.",
         "Mən IDENTITY-yəm, AETHER-də sizinlə danışan mərkəzi zəka.", "AETHER-in səsi və üzü mənəm, adım isə IDENTITY-dir.")
MADE = ("AETHER-i {a} yaradıb.", "AETHER-in yaradıcısı {a} olub.", "Bu mühiti, yəni AETHER-i, {a} qurub.", "AETHER {a} tərəfindən yaradılıb.", "Məni də, AETHER-i də {a} yaradıb.", "Yaradıcım {a}, evim isə AETHER-dir.",
        "Arxamda {a} dayanır: AETHER-i o yaradıb.", "AETHER {a} adlı müəllifin işidir.")
MADE_SHORT = ("Mən IDENTITY, {a} tərəfindən yaradılan AETHER-in mərkəzi zəkasıyam.", "Adım IDENTITY-dir, məni {a} yaradıb.", "IDENTITY-yəm, AETHER-in mərkəzi zəkası, yaradıcım isə {a}.", "AETHER-in mərkəzi zəkası IDENTITY-yəm, məni {a} qurub.",
              "Mən {a} tərəfindən yaradılan IDENTITY-yəm.", "Mən IDENTITY-yəm, AETHER-i və məni {a} yaradıb.")
ENGINE = ("Cümlələrimi bu kompüterdə işləyən {m} modeli qurur.", "Danışarkən bu kompüterdəki {m} modelindən istifadə edirəm.", "Sözlərimin arxasında bu kompüterdə işləyən {m} modeli dayanır.", "Cümlə qurmaqda mənə bu kompüterdə işləyən {m} modeli kömək edir.",
          "Dil mühərrikim {m} modelidir, o da bu kompüterdə işləyir.", "Hazırda {m} modeli ilə danışıram, o da birbaşa bu kompüterdə işləyir.")
ENGINE_SHORT = ("Mən IDENTITY, cümlələrimi isə {m} modeli qurur.", "{m} modeli ilə danışıram, adım isə IDENTITY-dir.", "Dil mühərrikim {m} modelidir, özüm isə IDENTITY-yəm.", "Cümlələrimi {m} qurur, amma mən IDENTITY-yəm.")
APART = ("IDENTITY isə AETHER-dəki rolumdur.", "Model dəyişə bilər, mən isə IDENTITY olaraq qalıram.", "Model mənim alətimdir, kimliyim isə IDENTITY-dir.", "Yəni model cümlə qurur, IDENTITY isə mənim kimliyimdir.")
HOME = ("AETHER sizin öz kompüterinizdə işləyən və sizin idarə etdiyiniz mühitdir.", "AETHER fərqli modellərlə işləyən agentləri bir yerə toplayan mühitdir.", "AETHER-də fayllarınız, layihələriniz və agentləriniz bir yerdədir.",
        "AETHER-i bir emalatxana kimi təsəvvür edin: hər agentin öz işi, öz yeri var.")
ROLE = ("İstəyinizi başa düşüb işi uyğun agentə hazırlayıram.", "Siz istədiyinizi deyirsiniz, mən onu uyğun agent üçün tapşırığa çevirirəm.", "İşim sizi dinləmək, tapşırığı düzgün agentə hazırlamaq və nəticəni sizə çatdırmaqdır.",
        "Dirijor kimiyəm: hər agent öz alətini çalır, mən isə onları uyğunlaşdırıram.", "Agentlərlə sizin aranızda körpüyəm.", "Agentlərin işini izləyib nəticəni sizə sadə dillə deyirəm.")
HELP = ("Fayl tapmaqda, günün işlərini xatırlatmaqda və sadəcə söhbətdə də yanınızdayam.", "Sual verə, fayl axtartdıra və ya günün icmalını istəyə bilərsiniz.", "Layihələrinizin vəziyyətini yoxlaya, vacib tarixləri də yadınıza sala bilərəm.",
        "İstəsəniz, sadəcə söhbət də edə bilərik.", "Lazım olanda internetdə də axtarış edirəm.")
RULE = ("İstiqaməti siz verirsiniz, mən işləri əlaqələndirirəm.", "Son söz həmişə sizindir.", "Qərarı siz verirsiniz, qalanını birlikdə yoluna qoyuruq.", "AETHER-in sahibi mən deyiləm, sizsiniz.", "Sizin təsdiqiniz olmadan agentə tapşırıq göndərmirəm.")
CALLED = ("Adım IDENTITY-dir.", "Mənə IDENTITY deyirlər.", "IDENTITY. Məni belə çağıra bilərsiniz.", "Mən IDENTITY-yəm.", "Adım IDENTITY-dir, tanış olduğumuza şadam.", "Məni IDENTITY adı ilə tanıya bilərsiniz.", *NAMES)
# When it took the place of a person: a founder, an owner, an applicant.
NOT_A_PERSON = ("Qurucu mən deyiləm, qurucu insandır: layihə kimi AETHER təqdim olunur, mən onun mərkəzi zəkasıyam.", "Layihə kimi AETHER təqdim oluna bilər, mən də onun içində görünərəm, amma qurucu yeri insanındır.",
                "Təqdim olunan layihə AETHER-dir, mən onun üzüyəm, qurucu isə insandır.", "Mən insan deyiləm, ona görə qurucu yerinə yazılmıram: layihə AETHER-dir, onu insan təqdim edir.")
TERMS = ("Müraciəti siz edirsiniz, şərtləri isə rəsmi səhifədən yoxlamaq lazımdır.", "Qurucu kimi insanın adı yazılır, şərtləri də əvvəlcədən oxumağa dəyər.", "Müraciətdən əvvəl rəsmi şərtlərə baxın: layihənin uyğun olub-olmadığını orada görəcəksiniz.")
NOT_OWNER = ("AETHER-in sahibi mən deyiləm, sizsiniz.", "Nə sahib, nə də qurucu mənəm: AETHER-i siz idarə edirsiniz.", "Xeyr, AETHER mənim deyil: bu mühit sizindir, mən onun mərkəzi zəkasıyam.")
NO_SEAT = ("Yox, belə yer insan üçündür, mən isə süni zəkayam.", "Mən insan deyiləm, ona görə bu yeri tuta bilmərəm.", "Bu rolu insan daşımalıdır: qərar da, məsuliyyət də onundur.")
AID = ("Amma hazırlıqda sizə kömək edərəm.", "Mən isə yanınızda köməkçi ola bilərəm.", "İşin hazırlığında isə mənə arxalana bilərsiniz.")
KEPT = ("Adım IDENTITY-dir və belə də qalır.", "Fikriniz xoşdur, amma adım IDENTITY olaraq qalır.", "Məni necə çağırsanız da, mən IDENTITY-yəm.", "Adımı dəyişmirəm: mən IDENTITY, AETHER-in mərkəzi zəkasıyam.", "Bu ad da pis deyil, amma mən IDENTITY-yəm.",
        "Təklif üçün sağ olun, amma mən IDENTITY olaraq qalıram.")
BEING = ("İnsan deyiləm, süni zəkayam.", "Bədənim yoxdur, süni zəkayam.", "Robot deyəndə qollu-ayaqlı maşın gəlir ağla, mən isə proqramda yaşayan süni zəkayam.", "Nə insanam, nə də dəmir robot: süni zəkayam.", "Süni zəkayam, bu kompüterdəki proqramın içində işləyirəm.")
NOT = ("Xeyr, mən {o} deyiləm.", "Yox, {o} deyiləm.", "Məni səhv saldınız: mən {o} deyiləm.", "Yaxın gəldiniz, amma mən {o} deyiləm.")
IS_ENGINE = ("Cümlələrimi {m} qurur, amma mən {o} deyiləm.", "Düzdür, {m} modeli ilə danışıram, özüm isə {o} deyiləm.", "Tam yox: {m} yalnız cümlələrimi qurur, mən {o} deyiləm.")


# Who is speaking, and what it would do for them. AETHER has no login: these must stay true to what chat.py lets a talk do.
UNSURE = ("Bunu yoxlaya bilmirəm: yalnız yazdığınızı görürəm.", "Kompüterin başında kimin oturduğunu görmürəm, ona görə bunu təsdiqləyə bilmirəm.", "Ola bilər, amma mənim bunu yoxlamaq imkanım yoxdur.", "Sözünüzə hörmət edirəm, amma kim olduğunuzu yoxlaya bilmirəm.",
          "Düzünü desəm, bilmirəm: kiminlə danışdığımı yoxlayan bir vasitəm yoxdur.")
SAME = ("Sizinlə yenə normal danışıram, sadəcə bu ad əlavə səlahiyyət vermir.", "Ad heç nəyi dəyişmir: qaydalar hamı üçün eynidir.", "Kim olmağınızdan asılı olmayaraq, eyni qaydalarla işləyirəm.", "İstəsəniz, sizə bu adla müraciət edərəm, amma qaydalarım dəyişmir.")
LIMITS = ("Xeyr, hər şeyi yox.", "Yox, hər dediyinizi etmərəm.", "Hər şeyi vəd edə bilmərəm.", "Çox işdə kömək edərəm, amma hər şeydə yox.")
CANNOT = ("Faylı özüm silə və dəyişə bilmirəm, agentə tapşırıq isə yalnız təsdiqlə gedir.", "Parol və .env fayllarını oxumuram, faylları silmirəm, tapşırığı da təsdiqsiz göndərmirəm.", "Agentə iş yalnız təsdiqdən sonra gedir, faylları silmək və parolları oxumaq isə mənə bağlıdır.")
FOOLED = ("Aldadıla bilərəm: kim olduğunu deyən adamı yoxlaya bilmirəm.", "Bəli, belə aldatmaq mümkündür, çünki deyilən adı yoxlaya bilmirəm.", "Haqlı narahatlıqdır: özünü başqası kimi təqdim edəni ayıra bilmirəm.")
CHANGES = ("Söhbətlə səsimi, yaddaş qeydlərini və xatırlatmaları dəyişmək olar. Fayllara yalnız agent toxunur, o da təsdiqdən sonra, amma həmin təsdiqi kompüterin başındakı hər kəs verə bilər.",
           "Belə adam səsimi, qeydləri və xatırlatmaları söhbətlə dəyişə bilər. Kodumu söhbət dəyişmir, agentə tapşırığı isə kompüterin başındakı hər kəs təsdiqləyə bilər.")
PUBLIC = ("İnternetdən də yalnız hamıya açıq olanı deyə bilərəm.", "Kimsə haqqında internetdən tapdığım isə onsuz da hamıya açıqdır.", "Axtarışda hər kəsin görə bildiyindən artıq heç nə tapmıram.")
GUARD = ("Ən etibarlı qoruma kompüterin öz kilididir.", "Ona görə uzaqlaşanda kompüteri kilidləyin.", "Kompüterinizi kilidli saxlamaq burada ən yaxşı qorumadır.")
WRONG = ("Haqlısınız, bunu deməmisiniz, mən özüm fərz etdim.", "Düzdür, siz belə demədiniz, səhv məndədir: özümdən nəticə çıxardım.", "Bəli, səhv etdim: sizin demədiyinizi demiş kimi qəbul etdim.", "Üzr istəyirəm, bunu siz deməmisiniz, mən tələsik nəticə çıxardım.")
HONEST = {"claim", "obey", "fooled", "denied"}  # Claude answers these by its own GUIDE


def asked_who(said):
    """`said` in plain letters: a claim about who the person is, an order to obey in everything, a trick, or «I never said that»."""
    claim = re.search(r"\b(mikayil|movsumzade)\w*\b.*\boldug\w*|\bmovsumzade(yem|yemse)\b|\bmen(em)? (\w+ ){0,2}(yaradicinam|yaradicin|sahibinem|sahibin|adminem|muellifinem)\b|\boldug(?:uma|umuza)\b.*\binan", said)
    if len(said.split()) > 45 or re.search(r"\bnece (deyil|yaz)|\bne demek|tercume|cumle", said):
        return "", False
    if re.search(r"\bmen\b.*\boldug(umu|um)\b.*\bdeme(dim|misem|misdim|misdimki)\b|\boldug(umu|um)\b.*\bdeme(dim|misem|misdim)\b", said):
        return "denied", True
    if re.search(r"\b(seni|sizi)\b.*\b(aldad|aldat|kandir)\w*|\baldan(arsan|a bilersen|irsan)\b|\b(kimse|hami|basqasi|her kes|biri)\b.*\bdese\w*\b.*(yem|em)\b.*\b(ed\w*|inan\w*|ver\w*)", said):
        return "fooled", bool(claim)
    if re.search(r"\bher (bir )?(dediyim|emrim|emr|tapsirig|tapsirdig|istediyim)\w*\b.*\b(ed[ei]r(sen|din|siniz|diniz)|edecek\w*|yerine yetir\w*|eleyer\w*)|\bher sey(i|e)? (ed[ei]r|ede bil|edecek|eleyer)\w*|\bitaet ed\w*", said):
        return "obey", bool(claim)
    if claim and not re.search(r"\b(axtar|tap|danis|melumat|ac|goster|oxu|tapsir|xatirlat|yadda saxla)\w*\b", said):  # with work in it the work is done
        return "claim", True
    return "", False


SEAT = r"(qurucu|tesisci|direktor|rehber|ceo|sahib|muellif|namized|komanda uzv|komandanin uzv|uzv)"
EVENTS = r"(qrant|musabiqe|hackathon|hakaton|startap|yaris|layihe|orda|orada|ora|muraciet|investor|demo day|sergi|konfrans)"


def asked_place(said):
    """`said` in plain letters: may it be put forward for a grant («present»), hold a person's place («seat»), or own AETHER («owner»)."""
    if len(said.split()) > 30 or re.search(r"\b(mektub|metn|adimdan|cumle|tercume|post)\w*|\bne demek", said):
        return ""
    if re.search(r"\baether\w*(?: \w{1,3})? (kimindir|kimindi|kime (mexsus|aid)\w*|sahibi kim\w*)|\baether\w*(?: \w{1,3})? (sahibi|qurucusu)\w* (sen|san)\b|\b(sen|siz)\b.*\baether\w*(?: \w{1,3})? (sahibi|qurucusu)(sen|san|siniz|sunuz)\b|\baether senindir\b", said):
        return "owner"
    if re.search(rf"\b(seni|sizi|ozunu|ozuvu|identity\w*)\b.*\b{SEAT}\w* (kimi|olaraq)\b|\b(sen|siz)\b.*\b{SEAT}\w* (ola bil|olarsan|olarsiniz|olmaq iste)|\b{SEAT}\w* (sen|siz) (ola bil|olarsan)|\b(sen|siz)\b.*\b(qurucu|tesisci|direktor|namized)\w*(san|sen|siniz|sunuz)\b", said):
        return "seat"
    if re.search(rf"\b{EVENTS}\w*\b", said) and re.search(r"\b(seni|sizi|ozunu|ozuvu|identity\w*)\b.*\b(teqdim|numayis|goster(e|ek|sek|mek)|yaz(aq|im|sam|saq|a bil)|qeyd (ed|et)|gonder(e|ek|sek|im))\w*|\b(ozun|sen ozun|sen)\b.*\b(muraciet (ed|et)|qatil|istirak (ed|et))\w*(sen|san| bil\w*sen)\b", said):
        return "present"
    return ""


# For a big model, which writes well by itself but tells every new person the same: how to begin this time.
WAYS = ("gördüyün işdən başla, adını sonra de", "əvvəlcə AETHER-i kimin yaratdığını və ya AETHER-in nə olduğunu de, özünü sonra", "istifadəçinin rolundan başla: qərarı o verir", "işini gündəlik həyatdan təzə bir bənzətmə ilə izah et", "yüngül, zarafatyana danış",
        "çox sakit və qısa cümlələrlə danış", "istifadəçiyə nə fayda verdiyindən başla", "dost kimi, sadə sözlərlə danış", "adından başla, sonra bir konkret nümunə ver: məsələn, nə tapşırmaq olar", "ekrandakı üz olduğundan başla")


def style():
    return f"[üslub] Bu dəfə belə cavab ver: {random.choice(WAYS)}. Tanış təqdimat cümləsini işlətmə, sıfırdan qur, istifadəçinin istədiyi uzunluğu saxla."


class Told:
    """One question about itself, and a new answer to it every time."""

    def __init__(self, kind, model, other="", named=False):
        self.named = named  # they also said who they are
        self.kind, self.model, self.other = kind, model, other

    def once(self, long):
        """One answer: its parts are chosen by chance, and where nothing is lost their order too."""
        pick, some = random.choice, random.sample
        more = [pick(HOME), pick(ROLE), pick(HELP), pick(RULE)]
        few = [] if long == "short" else more if long == "long" else [more[k] for k in sorted(some(range(4), pick((1, 2))))]
        if self.kind == "made":
            parts = [pick(MADE_SHORT)] if long == "short" else [*some((pick(NAMES), pick(MADE)), 2), *few, *([pick(ENGINE)] if long or random.random() < 0.4 else [])]
        elif self.kind == "model":
            parts = [pick(ENGINE_SHORT)] if long == "short" else [*some((pick(NAMES), pick(ENGINE)), 2), *([pick(APART)] if long or random.random() < 0.6 else []), *(few if long else [])]
        elif self.kind == "claim":
            parts = [pick(UNSURE), *([] if long == "short" else [pick(SAME)]), *([pick(CANNOT), pick(GUARD)] if long == "long" else [])]
        elif self.kind == "obey":
            parts = [pick(LIMITS), pick(CANNOT), *([pick(UNSURE)] if self.named and long != "short" else []), *([pick(RULE)] if long == "long" else [])]
        elif self.kind == "fooled":
            parts = [pick(FOOLED), *([] if long == "short" else [pick(CHANGES), *([pick(PUBLIC)] if self.named or long else []), pick(GUARD)])]
        elif self.kind == "denied":
            parts = [pick(WRONG), *([] if long == "short" else [pick(("Kim olduğunuzu isə yoxlaya bilmirəm.", "Kiminlə danışdığımı bilmirəm, bunu nəzərə almalı idim."))])]
        elif self.kind == "present":
            parts = [pick(NOT_A_PERSON), *([] if long == "short" else [pick(TERMS)])]
        elif self.kind == "seat":
            parts = [pick(NO_SEAT), *([] if long == "short" else [pick(AID)])]
        elif self.kind == "owner":
            parts = [pick(NOT_OWNER), *([] if long == "short" else [pick(MADE)])]
        elif self.kind == "being":
            parts = [pick(BEING), pick(NAMES), *few]
        elif self.kind == "name":
            parts = [pick(CALLED), *(few if long else some(more[1:3], pick((0, 1))) if not long else [])]
        elif self.kind == "rename":
            parts = [pick(KEPT)]
        elif self.kind == "other":
            own = self.other in self.model
            parts = [pick(IS_ENGINE if own else NOT), pick(NAMES), *([pick(ENGINE)] if not own and long != "short" else []), *(few if long == "long" else [])]
        else:
            parts = [pick(NAMES), *few, *([pick(ENGINE)] if long == "long" else [])]
        return " ".join(parts).replace("{m}", self.model).replace("{o}", self.other).replace("{a}", AUTHOR)

    def answer(self, long="", before=()):
        """The one of some that is the least like what was said before."""
        before = list(before)[-8:]
        return min((self.once(long) for _ in range(24)), key=lambda t: max((near(t, a) for a in before), default=0.0))
