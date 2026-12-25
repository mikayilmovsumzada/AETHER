# app

Sahibi: Claude Code. Server, ekran, səs, jurnal, NEXUS. Razılaşma: ../docs/INTERFACE.md

## M1 (hazırdır)

- `server.py` — yalnız 127.0.0.1. Hər açılışda yeni açar (kukidə saxlanılır), `Host` yoxlanışı, bağlı fayllar verilmir.
- `web/head.js` — profildən rəqəmsal baş, içində CORTEX-in beyin görünüşü (kodla qurulur, model faylı yoxdur). Sakit halda baş yanır, klikləyəndə baş sönür, beyindəki fayllar yanır. `aetherHead.set("idle" | "listening" | "thinking")`.
- `web/commands.js` — əmrin mənası (səs də bura veriləcək). `web/control.js` — başın altındakı əmr sətri.
- `agentapi.py` + `web/agents.js` — agent paneli (M2): agent, model, effort, qovluq seçimi, canlı cavab, dayandırma. Oxuma və yazma rejimi.
  Yazmada sorğulara `POST /api/approve` cavab verir; qərarlar jurnala düşür, dəyişikliyin mətni yox.
  Jurnal `data/journal.jsonl`-dədir (tapşırığın ilk sətri, model, nəticə, token sayı; cavab saxlanmır). `POST` yalnız bu səhifədən qəbul olunur.
- `cards.py` — istifadəçinin agentləri (ad, qovluq, model, daimi təlimat), `data/agents.json`-da. `POST /api/card` saxlayır və ya silir.
  Sərbəst işdə (`work`) bir qovluğa eyni anda bir agent buraxılır, qalanları `agentapi`-də növbədə gözləyir. `holds_closed()` açar olan
  qovluqda agenti saxlayır (agent `closes: true` deməyincə).
- Agentin baxdığı fayl və qovluqlar canlı addımlarda və jurnalda yazılır (`looked`, ən çoxu 12, qalanı sayla). Yol `tool.path`-dan gəlir, Codex onu hələ vermir.
- Jurnal səhifəsi (`/api/journal?days=0|1|7|30`): tapşırıqlar, nəticə, müddət, alətlərin sayı, modellər üzrə token.
  `agentapi.tokens()` iki agentin fərqli hesabını eyniləşdirir: yeni mətn, keşdən, cavab.
- `fileapi.py` + `web/files.js` — fayl paneli (M5): `GET /api/files`, `POST /api/propose` (plan, heç nə dəyişmir), `POST /api/apply`
  (yalnız son göstərilən plan, bir dəfə). `GET /api/trash` silinənləri göstərir, `POST /api/restore` köhnə yerinə qaytarır (üstünə yazmır). `GET /api/text` mətni açır (`why` doludursa, yalnız oxumaq olar). `write` əməliyyatında `seen` açılan mətnin işarəsidir: fayl bu arada dəyişibsə, plan qurulmur. Əməliyyatlar jurnala düşür. Test: `app.test_files`.
- `audit.py` — jurnalın «Kompüter» səhifəsi (`GET /api/audit?days=`): AuditPulse-un (8088) hadisələrini oxuyur, eyni proqramın ardıcıl eyni işini bir sətrə yığır. Heç nə saxlamır. Test: `app.test_audit`.
- `nexus.py` + `nexus.json` + `web/nexus.js` — NEXUS (M3): xidmətlərin siyahısı `nexus.json`-dadır, server onları yalnız yoxlayır
  (sayt, port, Windows tapşırığı, bitmə tarixi). Səhifə açıq olanda 5 dəqiqədən bir təzələnir (`/api/nexus`). Token oxunmur.
- `test_server.py` — `python -B -m unittest app.test_server`.
- Xəritə `cortex/`-dandır; səhifə yaddaşda qurulur, diskə yazılmır. İşə salmaq: `../AETHER.bat`.
