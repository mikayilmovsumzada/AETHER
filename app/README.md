# app

Sahibi: Claude Code. Server, ekran, səs, jurnal, NEXUS. Razılaşma: ../docs/INTERFACE.md

## M1 (hazırdır)

- `server.py` — yalnız 127.0.0.1. Hər açılışda yeni açar (kukidə saxlanılır), `Host` yoxlanışı, bağlı fayllar verilmir.
- `web/head.js` — profildən rəqəmsal baş, içində CORTEX-in beyin görünüşü (kodla qurulur, model faylı yoxdur). Sakit halda baş yanır, klikləyəndə baş sönür, beyindəki fayllar yanır. `aetherHead.set("idle" | "listening" | "thinking")`.
- `web/commands.js` — əmrin mənası (səs də bura veriləcək). `web/control.js` — başın altındakı əmr sətri.
- `agentapi.py` + `web/agents.js` — agent paneli (M2): agent, model, effort, qovluq seçimi, canlı cavab, dayandırma. Yalnız oxuma rejimi.
  Jurnal `data/journal.jsonl`-dədir (tapşırığın ilk sətri, model, nəticə, token sayı; cavab saxlanmır). `POST` yalnız bu səhifədən qəbul olunur.
- `test_server.py` — `python -B -m unittest app.test_server`.
- Xəritə `cortex/`-dandır; səhifə yaddaşda qurulur, diskə yazılmır. İşə salmaq: `../AETHER.bat`.
