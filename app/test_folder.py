import unittest

import app.server  # noqa: F401  (it puts app/ on the path)
import folder
from chat import fold

FILES = ["shop/src/a.ts", "shop-media/out/film.mp4", "shop-media/src/b.ts", "shop-ctf/x.md", "mail/a.md", "Sənədlər/CV/cv.pdf", "Dərs/Ay 1 — Əsaslar/a.md"]
GROUPS = {"shop": "shop", "shop-media": "shop-media", "mail": "poçt agenti"}


def find(text):
    ask = folder.asked(fold(text))
    return folder.find(ask[0], FILES, GROUPS, fold) if ask else None


class FolderTest(unittest.TestCase):
    def test_a_part_of_the_name_is_enough(self):
        for text, path in (("media qovlugunu ac", "shop-media"), ("media qovluğunu am", "shop-media"), ("shop media qovluğunu mənə göstər", "shop-media"), ("sho-media aç", "shop-media"),
                           ("shop qovluğunu aç", "shop"), ("CV-ni aç", "Sənədlər/CV"), ("poçt agenti qovluğunu aç", "mail"), ("shop-media/out qovluğunu aç", "shop-media/out"), ("sənədlərin qovluğunu aç", "Sənədlər")):
            self.assertEqual(find(text), [path], text)

    def test_folders_alike_are_all_given(self):
        self.assertEqual(find("src qovluğunu aç"), ["shop-media/src", "shop/src"])

    def test_other_talk_is_left_to_the_model(self):
        for text in ("salam", "qovluğu aç", "əsas qovluğu aç", "yeni qovluq aç", "qovluq əvəzinə NEXUSu açdın", "media qovluğunu niyə açmırsan"):
            self.assertIsNone(find(text), text)
        for text in ("media qovluğunda nə var, göstər", "bitki qovluğunu aç", "nexusu aç"):
            self.assertEqual(find(text), [], text)


if __name__ == "__main__":
    unittest.main()
