# Resilience Atlas — İki dakikalık final demo (Barcelona serinleme kararı)

Bu metin `docs/FINAL_GOREV_PLANI.md` §6 provasıdır. Sayılar ekrandan okunur; aşağıdakiler bu veri sürümünün
kontrol değerleridir (`docs/TESLIM_REFERANSI.md`).

## Hazırlık

```bash
source .venv/bin/activate
python -m http.server -d web 8080      # çevrimdışı yedek; ana akış için yeterli
# isteğe bağlı: python scripts/serve.py --port 8080 --preload  (canlı motor; şehir paketi olmayan şehirde hazır plan açılır)
# Tarayıcı: http://127.0.0.1:8080/
```

## Akış (2:00)

| Süre | Ekranda | Söylenecek |
|---|---|---|
| 0–20 sn | Ana sayfa: “Beş serinleme noktasını nereye kuralım?” → **Planı karşılaştır** | Ciutat Vella'da nüfusun %95'i beş dakikada resmî serinleme tesisine erişiyor. Dışarıda kalan 4.357 kişiye bakıyoruz; beş nokta bunların %45'ine ulaşıyor. |
| 20–55 sn | Panel, bütçe 3 → 5 | 3 birimde +1.423, 5 birimde +1.976 kişi; iki ek yer. Kalan açık 2.381 kişi hâlâ beş dakikanın dışında. |
| 55–85 sn | Plan: “Isı odaklı” | Bir yer değişir (tabloda “değişir”). Ek erişim 23 kişi azalır, ısı puanı 108 artar. Isı puanı sıcaklık düşüşü değildir. |
| 85–105 sn | **Yazdır (tek sayfa özet)** | Saha incelemesine gidecek beş aday; saat, kapasite ve yetki kontrol kutuları; kaynak tarihi. |
| 105–120 sn | Şehirler → València merkez senaryosu | 30 dk, bütçe 10: öneri, rastgele ve en ucuz eşit (+11,64). Kayıp küçükse yöntem fark yaratmaz. |

Sorulursa: Türkiye örneği için stüdyoda **Manisa → hazır deprem planı** (yöntem etiketi görünür). Öngörü için
Öngörü sayfasında Manisa için 3 aylık sınama gösterilir; bu öngörü yol ve serinleme planlarını değiştirmez.

## Jüri sorarsa

| Soru | Cevap |
|---|---|
| %95 zaten erişiyorsa sorun ne? | Kalan 4.357 kişi. Aynı beş noktayla rastgele seçim 370, en ucuz önce 391, öneri 1.976 kişiye ulaşıyor. |
| Uydu verisi ne değiştiriyor? | Beş yerden birini. 23 kişilik erişimden vazgeçip 108 puan daha fazla ısı önceliği alıyoruz. Bu bir tercih; ekranda ikisi de görünür. |
| Öngörü planı değiştiriyor mu? | Hayır. İzleme ve hazırlık zamanlaması için bağlam; yol ve serinleme sıralamasına girmiyor (`docs/SINYAL_KARAR.md`). |
| València'da neden yalnız 12 kişi? | Ölçü 30 dakikada hastaneye erişim. Merkez senaryoda alternatif yollar var, tek onarım yetiyor. Yüksek etkide sel izindeki yaklaşık 48.600 kişinin yolu uzuyor. |
| İstanbul'da kazanım neden küçük? | Kayıp büyük ölçüde enkaz varsayımından geliyor ve 5 birimlik bütçe bunun %0,7'sini geri kazandırıyor. Bu ekran çözüm değil, bütçenin yetmediğini gösteriyor. |
| Deprem sırası kesin mi? | Hayır. 10 simülasyonun ortalaması; simülasyonlar değişince seçilen yollar değişiyor. Tatbikat örneği. |
| Neden greedy? | Her adımda birim başına en çok ek erişimi seçer ve açıklanabilir. Tam aramanın bittiği 48 gerçek şehir satırında aynı sonucu verdi; büyük örneklerde en iyi sonuç garantisi yok. |
| Harita uygulamasından farkı ne? | Rota vermiyor. Sabit bütçeyle hangi yerin önce inceleneceğini ve kimin dışarıda kaldığını karşılaştırıyor. |
| Belediyeyle denediniz mi? | Hayır. Sonuçlar model tahmini. Saha adımları `docs/PILOT_PROTOKOLU.md` içinde hazır. |

## Söylenmeyecekler

- “Hayat kurtarır”, “kişi korundu”, “tasarruf”, “verimlilik katı” yok. Doğru ifade: *senaryoda ek erişim kazanan tahmini nüfus*.
- Hazır plan “canlı optimizasyon” diye sunulmaz. Vardiya ekranı tatbikat taslağıdır, iş emri değildir.
- Atlasova sentetiktir; yalnız eğitim örneği olarak açılır.

<details><summary>Önceki demo metni (tarihsel)</summary>

# Resilience Atlas — 2 Dakikalık Final Demo Akışı (Öngörü → Hazırlık → Kriz Opsiyonu)

## Sunum Öncesi Hazırlık (10 saniye)

```bash
cd ~/Desktop/Sleepless_Syntax
source .venv/bin/activate
python scripts/serve.py --port 8080 --preload
# Tarayıcıda aç: http://127.0.0.1:8080/
```
*(İnternetsiz/statik yedek gerekirse: `python -m http.server -d web 8080` — tüm sayfalar, TimesFM 2.5 çıktıları, Cape Town simülatörü ve ekip vardiyaları tam çevrimdışı çalışır.)*

---

## Canlı Tıklama ve Konuşma Akışı (2:00)

### 0:00 – 0:20 · Ana Sayfa (`http://127.0.0.1:8080/`)
- **Mesaj:** *"Afeti beklemek pahalıdır. Klasik tahmin araçları sadece 'yağış artıyor' der ama ne yapılacağını söylemez; kriz haritaları ise afet vurduktan sonra devreye girer. Resilience Atlas, öngörü ile afet öncesi hazırlık yatırımını aynı karar motorunda birleştirir."*
- Üstteki **`Canlı Motor Aktif`** rozetini, 5 şehirli canlı **Open-Meteo & USGS Açık Veri İzleme** şeridini ve doğrulanmış etki göstergelerini (**2,2M+ modellenen gerçek nüfus · 62.214 yol düğümü · 138 gerçek senaryo satırının 114'ünde kesin üstünlük**) işaret et.

### 0:20 – 0:55 · Öngörü & Afet Öncesi Hazırlık (`ongoru.html`)
1. **Google TimesFM 2.5+xreg (Manisa Gediz & València Júcar):**
   - Manisa Gediz'de **ERA5 yağış ve ET0 kovaryatlı gerçek `timesfm-2.5-200m-pytorch` koşusunu** göster: 34 kayan başlangıçta **`MAE 5,63 m³/s`** ile hem tek değişkenli TimesFM'i (`7,24`) hem tüm basit taban modelleri (`climatology 5,93`) geçti! 12 aylık öngörüde kış yüksek akış (`Şubat 2027`) ve yaz kuraklık penceresi (`Eylül 2027`) net görünür.
   - `València` sekmesine tıkla: TimesFM+xreg hatayı %49 düşürür (`0,0174` vs `0,0342`), dürüst taban kıyası açıktır; hemen altında **30 gözlenen CHJ Júcar barajı (`%54,4` doluluk)** ve en düşük doluluklu 5 baraj izleme listesi yer alır.
2. **Barcelona 18 Yıllık Gözlem (6.552 gün) & 18 Sahneli Çok Tarihli Uydu:** `≥34,3 °C` yoğun sıcak gün ortalamasının ilk 5 yılda **1,4 gün/yıl**'dan son 5 yılda **4,0 gün/yıl**'a (~3×) çıktığını göster → yaz öncesi 155 belediye kaynaklı resmî serinleme merkezi + 18 sahneli Landsat kalıcı ısı adası (Jaccard kararlılığı) ile 5 yeni serinleme noktası (`+1.976 kişi` · 5 dk yürüme).
3. **Cape Town 26 Yıllık Baraj & Kademeli Eylem Tetikleyicileri:** Sürgüyü `%15` talep tasarrufunda göster → kuraklık stresinde **+19,5 puan rezerv koruması**; tek tıkla `#kuraklik` panelinde 4 kademeli eylem tetikleyicisini aç.

### 0:55 – 1:30 · Canlı Hazırlık Stüdyosu (`plan.html`)
- **Mod 1 · Afet Öncesi Hazırlık (Varsayılan):**
  - Atlasova'da **`İlk Koridoru Güçlendir`** veya koridor chip'ine tıklayıp **`Canlı Hesapla`** de → arka planda Python motoru gerçek zamanlı çalışır, 1× taşkında erişim kaybının **`10.039 → 0`**'a düştüğünü gösterir!
  - Haritada bir hastaneye tıklayarak hastane koruma/kesinti stres testini göster.
- **Mod 2 · Afet Anı Yol & Ekip Vardiyası (Opsiyon):**
  - Üstteki mod anahtarından **`2 · Afet Anı Yol & Ekip (Opsiyon)`** sekmesine geç ve şehir seçiciden **İstanbul**'u seç → *"Önlemlere rağmen afet vurursa, aynı motor sahadaki ekiplerin saatlik yol/enkaz vardiya planını da çıkarır."*

### 1:30 – 2:00 · Gerçek Şehirler + Saha Çıktıları + İş Modeli (`sehirler.html` → `hakkinda.html`)
- `sehirler.html` üzerinde **İstanbul (Mw 7,5 İBB 959 mahalle)** veya **València (CEMS sel)** ekip vardiyasında **`Oynat`**'a bas:
  - İstanbul: `4 ekip × 8 saat`, 16 iş, **`+20.461 kişi`** 15 dk içinde yeniden erişim, **`45.527 kişi-dk`** tasarruf.
  - València: `3 ekip × 8 saat`, 24 iş, **`18.266 kişi-dk`** tasarruf.
- Düzenlenebilir **Maliyet & ROI Kartını** ve tek tıkla **`Vardiya Emri Yazdır / PDF` · `QGIS GeoJSON` · `Saha CSV`** düğmelerini göster.
- Kapanış: *"Açık çekirdekli, 505+ otomatik testli, çevrimdışı çalışabilen, belediye ve AKOM'ların yarın pilot kurabileceği bir Afet Öncesi Öngörü ve Hazırlık Platformu."*

</details>
