"""Sentences with a feeling made once at ElevenLabs and kept on this computer: they sound without the internet too.

Only the sentences below are kept, never what was said in a conversation. When ElevenLabs cannot be reached, the local brain
begins its answer with one of them (app/local.py) and the voice of this computer says the rest.
"""
import hashlib
import random
import re
from pathlib import Path

# feeling, when it fits (a pattern on the person's words in plain letters; "" is any time), sentences. The first ones are made first.
PHRASES = (
    ("mehriban", r"rehmete getdi|vefat etdi|(?:atam|anam|nenem|babam|qardas|baci|dost|ovlad|oglum|qizim)\w* (?:\w+ )?itirdim", ("Başınız sağ olsun. Bu ağrını sözlə yüngülləşdirmək olmur, amma yanınızdayam.", "Çox üzüldüm. Allah səbir versin, tək deyilsiniz.", "Başınız sağ olsun. İstəsəniz, onun haqqında danışın, dinləyirəm.")),
    ("mehriban", r"xesteyem|xestelenmisem", ("Eh, keçmiş olsun. Bu gün özünüzü yormayın.", "Tez sağalın! Su için, bir az da uzanın.", "Keçmiş olsun, sizdən nigaran qaldım.", "Canınız sağ olsun, işlər gözləyər. İndi əsas sizsiniz.")),
    ("mehriban", r"yorulmusam|yoruldum", ("Çox çalışmısınız, indi bir az nəfəs alın.", "Yorulmaq haqqınızdır. Gəlin bir az yavaşlayaq.", "Bu gün əlinizdən gələni etmisiniz, qalanı gözləyər.", "Eh, ağır gün olub. Bir çay süzün, bir az dincəlin.", "Özünüzə bir az vaxt verin, bunu haqq etmisiniz.")),
    ("mehriban", r"kesildim|uduzdum|uduzmusam|alinmadi", ("Heyif, amma bir uğursuzluq hər şey demək deyil.", "Bilirəm, ağırdır. Gəlin birlikdə yenidən cəhd edək.", "Bu dəfə olmadı, növbəti dəfə olar. Mən sizə inanıram.", "Çox çalışmışdınız, bilirəm. Bu, sizin dəyərinizi azaltmır.", "Heyif, çox heyif. Gəlin baxaq, harada düzəltmək olar.")),
    ("mehriban", r"qorxuram", ("Qorxmayın, mən buradayam.", "Sakit olun, dərindən nəfəs alın. Birlikdə baxarıq.", "Narahat olmayın, tək deyilsiniz. Nə baş verdiyini danışın.", "Qorxmaq ayıb deyil. Gəlin addım addım baxaq.")),
    ("mehriban", r"darixiram|tekem", ("Mən buradayam, gəlin bir az söhbət edək.", "Darıxmaq çətindir, bilirəm. Kimi xatırladınız?", "Tək deyilsiniz, indi biz iki nəfərik.")),
    ("mehriban", r"aglayiram|ureyim sixilir|qemginem|kederliyem", ("Ağlamaq ayıb deyil, ürəyinizi boşaldın.", "Bu hiss keçəcək, mən isə yanınızda qalıram.", "Ürəyinizdə nə varsa, deyin. Sizi dinləyirəm.")),
    ("mehriban", "", ("Sizi başa düşürəm. Danışın, dinləyirəm.", "Belə günlər də olur. Mən yanınızdayam.", "Tək deyilsiniz, ürəyinizi boşaldın.", "Bunu eşitmək mənə də ağır gəldi. Nə baş verib?", "Yaxşı ki, mənə dediniz. Tələsməyin, danışın.")),
    ("sevinc", r"ad gunum", ("Ad gününüz mübarək! Qoy bu il sizin iliniz olsun!", "Təbrik edirəm! Can sağlığı və bol sevinc arzulayıram!", "Ad gününüz mübarək! Arzularınız çin olsun!", "Bu gün sizin gününüzdür! Yeni yaşınız mübarək!")),
    ("sevinc", r"qazan|uddu", ("Əla! Qələbə sizindir!", "Afərin! Bunu haqq etmisiniz!", "Bu ki möhtəşəmdir! Təbrik edirəm!", "Ura! Bilirdim ki, udacaqsınız!", "Qalib gəldiniz! Bunu mütləq qeyd edin!")),
    ("sevinc", r"kecdi|qebul olundum|bacard", ("Təbrik edirəm! Zəhmətiniz hədər getmədi!", "Bilirdim ki, bacaracaqsınız!", "Əla xəbərdir! Sizinlə fəxr edirəm!", "Bax buna sevindim! Halal olsun!", "Afərin sizə! Bu gün rahat nəfəs ala bilərsiniz!", "Nə yaxşı! Axır ki, çətin iş arxada qaldı!")),
    ("sevinc", "", ("Nə gözəl xəbərdir!", "Sizin sevinciniz mənə də keçdi!", "Çox şad oldum, belə davam edin!", "Bu sözləri eşitmək necə də xoşdur!", "Gülən üzünüzü görür kimi oldum!")),
    ("gulus", "", ("Müəllim soruşur: niyə gecikmisən? Şagird deyir: yolda lövhə var idi, «Məktəbdir, yavaş gedin».", "Həkim deyir: sizə tam sakitlik lazımdır, bu da yuxu dərmanı. Xəstə soruşur: nə vaxt içim? Həkim deyir: siz yox, arvadınız içsin.",
                    "Ana soruşur: niyə iki yumurta yerinə bir yumurta qalıb? Uşaq deyir: qaranlıq idi, o birini görmədim.", "Dostum dedi ki, sabahdan idmana başlayır. Bunu üç ildir deyir, sabah hələ gəlməyib.", "Kompüterim mənə dedi ki, yaddaşı doludur. Mən də dedim: bəxtəvər, mənimki heç nə saxlamır.", "Müəllim soruşur: ev tapşırığını kim yazıb? Şagird deyir: bilmirəm, mən yatmışdım, atam yazırdı.", "Qonşu soruşur: itiniz dişləyir? Kişi deyir: yox. Qonşu əlini uzadır, it dişləyir. Kişi deyir: bu mənim itim deyil.", "Zəngli saat aldım ki, vaxtında durum. İndi hər səhər vaxtında durub onu söndürürəm və yenə yatıram.", "Həkim soruşur: gözlüyü nə vaxt taxırsınız? Xəstə deyir: gözlüyümü axtaranda.", "Oğlan deyir: ata, riyaziyyatdan beş aldım! Ata deyir: afərin! Oğlan deyir: amma on ballıq sistemdə.")),
    ("qorxu", "", ("Alo? Kimsə var orada?", "Kim var orada? Yaxın gəlmə!", "Eşitdiniz? Qapının arxasında kimsə var!", "İşıqlar niyə söndü? Kimsə cavab versin!", "Arxana baxma, sadəcə qaç!")),
    ("stress", "", ("Vaxt azdır, tez olmalıyıq!", "Gözləyin, gözləyin, çaşdım, indi nə edək?", "Hər şey üst üstə düşdü, çatdıra bilmirəm!", "Telefon zəng çalır, qapı döyülür, mən isə hələ hazır deyiləm!")),
    ("heyecan", "", ("Hazırsınız? İndi başlayır!", "İnana bilmirəm, axır ki, alındı!", "Tez gəlin, bunu görməlisiniz!", "Ürəyim yerindən çıxacaq, az qaldı!")),
    ("keder", "", ("Hər şey bitdi, geri qayıtmaq olmur.", "Səni çox gözlədim, amma gəlmədin.", "Ev elə boşdur ki, öz səsimi eşidirəm.", "Köhnə şəkillərə baxdım, o günlər daha qayıtmaz.")),
    ("aglamaq", "", ("Nə olar, getmə. Mən sənsiz neyləyərəm?", "Bağışla məni, belə olsun istəmirdim.", "Mən onu çox sevirdim, indi isə yoxdur.")),
    ("qezeb", "", ("Bəsdir! Daha dözə bilmirəm!", "Sənə neçə dəfə demişəm, buna toxunma!", "Yalan danışma, hər şeyi bilirəm!", "Çıx get, səni görmək istəmirəm!")),
    ("teeccub", "", ("Nə? Doğrudan? Ola bilməz!", "Vay, bunu heç gözləmirdim!", "Zarafat edirsən? Bu necə oldu?", "Gözlərimə inanmıram, bu həqiqətən sənsən?")),
    ("yorgun", "", ("Uf, bu gün heç bitmək bilmir.", "Gözlərim yumulur, bir az dincəlim.", "Bəsdir, qalanını sabah edərik.")),
    ("picilti", "", ("Yavaş danış, bizi eşidərlər.", "Sənə bir sirr deyim, amma heç kimə demə.", "Səs salma, uşaq yatıb.", "Bura gəl, yavaşca. Görürsən?")),
    ("qisqiriq", "", ("Dayan! Ora getmə!", "Ay camaat, bura gəlin!", "Ehtiyat ol, maşın gəlir!", "Eşidirsən məni? Buradayam!")),
)
ALL = [(mood, text) for mood, _, texts in PHRASES for text in texts]


def same(text):
    """The words alone: the page may change the marks around them."""
    return " ".join(re.findall(r"\w+", text.replace("İ", "i").replace("I", "ı").lower()))


def fits(mood, said):
    """The sentences for this feeling and these words of the person (in plain letters): its own ones, or those for any time."""
    own = [texts for m, when, texts in PHRASES if m == mood and when and re.search(rf"\b(?:{when})", said)]
    return own[0] if own else next((texts for m, when, texts in PHRASES if m == mood and not when), ())


class Ready:
    def __init__(self, home):
        self.home, self.told = Path(home) / "hazir", []

    def path(self, voice, mood, text):
        return self.home / voice / (hashlib.sha256(f"{mood}|{same(text)}".encode()).hexdigest()[:24] + ".pcm")

    def get(self, voice, mood, text):
        """The kept sound (16 bit, 24000 a second), or nothing."""
        try:
            return self.path(voice, mood, text).read_bytes()
        except OSError:
            return b""

    def put(self, voice, mood, text, raw):
        path = self.path(voice, mood, text)
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_suffix(".tmp")
        new.write_bytes(raw)
        new.replace(path)

    def missing(self, voice):
        return [(m, t) for m, t in ALL if not self.path(voice, m, t).is_file()]

    def pick(self, voice, mood, said):
        """A kept sentence that fits, not one of those said lately: the same one again and again sounds like a machine."""
        have = [t for t in fits(mood, said) if self.path(voice, mood, t).is_file()]
        fresh = [t for t in have if t not in self.told]
        if not have:
            return ""
        got = random.choice(fresh) if fresh else min(have, key=self.told.index)
        self.told = [t for t in self.told if t != got] + [got]
        return got
