# Teslim referansı (A01–A04)

**Durum:** Bu belge `docs/FINAL_GOREV_PLANI.md` A paketinin kaydıdır. Sayılar `web/public/data/` altındaki
hesap çıktılarından okunur ve `tests/test_final_reference.py` ile her test koşusunda yeniden doğrulanır.
Bunlar bu sürümün kontrol değerleridir; uygulamaya gömülü sabit değildir.

## A01 — Teslim sürümü ve şehir kapsamı

| Alan | Değer |
|---|---|
| Teslim dalı | `feature/final-plan` (taban `main` `7eb50b0`) |
| İnceleme tabanı (plan) | `47c6591` |
| Veri paketi | `web/public/data/` (dışa aktarım tarihi her JSON'un `generated_at` alanında; Barcelona B3 `2026-12-19`) |
| Kod dondurma / teslim | 20 Aralık 2026, 09.00 / 12.00 (Europe/Istanbul) |

Şehir bazında işlem türleri. **Hazır** = repoda ön-hesaplanmış `plans.json`; **canlı** = `scripts/serve.py`
ile Python motorunun yeniden hesabı (şehir paketi `data/processed/<şehir>/` gerektirir); **sentetik** =
gerçek şehir olmayan gösterim; **kullanılamaz** = veri yok.

| Şehir | Tür | Hazır | Canlı | Kullanılamaz |
|---|---|---|---|---|
| Barcelona · Ciutat Vella | Gerçek veri, senaryo | Isı/serinleme (resmî kayıt + OSM proxy), yeşillendirme | Yok (canlı motor desteklemiyor) | Sel, deprem, kuraklık |
| València güneyi | Gerçek veri, retrospektif senaryo | Sel (CEMS orta/düşük/yüksek), hastane dışı duyarlılığı | Yalnız `data/processed/valencia_south/` tam paketi varsa | Deprem |
| Manisa merkez | Gerçek veri, “olursa” senaryosu | Deprem (M5,4 / M6,5 / M6,8), ısı, kuraklık (DEGRADED) | Yalnız şehir paketi varsa; deprem için ayrı **canlı eşik modeli** | Sel |
| İstanbul · Kadıköy–Üsküdar | Gerçek veri, “olursa” senaryosu | Deprem (Mw 7,5), ısı, kuraklık (DEGRADED) | Yalnız şehir paketi varsa; deprem için ayrı **canlı eşik modeli** | Sel, yeşillendirme |
| Cape Town | Gözlem serisi | Kuraklık sınaması ve rezerv politikası | Politika simülasyonu (varsayımsal tasarruf katsayısı) | Ağ erişimi |
| Atlasova | **SENTETİK** | Tüm afetler | `data/fixtures/atlasova` ile her kurulumda | — |

Temiz kopyada `data/processed/` altında yalnız `valencia_south/climate_facilities.geojson` vardır; Manisa,
İstanbul ve València ağ paketleri yoktur. Bu durumda `/api/health` bu şehirleri `missing_package_cities`
listesinde döner, `/api/plan/live` 409 verir ve arayüz hazır planı gösterir (B10).

## A02 — Barcelona resmî kayıt senaryosu (5 dk, 0/3/5 birim)

Kaynak: `web/public/data/barcelona_ciutat_vella/scenarios/heat/registry/results.json` (panel ekranı) ve aynı
koşudan türetilen `plans.json` (nüfus planları). Test, iki dosyanın ortak planlarda aynı sayıyı taşıdığını
doğrular.

| Amaç | Bütçe | Ek erişim, tahmini kişi | Referans ısı puanı kazanımı |
|---|---:|---:|---:|
| Nüfus | 0 | 0 | 0 |
| Nüfus | 3 | 1.423,41 | 1.828,89 |
| Nüfus | 5 | 1.975,79 | 2.538,71 |
| Isı | 5 | 1.952,43 | 2.647,11 |

5 birim nüfus planında erişen 79.641,29 → 81.617,08 kişi; 2.381,35 kişi beş dakika eşiğinin dışında kalır.
Rastgele (10 seed) ortalaması +369,74, en ucuz önce +391,01. Bütün adaylar 1 birim olduğundan “en ucuz önce”
eşit maliyette kimlik sırası kullanır; fiyat avantajı değildir. Isı hedefine geçişte bir aday değişir
(`osm_relation_21213760` → `osm_relation_1714642`): −23,37 kişi, +108,40 referans ısı puanı. Isı puanı
sıcaklık düşüşü veya kişi sayısı değildir.

## A03 — Manisa M6,5, 30 dk, 10 birim, 1× stres, ek önlem yok

| Yöntem | Başlangıç kaybı (kişi) | Ek erişim (kişi) | Maliyet tanımı | Durum |
|---|---:|---:|---|---|
| Hazır deprem planı (`plans.json`) | 5.312,46 | +1.589,80 | Yol grubu başına senaryo birimi; 32 adaylık ortak kısa liste (4.196 segmentten) | Bu repoda yeniden üretildi (test) |
| Canlı eşik modeli (`/api/plan/live`) | ölçülmedi | +2.502 (dış değerlendirme, `47c6591`) | Kenar uzunluğu / 1000, en az 0,5 birim | Bu ortamda yeniden üretilemedi: Manisa şehir paketi yok |

Fark neden oluşur: hazır plan, kırılganlık gerçekleşmelerinin ortalama etkisini ve beklenen etki kısa
listesini kullanır. Canlı model ise segmentleri tek bir eşikle böler (kapanma olasılığı ≥ %35 kapalı,
%20–35 arası 2,5× yavaş). Başlangıç kaybı ve onarım maliyeti farklı tanımlandığı için iki sayı aynı soruya
cevap değildir. Bu yüzden stüdyoda Manisa ve İstanbul için varsayılan hazır plandır; canlı sonuç ayrı adla
gösterilir (B01). Ekip, şehir paketiyle canlı koşuyu tekrarlayıp kaybı bu tabloya eklemelidir.

## A04 — València merkez ve yüksek etki (30 dk, bütçe 10)

| Senaryo | Öneri | En ucuz önce | Rastgele (10 seed) | Not |
|---|---:|---:|---:|---|
| Merkez (`cems_emsr773_aoi03_gra_v2_medium`) | +11,64 | +11,64 | +11,64 | Eşit: tek onarım yeter, tam arama da aynı (+11,64) |
| Yüksek etki (`cems_emsr773_aoi03_gra_v2_high`) | +335,49 | +128,28 | +83,46 | Öneri ayrışıyor; tam arama aday sayısı nedeniyle çalıştırılmadı |
