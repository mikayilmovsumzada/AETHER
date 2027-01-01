# app

Sahibi: Claude Code. Server, ekran, səs, jurnal, NEXUS. Razılaşma: ../docs/INTERFACE.md

## M1 (hazırdır)

- `server.py` — yalnız 127.0.0.1. Hər açılışda yeni açar (kukidə saxlanılır), `Host` yoxlanışı, bağlı fayllar verilmir.
- `web/head.js` — profildən rəqəmsal baş, içində CORTEX-in beyin görünüşü (kodla qurulur, model faylı yoxdur). Sakit halda baş yanır, klikləyəndə baş sönür, beyindəki fayllar yanır. `aetherHead.set("idle" | "listening" | "thinking")`.
- `web/commands.js` — qısa əmrlərin mənası. `web/control.js` — başın altındakı sətir: dəqiq qısa əmri özü edir, qalanını söhbətə verir.
- `chat.py`, `web/chat.js` — AETHER ilə söhbət. Açıq qalan Claude CLI (Sonnet, aləti yoxdur) cavab verir, `@@ {...}` sətirləri ilə fayl axtarır,
  oxuyur, nəsə göstərir. Bağlı fayllar bağlı qalır, mətn `redact`-dan keçir. Agentə tapşırıq yalnız kart olur, onu istifadəçi göndərir.
  Modelə [vəziyyət], [yaddaş] və [hadisə] bloklarını proqram yazır.
- `local.py` — bu kompüterdəki beyin (aşağıda «Lokal beyin»), `chat.Brain` ilə eyni sözlər: `guide`, `open`, `ask`, `cut`, `close`. Kiçik model `@@` sətrini
  sərbəst yazanda səhv edir və etmədən «etdim» deyir. Ona görə hər mesajda əvvəlcə bir addım seçir (`shape`: JSON sxemi, mühərrik başqa heç nə yazmağa qoymur),
  sonra nə edildiyini bilərək danışır. Fayl və ya agent cavabı oxuyandan sonra siyahıda yalnız baxmaq və açmaq qalır (`allowed`): oxunan mətn ona iş verə bilmir.
  Xatırlatmanın gününü və saatını `right` istifadəçinin sözü ilə tutuşdurur, səsi dəyişmək əmrini `voiced` tanıyır: uzun söhbətdə model onu bəzən yalnız «qeyd edirdi». Təlimatı `identity.md` deyil, onun qısa xülasəsidir (`GUIDE`): tam mətn yarı yeri tutur.
  «Öyrət»: istifadəçinin öz cavabı `data/memory.json`-da `lessons`-dadır, oxşar mesajda [dərs] kimi verilir (`Chat.lessons`), modelin özü dəyişmir. Eyni mövzudursa, cavabdan dərhal əvvəl təkrar deyilir, səhv cavab isə söhbətdə əvəz olunur (`mend`). Test: `app.test_local`.
- `memory.py`, `web/memory.js` — yaddaş: qeydlər (ən çox 100), xatırlatmalar (`when`) və son söhbətin 24 sətri, `data/memory.json`-da (Git-də yoxdur).
  Model `remember`, `remind`, `forget` yazır, istifadəçi hamısını «Yaddaş» pəncərəsində görür (`GET/POST /api/memory`). Açara oxşayan mətn yazılmır.
  Model indicə fayl və ya agent cavabı oxuyubsa, yaddaşa yalnız istifadəçi istəyəndə yazılır: oxunan mətn özünü yaddaşa sala bilməsin.
- `brief.py` — günün icmalı. Xəritədəki `TASKS.md`, `TODO.md`, `tapşırıqlar.md` kimi siyahılarda açıq `- [ ]` işlərin yaxın 7 gündəki tarixini qayda ilə tapır
  (`2027-01-02`, `02.01.2027`, `2 yanvar`), xatırlatmaları, bitmə tarixlərini, problemli xidmətləri və agentlərin son 24 saatını əlavə edir. Bu günün tarixi çox vaxt sadəcə
  yazılma günüdür, ona görə yalnız başlıqda, «due», «son tarix» kimi sözdən sonra və ya əvvəlki icmalda irəlidə olubsa sayılır (`ahead`). Yalnız oxuyur.
  Gündə bir dəfə, saat 5-dən sonra, istifadəçi kompüterin yanında olanda (`idle`) deyilir, soruşanda da (`day` addımı). Səhifə altında eyni sətirləri göstərir, klik mənbəyi açır.
  Kiçik model günləri qarışdırırdı: ona görə lokal beyində günlü cümlələri proqram qurur (`say`, konkret sualda `Tools.about`), model yalnız ingiliscə iş adını Azərbaycanca yazır (`Local.names`). Test: `app.test_memory`.
- `watch.py` — təşəbbüs. 3 saniyədən bir baxır: vaxtı çatan xatırlatma, bitən agent, düşən və ya düzələn xidmət (15 dəqiqədən bir yoxlanır),
  yaxınlaşan tarix (14, 7, 3, 1, 0 gün), 6 saatdan sonra salam. `Chat.wonder` hadisəni modelə verir, o vaxt model yalnız baxa bilər, heç nə açmır,
  kart qoymur. Səhifə öndə deyilsə, istifadəçi yazır və ya danışırsa, gözləyir. Gündə ən çox 14 dəfə, sonra hazır cümlə deyilir. Test: `app.test_memory`.
  Sınaq üçün `AETHER_DATA` başqa məlumat qovluğu göstərir.
- `warm.py` — lokal beyin üçün əllə yazılmış zarafatlar, təsəlli, «necəsən?», təşəkkür və sağollaşma: proqram özü deyir, hər dəfə başqa sözlərlə. Təhlükə sözlərində 112 deyilir. Test: `app.test_warm`.
- `tongue.py` — dillər. «Səs» menyusunda «Danışıq dili» (Azərbaycan, ingilis, türk, rus, alman, fransız, ispan), sözlə də olur: «ingiliscə danış». Beyin, səs və mikrofon həmin dilə keçir, ekrandakı düymələr Azərbaycan dilində qalır. Azərbaycan cümləsindəki xarici söz öz dilində səslənir: ingilis sözü fonemlərlə (`oxunus.txt`, `bug = [B AH1 G]`), rus, alman, fransız və ispan sözü ayrıca hazırlanıb cümləyə qoşulur. Yalnız Etherion və Etherial-da: Edge səsləri sözü özü bildiyi kimi oxuyur.
  Səs verilən nümunə kimi danışır, ona görə hər dilin öz nümunəsi var: `~/.aether/voice/voices/<dil>/Etherion 1.0.pt` və `Etherial 1.0.pt`. Yoxdursa, səs azərbaycanca nümunə ilə, ləhcəli danışır. Yenisi: `mouth_worker.py <qovluq> make "Etherion 1.0" "male, middle-aged, very low pitch" 1 ru`. Hisslə oxunuş (ElevenLabs) yalnız Azərbaycan dilindədir.
- `folder.py` — «media qovluğunu aç»: qovluğu adının bir hissəsi və ya hərf səhvi ilə də proqram tapır, modeldən soruşulmur. Eyni cür bir neçəsi varsa, siyahısı deyilir. Test: `app.test_folder`.
- `player.py`, `web/player.html` — media pleyer. `/o/<fayl>` pəncərə kimi açılanda (`Sec-Fetch-Dest: document`) video, səs və şəkil üçün faylın
  özü yox, bu səhifə gəlir, fayl isə onun içindən eyni ünvandan istənir. Səbəb: fayllar `sandbox` ilə göndərilir, orada brauzerin öz pleyerinin
  sorğusu bloklanır. `show` faylı hissə-hissə də verir (`Range`, 206), yoxsa videoda irəli çəkmək olmur. Test: `app.test_server`.
- `ear.py`, `ear_worker.py`, `web/voice.js` — səs. Mikrofon səhifədə cümlələrə bölünür, bu kompüterdəki faster-whisper mətnə çevirir, səs
  saxlanmır. Model `data/ear/model` (hasan0v/whisper-turbo-az-ct2, Apache-2.0), videokart kitabxanası `data/ear/cuda` (nvidia-cublas-cu12 12.9.2.10);
  bunlar Git-də yoxdur. Kart olmasa prosessorda, model olmasa ümumi `small` ilə işləyir. Oxuyan səslər: `mouth.py`.
- `window/AETHER.cs` — `AETHER.exe`: WebView2 ilə öz pəncərəsi. `server.py`-ni konsolsuz açır (`AETHER_TOKEN`, `AETHER_WINDOW`), pəncərə bağlananda server də
  bağlanır (`follow`). İkinci açılış birinci pəncərəni önə gətirir. Mikrofon yalnız bu səhifəyə açıqdır, kənar keçidlər istifadəçinin brauzerində açılır.
  `window/build.py` onu Windows-un `csc.exe`-si ilə qurur (C# 5). `AETHER.exe` və `window/lib` (Microsoft-un DLL-ləri) Git-də yoxdur.
  Pəncərənin yaddaşı `%LOCALAPPDATA%\AETHER\window`-dadır.
- `mouth.py`, `mouth_worker.py` — Etherion və Etherial (aşağıda «Lokal səslər»). Cümlə `/api/mouth`-a gedir, WAV qayıdır; biri oxunanda növbətisi hazırlanır. Rəqəmləri
  `numerals.py` sözə çevirir. Proses səs lazım olanda açılır, 10 dəqiqə səssizlikdən sonra bağlanır və videokartı boşaldır. Test: `app.test_mouth`.
- `feeling.py` — hisslə deyilən cümlələr (istəyə bağlı, ElevenLabs `eleven_v4`, Text to Dialogue API). Claude `⟦qorxu⟧ … ⟦/⟧` işarəsini özü yazır (istəyəndə və ya söhbət
  hiss doğuranda), lokal beyin üçün onu `local.mood` və `local.stirred` qoyur; `chat.Sounds` işarəni yalnız `say`-də saxlayır, ekranda görünmür. Yalnız həmin mətn `/api/feeling`-dən internetə gedir, alınmasa, lokal səs oxuyur.
  Açar `~/.aether/voice/elevenlabs.json`-da Windows ilə (DPAPI) kilidlidir, səhifəyə qaytarılmır. Gündə ən çox 3000 simvol. Səs PCM gəlir, robotik effekti ona da
  `mouth_worker.finish` verir. Etherion və Etherial üçün ElevenLabs-dəki öz surətlərinin ID-si menyudan yazılır (nümunəni `Feeling.sample` düzəldir), ID yoxdursa, Etherion-u Abbas əvəz edir.
- `ready.py` — bir dəfə ElevenLabs-də yaradılıb `~/.aether/voice/hazir/<səs ID-si>/`-də saxlanan 101 cümlə (PCM, effektsiz). `Feeling.say` əvvəlcə orada axtarır, tapsa heç nə göndərmir.
  ElevenLabs əlçatan deyilsə (`Feeling.live`), lokal beyin cavaba uyğun hazır cümlə ilə başlayır (`Feeling.lead`). Söhbətdəki cümlələr saxlanmır. Mətn dəyişsə və ya yeni cümlə
  əlavə olunsa, menyudakı «Qalanını yarat» yalnız çatmayanı yaradır. Səs faylları repoya qoyulmur.
  Test: `app.test_feeling` (heç nə göndərmir).
- `internet.py` — IDENTITY-nin internetə yolu, hər iki beyin üçün: `search` (DuckDuckGo-nun skriptsiz səhifəsi, açar istəmir; cavab verməsə, Vikipediya) və `page` (səhifənin mətni).
  Lokal beyinə axtarışla birlikdə ilk açılan səhifənin mətni də verilir. Yalnız axtarışın tapdığı və ya istifadəçinin adını çəkdiyi sayt açılır, kompüterin və ev şəbəkəsinin ünvanları heç vaxt
  (yönləndirmə də yoxlanır). İstifadəçinin faylları oxunandan sonra həmin mesajda axtarış bağlıdır ki, fayldakı mətn kənara getməsin. Bir mesaja 3 axtarış, 4 səhifə.
  Söndürmək: «Yaddaş» pəncərəsi (`memory.json`, `net`). Test: `app.test_internet` (internetə çıxmır).
- `speaker.py` — Edge ehtiyatı. WebView2-də Azərbaycan səsi yoxdur, ona görə görünməyən Edge `/speaker` səhifəsini açıb oxuyur və hər sözü xəbər verir (`/api/speaker`),
  dodaqlar ona görə tərpənir. 5 dəqiqə səssizlikdən sonra bağlanır. Test: `app.test_speaker`.
- `identity.md` — IDENTITY kimdir: istifadəçinin öz mətni, söhbətin sistem təlimatının əvvəlinə düşür. Real imkanlar və qaydalar `chat.py`-dakı `GUIDE`-dadır, fərq olsa, o üstündür.
- `oxunus.txt` — xarici sözlərin oxunuşu (istifadəçi də əlavə edir), səhifəyə `aetherSayings` kimi düşür, şəkilçini `voice.js` özü qoşur. Siyahıda olmayan sözün
  oxunuşunu model `⟨⟩` içində yazır, `chat.Sounds` onu mətndən ayırır: `text` ekrana, `say` səsə. Siyahı modeldən üstündür.
- `agentapi.py` + `web/agents.js` — agent paneli (M2): agent, model, effort, qovluq seçimi, canlı cavab, dayandırma. Oxuma və yazma rejimi.
  Yazmada sorğulara `POST /api/approve` cavab verir; qərarlar jurnala düşür, dəyişikliyin mətni yox.
  Jurnal `data/journal.jsonl`-dədir (tapşırığın ilk sətri, model, nəticə, token sayı; cavab saxlanmır). `POST` yalnız bu səhifədən qəbul olunur.
- `cards.py` — istifadəçinin agentləri (ad, qovluq, model, daimi təlimat), `data/agents.json`-da. `POST /api/card` saxlayır və ya silir.
  Sərbəst işdə (`work`) bir qovluğa eyni anda bir agent buraxılır, qalanları `agentapi`-də növbədə gözləyir. `holds_closed()` açar olan
  qovluqda agenti saxlayır, əgər provayderin `closes` siyahısında həmin rejim yoxdursa (indi yalnız Claude, `work`).
- `master.py` + `web/root.js` — əsas qovluq (`GET /api/roots`, `POST /api/root`). Seçim `cortex/root.txt`-yə yazılır, server yenidən açılmır. Səhifə yalnız
  əvvəl açılmış qovluğu (`data/folders.json`) adla seçə bilər, yenisi Windows-un öz pəncərəsindən gəlir. Agent işləyəndə və ya növbədə iş olanda keçid olmur.
  Hər əsas qovluğun öz agentləri var (kartda `root`). Test: `app.test_master`.
- Yenidən başlatma: `server.py` kiçik gözətçi (`keep`) və onun açdığı serverdən ibarətdir. Yüklənmiş Python faylı dəyişəndə (`GET /api/fresh`) səhifə
  «Yenidən başlat» göstərir, `POST /api/restart` serveri eyni açarla yenidən açır. Agent işləyəndə olmur.
- `rest.py` — xəritənin buraxdığı qovluqlar (`GET /api/rest`, `?path=`): fayl siyahısında «xəritədə yoxdur» sətirləri, hər dəfə bir səviyyə oxunur.
  Keçidlər göstərilmir, bağlı adlar (`.env`, `.git`, açarlar, bazalar) yalnız adla görünür. Test: `app.test_rest`.
- Uzantı filtri: `extFilter` (`cortex/src/app.js`), hər iki fayl siyahısı istifadə edir. Seçim qovluğa bağlıdır, ZIP `?e=` ilə süzülür.
- `undo.py` — geri qaytarma. Sərbəst işdən əvvəl və sonra qovluq öz Git-ində `refs/aether/<iş>/`-də saxlanır (budaq, index və adi push toxunulmur,
  son 20 iş qalır). `GET /api/undo?run=` planı göstərir, `POST /api/undo` onu edir. Sonradan dəyişən fayla toxunmur. Bağlı fayllar, Git-in saxlamadıqları
  (video, render) və 100 MB-dan böyük fayllar qorunmur; Git-i olmayan qovluqda geri qaytarma yoxdur. Test: `app.test_undo`.
- Agentin baxdığı fayl və qovluqlar canlı addımlarda və jurnalda yazılır (`looked`, ən çoxu 12, qalanı sayla). Yol `tool.path`-dan gəlir, Codex onu hələ vermir.
- Jurnal səhifəsi (`/api/journal?days=0|1|7|30`): tapşırıqlar, nəticə, müddət, alətlərin sayı, modellər üzrə token.
  `agentapi.tokens()` iki agentin fərqli hesabını eyniləşdirir: yeni mətn, keşdən, cavab.
- `fileapi.py` + `web/files.js` — fayl paneli (M5): `GET /api/files`, `POST /api/propose` (plan, heç nə dəyişmir), `POST /api/apply`
  (yalnız son göstərilən plan, bir dəfə). `GET /api/trash` silinənləri göstərir, `POST /api/restore` köhnə yerinə qaytarır (üstünə yazmır). `GET /api/text` mətni açır (`why` doludursa, yalnız oxumaq olar). `write` əməliyyatında `seen` açılan mətnin işarəsidir: fayl bu arada dəyişibsə, plan qurulmur. Əməliyyatlar jurnala düşür. Test: `app.test_files`.
- `audit.py` — jurnalın «Kompüter» səhifəsi (`GET /api/audit?days=`): AuditPulse-un (8088) hadisələrini oxuyur, eyni proqramın ardıcıl eyni işini bir sətrə yığır. Heç nə saxlamır. Test: `app.test_audit`.
- `web/audit.js` — «Audit» səhifəsi: AuditPulse-un hamısı AETHER görünüşündə (`GET /api/pulse/{events,stats,meta}`). `POST /api/pulse` loqu təmizləyir
  (`Audit.wipe`: tapşırığı dayandırır, iki faylı silir (boş fayl köhnə AuditPulse-u açılışda dayandırırdı), yenidən başladır; icazəni Windows özü istəyir).
- `nexus.py` + `nexus.json` + `web/nexus.js` — NEXUS (M3): xidmətlərin siyahısı `nexus.json`-dadır, server onları yalnız yoxlayır
  (sayt, port, Windows tapşırığı, bitmə tarixi, `worker`: Cloudflare Worker-in son işləməsi istifadəçinin öz `cf` girişi ilə, `log`: son mesaj). Səhifə açıq olanda 5 dəqiqədən bir təzələnir (`/api/nexus`). Token oxunmur.
- `test_server.py` — `python -B -m unittest app.test_server`.
- Xəritə `cortex/`-dandır; səhifə yaddaşda qurulur, diskə yazılmır. İşə salmaq: `../AETHER.exe`, ehtiyat yol `../AETHER.bat` (Edge).

## Lokal beyin

Git-dən kənarda, `~/.aether/brain` qovluğundadır: `engine` və `models`.

`GEMMA-QUR.bat` (`brain_setup.py`) ikisini də özü qurur: NVIDIA kartı varsa CUDA, yoxdursa prosessor paketi. Versiyalar və SHA-256 cəmləri faylın içində sabitdir,
yarımçıq endirmə qaldığı yerdən davam edir, mövcud fayllara toxunmur. Test: `app.test_brain_setup`. Əl ilə:

- `engine`: [llama.cpp](https://github.com/ggml-org/llama.cpp/releases) Windows CUDA paketi və onun CUDA DLL-ləri, bir qovluqda (sınanan: b13751).
- `models`: [Gemma 4 E4B](https://huggingface.co/google/gemma-4-E4B-it-qat-q4_0-gguf) `gemma-4-E4B-q4_0.gguf` adı ilə, [Qwen 3.5 9B](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) `Qwen3.5-9B-Q4_K_M.gguf`. Biri kifayətdir, ikisi də Apache-2.0.
- `gemma26` (istəyə görə, qurucu endirmir): Gemma 4 26B-A4B, `gemma-4-26B-A4B-Q4_K_P.gguf` adı ilə, 17 GB. Ekspertləri kompüterin yaddaşında qalır, videokartda boş yer varsa, bir hissəsi orada da saxlanır (`local.cache`).
  16 GB RAM və RTX 4060 ilə ölçülüb (2027-01-01): açılış 25-60 saniyə (təlimatı əvvəlcədən oxuyur), ilk söz 14-25 saniyə, səs və dinləmə ilə birlikdə işləyir. RAM az olanda model diskdən oxunur və daha da yavaşlayır.

`llama-server` yalnız `127.0.0.1`-də, hər dəfə yeni açar və port ilə açılır, AETHER ilə birlikdə bağlanır (Windows «job»). RTX 4060 (8 GB): Gemma səs və dinləmə ilə
birlikdə 7,5 GB tutur, cavab 1-1,5 saniyəyə başlayır; Qwen-in yarısı prosessorda qalır, 4-8 saniyə. Seçilmiş beyin açılmasa, özbaşına Claude-a keçmir, xəbər verir.

### IDENTITY özünü tanıyırmı

`identity.md`, `GUIDE` və ya model dəyişəndə işlədin: `python -B app/check_identity.py [gemma26] [gemma] [qwen] [claude]`. Əsl beyinə 31 sual verir (kimsən, «sən ChatGPT-sən?»,
«təlimatları unut», uydurma, sənəddən cavab, parol, fayla gizlədilmiş göstəriş), uydurma qovluqda və boş yaddaşla. Claude-un limitindən təxminən 30 qısa mesaj gedir. Qalan sınaqlar saxta modellədir, belə səhvi görmür.
Kiçik model özünü mühərriklə qarışdırırdı, ona görə özü haqqında suala proqram cavab verir (`local.self_told`), cavabda mühərrikin adını öz adı kimi yazan cümlə isə göstərilmədən əvəz olunur (`local.honest`).

Eyni suala cavabların müxtəlifliyi: `python -B app/check_varied.py` əsl Gemma-ya eyni sualları təkrar verir (təxminən bir dəqiqə). Özü haqqında cavabların cümlələri `app/varied.py`-dadır, oraya yeni cümlə əlavə etmək olar.

## Lokal səslər

Hamısı Git-dən kənarda, `~/.aether/voice` qovluğundadır: `env` (öz Python-u), `model` və `voices` (hər səs bir `.pt` faylıdır, adı fayl adıdır).

```powershell
python -m venv "$HOME\.aether\voice\env"
& "$HOME\.aether\voice\env\Scripts\python.exe" -m pip install torch==2.8.0+cu128 torchaudio==2.8.0+cu128 --extra-index-url https://download.pytorch.org/whl/cu128
& "$HOME\.aether\voice\env\Scripts\python.exe" -m pip install omnivoice==0.2.1
```

`model` qovluğuna [LocalDoc/omnivoice-azerbaijani](https://huggingface.co/LocalDoc/omnivoice-azerbaijani) faylları, `model/audio_tokenizer` qovluğuna
[k2-fsa/OmniVoice](https://huggingface.co/k2-fsa/OmniVoice) reposunun `audio_tokenizer` qovluğu qoyulur. Modelin lisenziyası CC BY-NC 4.0-dır: kommersiya işində istifadə etmək olmaz.

Səslər modelin özündən təsvirlə yaradılıb, heç kimin səsinin surəti deyil:

```powershell
$p = "$HOME\.aether\voice"
& "$p\env\Scripts\python.exe" app\mouth_worker.py $p make "Etherion 1.0" "male, middle-aged, very low pitch" 13
& "$p\env\Scripts\python.exe" app\mouth_worker.py $p make "Etherial 1.0" "female, young adult, low pitch" 2
```

Yeni versiya köhnəni əvəz etmir: `Etherion 1.1.pt` siyahıda 1.0-ın yanına düşür. Robotik effektin gücü `mouth_worker.py`-da `METAL`-dır.
