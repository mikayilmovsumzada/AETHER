import unittest

import app.server  # noqa: F401  (it puts app/ on the path)
import folder
from chat import fold

FILES = ["shop/src/a.ts", "shop-media/out/film.mp4", "shop-media/src/b.ts", "shop-ctf/x.md", "mail/a.md", "Sənədlər/CV/cv.pdf", "Dərs/Ay 1 — Əsaslar/a.md"]
GROUPS = {"shop": "shop", "shop-media": "shop-media", "mail": "poçt agenti"}


def find(text):
    ask = folder.named(fold(text))
    return folder.find(ask[1], FILES, GROUPS, fold) if ask and ask[0] == "folder" else None


# The same wish in many words. None of them may reach the small model, or it says «var» and «açıldı» without looking.
OPENED = """X faylını aç|X faylını açsana|X faylını aça bilərsən?|X faylını mənə göstərə bilərsən?|X faylını görmək istəyirəm|X faylını tap|X faylını tapa bilərsən|X faylını axtar görüm|X faylına bax
X faylı varsa aç|X faylı|zəhmət olmasa X faylını aç|salam, X faylını aç|X adlı faylı aç|X.txt aç|open X file"""
ASKED = """X faylı var?|X fayli varmi|X adlı fayl var?|X adında fayl varmı|X deyə bir fayl var?|belə fayl var: X|X faylı mövcuddurmu|X fayl var?|X faylı hardadır?|X faylı yoxdur?|X faylım var idi, hardadı
məndə X faylı var?|burada X faylı var?|kompüterdə X faylı var?|bu qovluqda X faylı var?|X.txt var?|X.txt hardadı"""
FOLDERS = """X qovluğunu aç|X qovlugunu am|X qovlugn ac|X qovluqunu ac|X qovluğuna gir|X qovluğuna keç|X qovluğuna daxil ol|X papkasını aç|X qovluğunu aç və göstər"""
LEFT = """salam|sağ ol|necəsən|media qovluğunda nə var?|media qovluğunda neçə fayl var|neçə fayl var?|hansı fayllar var?|son açdığım fayl hansıdır|ən böyük fayl hansıdır?|CTF haqqında fayl var?|Linux haqqında faylı tap
bu faylı sil|yeni fayl yarat|salam qovluğunu sil|salam adlı fayl yarat|faylı açma|media qovluğunu bağla|video faylı var?|fayl nədir?|qovluq necə yaradılır|vaxtın var?|sualım var|faylda nə yazılıb|plan faylında nə var?
plan faylını oxu|plan faylını izah et|qovluqların adını de|fayl və qovluq arasında nə fərq var?|hər faylın sahibi var?|qovluğu aç|başqa fayl var?"""
each = lambda text: [one for line in text.split("\n") for one in line.split("|")]


class FolderTest(unittest.TestCase):
    def test_a_part_of_the_name_is_enough(self):
        for text, path in (("media qovlugunu ac", "shop-media"), ("media qovluğunu am", "shop-media"), ("shop media qovluğunu mənə göstər", "shop-media"), ("shp-media qovluğunu aç", "shop-media"),
                           ("shop qovluğunu aç", "shop"), ("CV-nin qovluğunu aç", "Sənədlər/CV"), ("poçt agenti qovluğunu aç", "mail"), ("shop-media/out qovluğunu aç", "shop-media/out"), ("sənədlərin qovluğunu aç", "Sənədlər")):
            self.assertEqual(find(text), [path], text)

    def test_folders_alike_are_all_given(self):
        self.assertEqual(find("src qovluğunu aç"), ["shop-media/src", "shop/src"])

    def test_the_master_folder(self):
        for text, name in (("bu deqiqe islediyin esas qovluq hansidir", "?"), ("əsas qovluq nədir?", "?"), ("esas qovluq kimi NexusWeb qovluguna kec", "nexusweb"), ("əsas qovluğu NexusWeb et", "nexusweb"),
                           ("əsas qovluğu AETHER-ə dəyiş", "aether"), ("NexusWeb qovluğuna keç", "nexusweb"), ("əsas qovluğu dəyiş", None), ("media qovluğunu aç", None), ("növbəti mövzuya keç", None),
                           ("əsas qovluqda nə var?", None), ("əsas qovluqda neçə fayl var", None), ("salam", None)):
            self.assertEqual(folder.master(fold(text)), name, text)

    def test_an_everyday_word_can_be_a_name(self):
        for text, got in (("salam qovlugunu ac", ("folder", "salam", False)), ("salam, media qovluğunu aç", ("folder", "media", False)),
                          ("sagol fayli var?", ("file", "sagol", True)), ("sağ ol faylı varmı?", ("file", "sag ol", True)), ("media qovluğu haradadır?", ("folder", "media", True)),
                          ("neçə fayl var?", None), ("hansı fayllar var?", None), ("media qovluğunda nə var?", None), ("media qovluğunda şəkil var?", None), ("video faylı var?", None), ("başqa fayl var?", None),
                          ("salam", None), ("salam, necəsən?", None), ("faylı aç", None), ("əsas qovluğu aç", None), ("içində nə var bu qovluğun, göstər", None), ("Linux haqqında faylı tap", None)):
            self.assertEqual(folder.named(fold(text)), got, text)

    def test_words_of_a_title_are_whole_words(self):
        self.assertFalse(folder.about("sag ol", "saglam olan"))
        self.assertTrue(folder.about("ctf afisasi", "ctf/poster.png ctf afisa"))

    def test_one_wish_in_many_words(self):
        for texts, kind, asks in ((OPENED, "file", False), (ASKED, "file", True), (FOLDERS, "folder", False)):
            for text in each(texts):
                for name in ("sagol", "media", "salam", "hə"):
                    got = folder.named(fold(text.replace("X", name)))
                    self.assertEqual(got and (got[0], got[1].removesuffix(".txt"), got[2]), (kind, fold(name), asks), text.replace("X", name))

    def test_the_next_message_may_choose(self):
        two, one = ["a/x.md", "b/x.md"], ["a/x.md"]
        for text, offered, got in (("ikincisini aç", two, "b/x.md"), ("1", two, "a/x.md"), ("sonuncunu göstər", two, "b/x.md"), ("üçüncü", two, None), ("aç", two, None), ("onu aç", one, "a/x.md"), ("hə", one, "a/x.md"),
                                   ("salam", one, None), ("ok", one, None), ("hava necədir", one, None)):
            self.assertEqual(folder.chosen(fold(text), offered), got, text)

    def test_what_needs_a_look(self):
        for text, look in (("neçə fayl var?", True), ("CTF haqqında fayl var?", True), ("media qovluğunda nə var?", True), ("fayl nədir?", False), ("fayl və qovluq arasında nə fərq var?", False), ("sualım var", False), ("salam", False)):
            self.assertEqual(bool(folder.wants_look(fold(text))), look, text)

    def test_a_name_alone(self):
        self.assertEqual([folder.asked(fold(t)) for t in ("CV-ni aç", "sho-media aç", "plan faylını aç", "salam")], ["cv", "sho-media", None, None])
        self.assertEqual(folder.named(".env fayli var?"), ("file", ".env", True))  # the dot stays: the map tells that it is closed

    def test_a_file_by_its_name(self):
        for text, paths in (("film", ["shop-media/out/film.mp4"]), ("film.mp4", ["shop-media/out/film.mp4"]), ("a", ["shop/src/a.ts", "mail/a.md", "Dərs/Ay 1 — Əsaslar/a.md"]), ("salam", [])):
            self.assertEqual(folder.files(text, FILES, fold), paths, text)

    def test_other_talk_is_left_to_the_model(self):
        for text in ("əsas qovluğu aç", "yeni qovluq aç", "qovluq əvəzinə NEXUSu açdın", "media qovluğunu niyə açmırsan", "media qovluğunda nə var, göstər", *each(LEFT)):
            self.assertIsNone(folder.named(fold(text)), text)
        self.assertEqual(find("bitki qovluğunu aç"), [])


if __name__ == "__main__":
    unittest.main()
