# AETHER

Windows üçün şəxsi idarə paneli: fayllarınızın 3D xəritəsi, AI agentləri və xidmətlərinizin vəziyyəti bir pəncərədə. Server yalnız `127.0.0.1` ünvanında işləyir.

## Nələr var

- **IDENTITY** — ekranın ortasındakı rəqəmsal baş. Yazdığınızı və ya dediyinizi başa düşür, Azərbaycanca cavab verir.
- **CORTEX** — seçdiyiniz qovluğun 3D xəritəsi: hər fayl bir nöqtədir, əlaqələr kodun və sənədlərin özündən çıxarılır.
- **Agentlər** — Claude və Codex-ə tapşırıq verirsiniz, gedişə baxırsınız, riskli addımları təsdiqləyirsiniz, işi geri qaytara bilirsiniz.
- **Fayl paneli** — köçürmə, ad dəyişmə, mətn redaktəsi və silmə. Hər dəyişiklik əvvəl göstərilir, silinənlər zibildən qayıdır.
- **NEXUS** — saytların, botların, Windows tapşırıqlarının və bitmə tarixlərinin vəziyyəti.
- **Audit** — [AuditPulse](https://github.com/mikayilmovsumzada/AuditPulse) hadisələri: kim, nə vaxt, hansı faylı dəyişib.

## Lazım olanlar

- Windows 11 və Python 3.13. Əsas hissələr üçün əlavə Python paketi lazım deyil.
- Microsoft Edge (Azərbaycan səsləri yalnız ondadır). Edge yoxdursa, Chrome açılır, amma səsli cavab olmur.
- Söhbət və agentlər üçün: Claude Code CLI və ya Codex CLI, öz hesabınızla giriş edilmiş halda.
- Səslə danışmaq üçün (istəyə bağlı): `pip install faster-whisper`. Azərbaycancanı daha dəqiq tanıması üçün [hasan0v/whisper-turbo-az-ct2](https://huggingface.co/hasan0v/whisper-turbo-az-ct2) modelini `data/ear/model` qovluğuna qoyun.
- Audit səhifəsi üçün (istəyə bağlı): AuditPulse.

## İşə salmaq

```powershell
git clone https://github.com/mikayilmovsumzada/AETHER.git
cd AETHER
.\AETHER.bat
```

İlk açılışda AETHER öz qovluğunu göstərir. Başqa qovluq seçmək üçün sol yuxarıda «dəyiş» basın. Bütün əmrlər [EMRLER.txt](EMRLER.txt) faylındadır.

NEXUS-da öz xidmətlərinizi görmək üçün `app/nexus.example.json` faylını `app/nexus.json` adı ilə köçürüb dəyişin.

## Məxfilik

- Açarlar, parollar, `.env` faylları və bazalar bağlıdır: xəritədə yalnız adları görünür, söhbət onları oxumur.
- Mikrofonun səsi kompüterinizdə tanınır və saxlanmır. Səsli cavabın mətni oxunmaq üçün Microsoft-a gedir.
- Söhbətə və agentlərə yazdığınız mətn, onların oxuduğu fayllar seçdiyiniz xidmətə (Claude və ya Codex) göndərilir.

## Sınaqlar

```powershell
python -B -m unittest app.test_server
```

Qalan sınaqlar `app/`, `agents/` və `files/` qovluqlarındadır. Texniki qeydlər: [app/README.md](app/README.md), [agents/README.md](agents/README.md), [files/README.md](files/README.md).

## Lisenziya

Kodu oxumaq və proqramı olduğu kimi pulsuz işlətmək olar. Kodu dəyişmək, yaymaq və ya başqa layihədə istifadə etmək üçün müəllifin yazılı icazəsi lazımdır: [LICENSE](LICENSE). © 2026 Mikayıl Movsumzadə. İçindəki Three.js (MIT) və JetBrains Mono (OFL 1.1) öz lisenziyaları ilə qalır: [licenses](licenses).
