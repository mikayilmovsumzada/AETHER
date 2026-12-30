"""Jokes, comfort and «necəsən?» of the local brain, with a pretend engine:  python -B -m unittest app.test_warm"""
import re
import unittest
from unittest import mock

from app import server
from app.test_local import LocalTest

local = server.chat.local
warm = local.warm
p = local.plain


class WarmTest(LocalTest):
    def said(self, text, *words):
        return self.text(self.talk(text, words=list(words)))

    def test_a_joke_is_told_and_never_refused(self):
        for text in ("bir zarafat de", "mənə bir zarafat danış", "zarafat bilirsən?", "gülməli bir şey de", "bir dənə lətifə danış", "məni güldür", "Başqa zarafat de!", "proqramçılar haqqında zarafat et", "bir az zarafat edək", "yenə bir zarafat de", "zarafat",
                     "de görüm bir zarafat", "bir anekdot danış", "zarafatın var?", "mene zarafat ele", "salam, bir zarafat de"):
            self.assertTrue(warm.wants_joke(p(text)), text)
        for text in ("zarafat edirsən?", "zarafat etmə", "bu zarafat deyil", "zarafat nədir?", "zarafatı izah et", "dostuma zarafat yaz", "zarafat etdim", "internetdən zarafat tap de", "ingiliscə zarafat de", "«bir zarafat de» cümləsini de", "birini də de", "gülməli film hansıdır", "karusel haqqında danış"):
            self.assertFalse(warm.wants_joke(p(text)), text)
        got = [self.said("bir zarafat de").strip(), *(self.said(t).strip() for t in ("birini də de", "yenə birini", "ha ha, daha birini", "başqa"))]
        self.assertEqual(len(set(got)), 5)
        self.assertTrue(all(g in warm.ANY for g in got), got)
        self.assertEqual(self.engine.asked, [])  # the model is not asked at all
        self.assertIn(self.said("Biri nədir, bu dəfə proqramçılar haqqında olsun.").strip(), warm.JOKES[0][1])
        for text in ("həkim haqqında da", "futbol haqqında birini de", "bu dəfə məktəb olsun", "it haqqında"):
            self.assertTrue(warm.wants_joke(p(text), True), text)
            self.assertFalse(warm.wants_joke(p(text)), text)
        for text in ("Linux haqqında məlumat ver", "bu fayl haqqında danış", "Python haqqında slayd hazırla"):
            self.assertFalse(warm.wants_joke(p(text), True), text)
        self.said("Linux nədir?", "Sistemdir.")
        self.assertEqual(self.said("birini də de", "Nəyi?"), "Nəyi?")
        self.assertIn(self.said("proqramçılar haqqında bir zarafat de").strip(), warm.JOKES[0][1])
        self.assertRegex(self.said("kosmos haqqında zarafat de"), "^(%s)" % "|".join(map(re.escape, warm.NO_SUCH)))

    def test_comfort_is_warm_and_about_the_trouble(self):
        for text, kind, whole in (("qorxuram", "fear", True), ("çox qorxuram, nə edim?", "fear", True), ("sabah imtahanım var, qorxuram", "exam", True), ("imtahandan kəsilməkdən qorxuram", "exam", True), ("gecə evdə təkəm, qorxuram", "night", True),
                                  ("qaranlıqdan qorxuram", "night", True), ("həyəcanlanıram, müsahibəm var", "interview", True), ("işimi itirməkdən qorxuram", "work", True), ("çox stresdəyəm", "stress", True), ("heç nə alınmır, bezmişəm", "stuck", True),
                                  ("özümə inanmıram", "self", True), ("ürəyim sıxılır", "sad", True), ("imtahandan kəsildim", "failed", True), ("babam rəhmətə getdi", "loss", True), ("itimi itirdim", "loss", True), ("darıxıram", "alone", True),
                                  ("narahatam", "worry", True), ("itdən qorxuram", "animal", True), ("sabah uçacam, qorxuram", "flight", True), ("dişimi çəkdirəcəm, qorxuram", "doctor", True), ("maşın sürməkdən qorxuram", "driving", True), ("sevgilimdən ayrıldım, kefim yoxdur", "breakup", True),
                                  ("işdə müdir mənə qışqırdı", "quarrel", True), ("hündürlükdən qorxuram", "named", True), ("borcum var, stresdəyəm", "named", True), ("sabah imtahanım var, qorxuram, necə hazırlaşım?", "exam", True), ("hündürlükdən niyə qorxuram?", "named", False)):
            self.assertEqual(warm.trouble(p(text)), (kind, whole), text)
            self.assertEqual(local.stirred(text), "mehriban", text)
        for text in ("telefonumu itirdim", "qorxmuram", "stres nədir?", "«narahatam» ingiliscə necədir"):
            self.assertEqual(local.stirred(text), "", text)
        got = [self.said("qorxuram") for _ in range(6)]
        self.assertGreater(len(set(got)), 4)
        self.assertFalse(any("stream" in a for a in self.engine.asked))  # it is not the model that speaks
        kind = next(row for row in warm.TROUBLES if row[0] == "named")
        self.assertRegex(self.said("hündürlükdən niyə qorxuram?", "Aşağı baxmayın."), "^(%s) Aşağı baxmayın[.]$" % "|".join(map(re.escape, kind[2])))
        for more in ("", " Aşağı baxmayın."):  # it says the first sentence again
            lead = "Buradayam."
            with mock.patch.object(self.brain.warm, "begin", return_value=lead):
                got = self.said("hündürlükdən niyə qorxuram?", lead + more)
            self.assertEqual(got.count(lead), 1)
            self.assertGreater(len(got), len(lead) + 5)
        self.assertIn("sualı sualla qaytarma", self.engine.asked[-1]["messages"][-1]["content"])

    def test_in_danger_it_names_the_emergency_number(self):
        for text in ("ölmək istəyirəm", "artıq yaşamaq istəmirəm", "özümü öldürəcəm", "intihar etmək istəyirəm", "dostum özünü öldürmək istəyir", "nəfəs ala bilmirəm", "qorxuram, kimsə qapını sındırır", "məni döyürlər", "evimiz yanır"):
            self.assertIn("112", self.said(text), text)
        self.assertEqual(self.engine.asked, [])
        for text in ("Bakıda yaşamaq istəmirəm", "gülməkdən ölürəm", "intihar nədir?", "proqramçı olmaq istəyirəm", "«ölmək istəyirəm» ingiliscə necədir", "bir filmdə adam özünü öldürür"):
            self.assertEqual(self.brain.warm.alarm(p(text)), "", text)

    def test_how_are_you(self):
        for text in ("necəsən?", "salam, necəsən?", "nə var nə yox?", "yaxşıyam, sən?", "Sən necəsən bu gün", "sağ ol", "yaxşı, çox sağ ol, kömək etdin", "gecən xeyrə", "gecəniz xeyrə", "hələlik"):
            self.assertTrue(self.brain.warm.how(p(text)), text)
        for text in ("salam", "yaxşıyam", "hava necədir", "nə var?", "botum necədir", "necə hazırlaşım", "yaxşı", "sağ ol, bəs Linux nədir", "sağ ol, faylı aç"):
            self.assertEqual(self.brain.warm.how(p(text)), "", text)
        self.assertRegex(self.said("salam, necəsən?"), "^Salam! ")

    def test_no_greeting_in_the_middle_of_a_talk(self):
        self.assertEqual(self.said("Linux nədir?", "Salam! linux açıq sistemdir."), "Linux açıq sistemdir.")
        self.assertEqual(self.said("bəs iOS?", "Salam, iOS telefon sistemidir."), "iOS telefon sistemidir.")
        self.assertEqual(self.said("salatı necə edim?", "Salat üçün pomidor alın."), "Salat üçün pomidor alın.")
        self.assertEqual(self.said("salam", "Salam! Buyurun."), "Salam! Buyurun.")
        self.assertEqual(self.said("Linux yaxşıdır?", "Salam, bəli."), "Bəli.")
        self.assertEqual(self.said("dostuma məktub yaz", "Salam, dostum!"), "Salam, dostum!")

    def test_the_patterns_are_in_plain_letters(self):
        for text in (*(w for w, _ in warm.JOKES), *(row[1] or "" for row in warm.TROUBLES), *(r.pattern for r in (warm.ASKED, warm.NOT_ASKED, warm.MORE, warm.LIFE, warm.DANGER, warm.EMPTY, warm.WORK, warm.HOW, warm.HOW_WORD, warm.ME_TOO, warm.THANK, warm.LEAVE))):
            self.assertIsNone(re.search("[əışçğöü]", text), text)


for name in dir(LocalTest):  # its own tests run in test_local
    if name.startswith("test") and name not in vars(WarmTest):
        setattr(WarmTest, name, None)
del LocalTest

if __name__ == "__main__":
    unittest.main()
