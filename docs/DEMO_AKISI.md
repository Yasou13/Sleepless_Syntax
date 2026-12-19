# Resilience Atlas — 2 Dakikalık Demo Provası ve Yedek Plan

> Referans: `docs/URUN_PLANI.md` §0.3 ("Gösterim sırası") ve `MVP.md` §10.

## Hazırlık (sunumdan 5 dk önce)

```bash
cd ~/Desktop/Sleepless_Syntax
python -m http.server -d web 8080
# Web sitesi: http://localhost:8080/ (Ana sayfa → Atlasova → Gerçek şehirler)
# Ayrıntılı panel (aşağıdaki tıklama sırası): http://localhost:8080/panel.html
```
(8000 portu bu makinede başka uygulamada; `8080` kullanın.)

Tarayıcıda otomatik olarak **Atlasova prototipi · sentetik** ve **A1 Sel · Orta (referans · seri darboğaz)** sekmesi açılır.

---

## Canlı tıklama sırası (2:00)

### 0:00 – 0:45 · Atlasova sentetik omurgası (`http://localhost:8080/panel.html`)
1. **0:00–0:10 · Ne hesaplıyoruz?** İlk ziyarette rehber tek satırlık şerit olarak daraltılmış açılır; böylece harita ve üst KPI'lar 1280×800 ekranda kaydırmadan görünür. Gerekirse **`Rehberi aç`** ile 5 adımı açın. Mor `SENTETİK GÖSTERİM` şeridini özellikle vurgula.
2. **0:10–0:22 · Seri darboğaz & bütçe değişimi:**
   - Başlangıçta `Bütçe = 4`, `Eşik = 10 dk` (sentetik maliyet tablosu: köprü = 3, yaklaşım = 1, sokak = 1): afet öncesi **33.422** → sel sonrası **23.383** (kayıp **10.039**) → plan sonrası **33.422** (`+10.039` kişi, `ATL-S001` Kuzey Köprüsü + `ATL-S002` Yaklaşım Yolu birlikte `pair_1` olarak açılır; tam arama ile fark **%0,0**).
   - `Bütçe` seçicisini **2 birim** yap → kazanç **+0** olur (tek segment veya ucuz iç sokak onarımı seri darboğazı çözmez!). Tekrar **4 birim** yap → **+10.039** geri gelir (aynı bütçede "en ucuz önce" ve 10 tohumlu rastgele ortalaması **0**).
3. **0:22–0:35 · İlk müdahaleyi aç + varyant değiştir:**
   - Yol haritasındaki **1. adım (`Kuzey Köprüsü onarımı`)** satırına tıkla → harita köprüye yaklaşır, mor renkle vurgular ve açılır pencereyi gösterir.
   - Varyant çubuğundan **`Çok kötü · stres`** düğmesine bas → `Nehir Ovası Sağlık Tesisi (ATL_HOSP_OVA)` senaryo varsayımıyla devre dışı kalır, kayıp **18.418**'e çıkar; `Bütçe 4 → 8` değişiminde `+10.039 → +18.418` sıçramasını (ikili ileri bakışın her bütçede tam arama optimumunu yakaladığını) göster.
4. **0:35–0:45 · Neden bu düzey? & Önlem + 2× Stres Testi (A2):**
   - **`Neden bu düzey? · senaryo dayanak kartı`** (sentetik maliyet tablosu dahil) veya **`Nasıl hesaplandı? · yöntem kaydı (4 durak)`** panelini aç.
   - **`Önlem + 2× stres testi ↓`** düğmesine bas: `1×` taşkında **Kuzey geçidi yükseltildi** kaybı **0**'a indirir (`+10.039`); `2×` taşkında yalnız Kuzey geçidi **8.379** artık kayıp bırakır, **Kuzey geçidi + hastane bariyeri** ise 2× taşkında bile kaybı **0**'a (`+18.418`) indirir. (Canlı sürgü ve özel segment seçimi için ayrıca `streamlit run app.py` → **`Ne Olursa? (Stres Testi)`** sekmesi hazırdır.)

### 0:45 – 1:30 · Gerçek şehirlerden kanıt (`#kanit`)
5. **0:45–0:55:** Üst sekmeden **`Gerçek şehirlerden kanıt`** (`#kanit`) sayfasına tıkla (mor sentetik bant bu sayfada otomatik gizlenir; her kart kendi tür rozetini ve veri güncelliğini taşır).
6. **0:55–1:12 · Üç gerçek şehir koşusu:**
   - **València · 2024 seli** (`Etkileşimli koşu hazır`): CEMS EMSR773 AOI03 `damage_gra` + resmî hastaneler + WorldPop 2025 + OSM. Merkez rekonstrüksiyonda 30 dk kayıp `12` kişi; ihtiyatlı stres testinde `641` kişi (15 dk'da `2.951`, bütçe 10 ile `+2.275`). Vurucu çıktı: `3 ekip × 8 saat` vardiya çizelgesi, `24 iş`, `18.266 kişi-dk` tasarruf.
   - **Manisa · parametrik deprem** (`Etkileşimli koşu hazır`): M6,5 Manisa Fayı, 30 dk, bütçe `5 → 10` ile `+670 → +1.590`; kuraklık yalnız yağış (`DEGRADED`) ve alarm `"hesaplanamadı"`.
   - **İstanbul · 39 ilçe İBB bina stoğu + Kadıköy–Üsküdar pilotu** (`Etkileşimli koşu hazır`): 39/39 ilçe İBB bina katı (`1–4 / 5–9 / 9–19 kat`) & 1980 öncesi haritası; Kadıköy–Üsküdar (54/54 mahalle) gerçek haritasında **Mw 7,5 İBB bina katı & yaşı dahil** ile **yalnız yol/köprü GMPE** tek tıkla kıyaslanır.
7. **1:12–1:30 · Diğer 5 şehir kanıt kartı (tek bakışta):**
   - **Cape Town · kuraklık** (`Zaman serisi sınaması`): 2000–2026 (316 ay) gerçek Big-6 baraj doluluğunda baseline sınaması (`persistence_seasonal` 36 ay MAE 4,65 puan; 108 ayda %76,2 alarm yakalama; TimesFM devri ayrı).
   - **Barcelona · sıcak**: Landsat 9 LST/NDVI yüzey ısı adası (15 Ağustos 2025 geçişi, `28,5–44,8 °C` yüzey sıcaklığı), El Raval X4 2025-08-14/15/16 (`35,5 / 31,4 / 37,3 °C`) ve ASPB `34,3 / 36,3 °C` eşikleri; serinleme noktaları OSM park/meydan vekili (resmî sığınak değil). 5 dk yürüme, bütçe 5 ile `+12.979` kişi.
   - **Noto · Buffalo · Kahramanmaraş** (`Kaynak kartı`): gerçek USGS M7,5 Noto ShakeMap (`load_shakemap()` testli), NOAA Buffalo Aralık 2022 (56,6 cm günlük kar / 69 cm kar kalınlığı), Copernicus EMSR648. Sahte sonuç yok.

### 1:30 – 2:00 · Kaynaktan karara ve Şehir eylem planı
8. **1:30–1:45 · València: ekip vardiyası ve adım adım simülasyon:** Sitede **Gerçek şehirler** sayfasında València seçili açılır (yüksek etki · ihtiyatlı stres testi, 30 dk). Önce `Sel sonrası`na geç: kayıp `641`. **Süre eşiği**ni `15 dk` yap: kayıp `2.951`; bütçeyi `10` yap: `+2.275`. **Senaryo**yu `Merkez` yap: kayıp yalnız `12` ("kanıta dayalı rekonstrüksiyon budur, stres testi ihtiyatlı üst sınırdır"). Sonra aşağıdaki **Ekip vardiyası** bloğunda `Oynat`a bas: `3 ekip × 8 saat`, `24 iş`; haritada biten işler yeşil, sürenler mor yanar; sonunda `18.266 kişi-dk` yol süresi tasarrufu. Aynı veri panelde (`València haritasını ve ekip planını aç`) tablo olarak da var.
   - **Barcelona (isteğe bağlı, 15 sn):** Aynı sayfada `Barcelona`yı seç → `Yüzey sıcaklığı` → `Öncelik` → `Yeni noktalar`; 3B görünümde sütun yüksekliği uydu yüzey sıcaklığıdır. "LST hava sıcaklığı değildir" cümlesini söyle.
9. **1:45–2:00 · Eylem planı, Yöntem başarısı ve tutarlılık:**
   - **`Şehir eylem planı`** (`#eylem`) sekmesine geç → aynı bütçe/eşikle aynı ilk adım ve toplam erişim görünür; València kuraklık satırında **`Alarm zamanı hesaplanamadı (baraj doluluk verisi yok)`** açıkça yazılıdır.
   - (Vakit kalırsa) **`Veri ve yöntem`** (`#kaynaklar`) altında **Yöntem başarısı** tablosunu (model içi kıyas notuyla) gösterin veya **Manisa Merkez → Kuraklık ve su** açıp **Ulupark (`mns_wp01`)** adımına tıklayın.

---

## Yedek Planlar (Canlı Sunum Risklerine Karşı)

| Risk | Otomatik / Hazır Yedek |
|---|---|
| **İnternet koparsa / CDN erişilemezse** | Tüm veri `web/public/data/` altında yereldir. `index.html` CDN Leaflet açılmazsa otomatik olarak `web/vendor/leaflet/` yerel kopyasını yükler. |
| **OSM altlık harita karoları (tile) gelmezse** | Vektör katmanları (taşkın alanı, yollar, köprüler, hastaneler, seçili adım) altlıksız olarak Leaflet üzerinde (veya Leaflet de yoksa yerleşik SVG harita ile) tam işlevsel çizilir. |
| **Canlı tarayıcı/sunucu aksarsa** | `reports/screens/` altında masaüstü ve 390 px mobil doğrulanmış ekran görüntüleri (Atlasova, València, Manisa, Kanıt kartları) hazırdır; sunum öncesi 2 dk yerel ekran kaydı alınır. |
| **Ekip arkadaşının TimesFM veya Barcelona çıktısı gecikirse** | Mevcut doğrulanmış paketler kendi başına eksiksizdir; TimesFM satırı gizli kalır, Barcelona El Raval + ASPB kanıt kartıyla sunulur. |
