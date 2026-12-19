# Resilience Atlas — 2 Dakikalık Demo Provası ve Yedek Plan

> Referans: `docs/URUN_PLANI.md` §0.3 ("Gösterim sırası") ve `MVP.md` §10.

## Hazırlık (sunumdan 5 dk önce)

```bash
cd ~/Desktop/Sleepless_Syntax
python -m http.server -d web 8080
# Tarayıcıda aç: http://localhost:8080/
```
(8000 portu bu makinede başka uygulamada; `8080` kullanın.)

Tarayıcıda otomatik olarak **Atlasova prototipi · sentetik** ve **A1 Sel · Orta (referans · seri darboğaz)** sekmesi açılır.

---

## Canlı tıklama sırası (2:00)

### 0:00 – 0:45 · Atlasova sentetik omurgası (`http://localhost:8080/`)
1. **0:00–0:10 · Ne hesaplıyoruz?** Üstteki açılış şeridini göster: *"Afet senaryolarında hastane, su ve serinleme erişiminin nerede değiştiğini görün; aynı bütçeyle müdahaleleri karşılaştırın."* Mor `SENTETİK GÖSTERİM` şeridini özellikle vurgula.
2. **0:10–0:22 · Seri darboğaz & bütçe değişimi:**
   - Başlangıçta `Bütçe = 3`, `Eşik = 10 dk`: afet öncesi **33.422** → sel sonrası **23.383** (kayıp **10.039**) → plan sonrası **33.422** (`+10.039` kişi, 2 segment birlikte açılır).
   - `Bütçe` seçicisini **1 birim** yap → kazanç **+0** olur (tek segment onarımı seri darboğazı çözmez!). Tekrar **3 birim** yap → **+10.039** geri gelir.
3. **0:22–0:35 · İlk müdahaleyi aç + varyant değiştir:**
   - Yol haritasındaki **1. adım (`Kuzey Köprüsü onarımı`)** satırına tıkla → harita köprüye yaklaşır, mor renkle vurgular ve açılır pencereyi gösterir.
   - Varyant çubuğundan **`Çok kötü · stres`** düğmesine bas → `Nehir Ovası Sağlık Tesisi (ATL_HOSP_OVA)` devre dışı kalır, kayıp **18.418**'e çıkar; `Bütçe 2 → 5` değişiminde `+8.379 → +18.418` sıçramasını göster.
4. **0:35–0:45 · Neden bu düzey? & Önlem + 2× Stres Testi (A2):**
   - **`Neden bu düzey? · senaryo dayanak kartı`** veya **`Nasıl hesaplandı? · yöntem kaydı (4 durak)`** panelini aç.
   - **`Önlem + 2× stres testi ↓`** düğmesine bas: `1×` taşkında **Kuzey geçidi yükseltildi** kaybı **0**'a indirir (`+10.039`); `2×` taşkında yalnız Kuzey geçidi **8.379** artık kayıp bırakır, **Kuzey geçidi + hastane bariyeri** ise 2× taşkında bile kaybı **0**'a (`+18.418`) indirir. (Canlı sürgü ve özel segment seçimi için ayrıca `streamlit run app.py` → **`Ne Olursa? (Stres Testi)`** sekmesi hazırdır.)

### 0:45 – 1:30 · Gerçek şehirlerden kanıt (`#kanit`)
5. **0:45–0:55:** Üst sekmeden **`Gerçek şehirlerden kanıt`** (`#kanit`) sayfasına tıkla.
6. **0:55–1:12 · Üç gerçek şehir koşusu:**
   - **València · 2024 seli** (`Etkileşimli koşu hazır`): CEMS EMSR773 AOI03 + WorldPop 2025 + OSM; 30 dk eşikte bütçe `5 → 10` ile `+37.547 → +38.449` ek erişim.
   - **Manisa · parametrik deprem** (`Etkileşimli koşu hazır`): M6,5 Manisa Fayı, 30 dk, bütçe `5 → 10` ile `+670 → +1.590`; kuraklık yalnız yağış (`DEGRADED`) ve alarm `"hesaplanamadı"`.
   - **İstanbul · 39 ilçe İBB bina stoğu + Kadıköy–Üsküdar pilotu** (`Etkileşimli koşu hazır`): 39/39 ilçe İBB bina katı (`1–4 / 5–9 / 9–19 kat`) & 1980 öncesi haritası; Kadıköy–Üsküdar (54/54 mahalle) gerçek haritasında **Mw 7,5 İBB bina katı & yaşı dahil** ile **yalnız yol/köprü GMPE** tek tıkla kıyaslanır.
7. **1:12–1:30 · Diğer 5 şehir kanıt kartı (tek bakışta):**
   - **Cape Town · kuraklık** (`Zaman serisi sınaması`): 2000–2026 (316 ay) gerçek Big-6 baraj doluluğunda baseline sınaması (`persistence_seasonal` 36 ay MAE 4,65 puan; 108 ayda %76,2 alarm yakalama; TimesFM devri ayrı).
   - **Barcelona · sıcak**: El Raval X4 2025-08-14/15/16 (`35,5 / 31,4 / 37,3 °C`) ve ASPB `34,3 / 36,3 °C` eşikleri doğrulandı; serinleme CSV'si 403 olduğu için tesis verisi bekleniyor.
   - **Noto · Buffalo · Kahramanmaraş** (`Kaynak kartı`): gerçek USGS M7,5 Noto ShakeMap (`load_shakemap()` testli), NOAA Buffalo Aralık 2022 (56,6 cm günlük kar / 69 cm kar kalınlığı), Copernicus EMSR648. Sahte sonuç yok.

### 1:30 – 2:00 · Kaynaktan karara ve Şehir eylem planı
8. **1:30–1:45 · València haritası:** València kartında **`València haritasını ve eylem planını aç`** düğmesine tıkla → haritada taşkın alanı, kapalı yollar ve ilk onarımı (`Avinguda del País Valencià`) göster; bütçeyi `5 → 10` yap (`+37.547 → +38.449`).
9. **1:45–2:00 · Eylem planı ve tutarlılık:**
   - **`Şehir eylem planı`** (`#eylem`) sekmesine geç → aynı bütçe/eşikle aynı ilk adım ve toplam erişim görünür; València kuraklık satırında **`Alarm zamanı hesaplanamadı (baraj doluluk verisi yok)`** açıkça yazılıdır.
   - (Vakit kalırsa) Şehir seçiciden **Manisa Merkez → Kuraklık ve su** aç, **Ulupark (`mns_wp01`)** adımına tıkla → haritada konumuyla odaklanır.

---

## Yedek Planlar (Canlı Sunum Risklerine Karşı)

| Risk | Otomatik / Hazır Yedek |
|---|---|
| **İnternet koparsa / CDN erişilemezse** | Tüm veri `web/public/data/` altında yereldir. `index.html` CDN Leaflet açılmazsa otomatik olarak `web/vendor/leaflet/` yerel kopyasını yükler. |
| **OSM altlık harita karoları (tile) gelmezse** | Vektör katmanları (taşkın alanı, yollar, köprüler, hastaneler, seçili adım) altlıksız olarak Leaflet üzerinde (veya Leaflet de yoksa yerleşik SVG harita ile) tam işlevsel çizilir. |
| **Canlı tarayıcı/sunucu aksarsa** | `reports/screens/` altında masaüstü ve 390 px mobil doğrulanmış ekran görüntüleri (Atlasova, València, Manisa, Kanıt kartları) hazırdır; sunum öncesi 2 dk yerel ekran kaydı alınır. |
| **Ekip arkadaşının TimesFM veya Barcelona çıktısı gecikirse** | Mevcut doğrulanmış paketler kendi başına eksiksizdir; TimesFM satırı gizli kalır, Barcelona El Raval + ASPB kanıt kartıyla sunulur. |
