# AETHER

Windows üçün şəxsi idarə paneli: fayllarınızın 3D xəritəsi, AI agentləri və xidmətlərinizin vəziyyəti bir pəncərədə. Server yalnız `127.0.0.1` ünvanında işləyir.

## Nələr var

- **IDENTITY** — ekranın ortasındakı rəqəmsal baş. Bu kompüterdəki açıq modellə və ya Claude ilə düşünür, seçim sizindir. Yazdığınızı və ya dediyinizi başa düşür, Azərbaycanca cavab verir. Vacib olanı yadda saxlayır, vaxtında xatırladır və nəsə baş verəndə ilk sözü özü deyir.
- **CORTEX** — seçdiyiniz qovluğun 3D xəritəsi: hər fayl bir nöqtədir, əlaqələr kodun və sənədlərin özündən çıxarılır.
- **Agentlər** — Claude və Codex-ə tapşırıq verirsiniz, gedişə baxırsınız, riskli addımları təsdiqləyirsiniz, işi geri qaytara bilirsiniz.
- **Media pleyer** — xəritədən açılan video, səs və şəkillər AETHER-in öz pəncərəsində göstərilir, qovluqdakı növbəti fayla keçmək olur.
- **Fayl paneli** — köçürmə, ad dəyişmə, mətn redaktəsi və silmə. Hər dəyişiklik əvvəl göstərilir, silinənlər zibildən qayıdır.
- **NEXUS** — saytların, botların, Windows tapşırıqlarının və bitmə tarixlərinin vəziyyəti.
- **Audit** — [AuditPulse](https://github.com/mikayilmovsumzada/AuditPulse) hadisələri: kim, nə vaxt, hansı faylı dəyişib.

## Lazım olanlar

- Windows 11 və Python 3.13. Əsas hissələr üçün əlavə Python paketi lazım deyil.
- Səsli cavab üçün iki yoldan biri. Heç biri yoxdursa, AETHER yalnız yazı ilə cavab verir:
  - Etherion və Etherial: AETHER-in öz səsləri, bu kompüterdə hazırlanır, internet istəmir. NVIDIA videokartı (8 GB) və təxminən 10 GB yer lazımdır. Qurmaq: [app/README.md](app/README.md#lokal-səslər).
  - Microsoft Edge: Babək və Banu səsləri. AETHER onu arxada görünmədən işlədir, internet lazımdır. Lokal səs açılmayanda da ehtiyat budur.
- Söhbət üçün iki yoldan biri: bu kompüterdəki Gemma 4 və ya Qwen 3.5 modeli (pulsuzdur, abunəlik və internet istəmir, NVIDIA kartı ilə rahat işləyir; Gemma-nı `GEMMA-QUR.bat` qurur, əl ilə qurmaq: [app/README.md](app/README.md#lokal-beyin)), ya da Claude Code CLI.
- Agentlər üçün: Claude Code CLI və ya Codex CLI, öz hesabınızla giriş edilmiş halda.
- Səslə danışmaq üçün (istəyə bağlı): `pip install faster-whisper`. Azərbaycancanı daha dəqiq tanıması üçün [hasan0v/whisper-turbo-az-ct2](https://huggingface.co/hasan0v/whisper-turbo-az-ct2) modelini `data/ear/model` qovluğuna qoyun.
- Audit səhifəsi üçün (istəyə bağlı): AuditPulse.

## İşə salmaq

```powershell
git clone https://github.com/mikayilmovsumzada/AETHER.git
cd AETHER
.\AETHER.bat
```

Claude və ya Codex abunəliyiniz yoxdursa, əvvəl `GEMMA-QUR.bat` faylını iki dəfə klikləyin: söhbət üçün lazım olan mühərriki və Gemma 4 modelini (cəmi 5-6 GB) endirib yerinə qoyur. Agentlər isə yalnız Claude Code və ya Codex ilə işləyir.

`AETHER.bat` AETHER-i Edge pəncərəsində açır. Öz pəncərəsi olan `AETHER.exe` üçün:

1. NuGet-dən [Microsoft.Web.WebView2](https://www.nuget.org/packages/Microsoft.Web.WebView2) paketini endirin (ZIP kimi açılır), `Microsoft.Web.WebView2.Core.dll`, `Microsoft.Web.WebView2.WinForms.dll` (`lib/net4…`) və `WebView2Loader.dll` (`runtimes/win-x64/native`) fayllarını `app/window/lib` qovluğuna qoyun.
2. `python app/window/build.py` proqramı Windows-un öz kompilyatoru ilə qurur.
3. `.\app\window\shortcuts.ps1` masaüstünə və Start menyusuna ikon qoyur.

İlk açılışda AETHER öz qovluğunu göstərir. Başqa qovluq seçmək üçün sol yuxarıda «dəyiş» basın. Bütün əmrlər [EMRLER.txt](EMRLER.txt) faylındadır.

NEXUS-da öz xidmətlərinizi görmək üçün `app/nexus.example.json` faylını `app/nexus.json` adı ilə köçürüb dəyişin.

## Məxfilik

- Açarlar, parollar, `.env` faylları və bazalar bağlıdır: xəritədə yalnız adları görünür, söhbət onları oxumur.
- Mikrofonun səsi kompüterinizdə tanınır və saxlanmır. Cavabı Etherion və ya Etherial oxuyanda mətn kompüterdən çıxmır, Edge səsləri oxuyanda isə Microsoft-a gedir. Öz ElevenLabs açarınızı qoşsanız, yalnız hisslə deyilən cümlələrin mətni ElevenLabs-ə göndərilir.
- IDENTITY-nin yaddaşı (qeydlər, xatırlatmalar, son söhbət) yalnız kompüterinizdəki `data/memory.json` faylındadır. «Yaddaş» pəncərəsində hamısını görür və silirsiniz. Beyin Claude seçilibsə, söhbət zamanı bu qeydlər də ona gedir.
- Sual tələb edəndə IDENTITY internetdə axtarır: axtarış sözləri DuckDuckGo-ya (cavab verməsə, Vikipediyaya) gedir, tapılan səhifə isə öz saytından oxunur. Mənbələr cavabın altında görünür. «Yaddaş» pəncərəsində söndürmək olar.
- Lokal beyin seçiləndə, internet axtarışının sözlərindən başqa, söhbət kompüterdən çıxmır. Beyin Claude olanda söhbət, agentlərə yazdığınız mətn və onların oxuduğu fayllar isə həmişə seçdiyiniz xidmətə (Claude və ya Codex) göndərilir.

## Sınaqlar

```powershell
python -B -m unittest app.test_server
```

Qalan sınaqlar `app/`, `agents/` və `files/` qovluqlarındadır. Texniki qeydlər: [app/README.md](app/README.md), [agents/README.md](agents/README.md), [files/README.md](files/README.md).

## Lisenziya

Kodu oxumaq və proqramı olduğu kimi pulsuz işlətmək olar. Kodu dəyişmək, yaymaq və ya başqa layihədə istifadə etmək üçün müəllifin yazılı icazəsi lazımdır: [LICENSE](LICENSE). © 2026 Mikayıl Mövsümzadə. İçindəki Three.js (MIT) və JetBrains Mono (OFL 1.1) öz lisenziyaları ilə qalır: [licenses](licenses).
