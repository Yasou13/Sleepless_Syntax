# Resilience Atlas — teslim planı

Kaynak: `MVP.md`, güncel `origin/main` (`7b3c5ff`) ve mevcut gerçek veri raporları.

## Amaç

Bir şehir ve seçilmiş afet senaryosu için veri kaynağı belli, tekrar üretilebilir erişim hesabı ve bütçe adımlarına ayrılmış bir eylem planı göstermek. Her şehir/tehlike modülünü zorla `READY` yapmak hedef değil; kanıtlanmayan veri `MISSING` veya `DEGRADED` kalır.

## Şu anki başlangıç noktası

- Main’de València için gerçek WorldPop/OSM/Copernicus verisiyle sel paketi, optimizer çıktısı ve web export mevcut.
- Main’in 20 Aralık gerçek koşu raporu València selini çalışmış gösteriyor. Isı üniform ağırlıkla `DEGRADED`; kuraklık baraj serisi olmadan sınırlı; deprem ve yeşillendirme gerçek girdileri eksik.
- Main’de Manisa deprem kataloğu ve su serisi okuyucuları ile testler var. Sentetik test fixture’ları gerçek Manisa verisi değildir. Şehir paketi ve gerçek deprem kataloğu henüz üretilmemiş.
- `reports/readiness/*.json` tarihleri koşu raporundan eski olabilir. Önce aynı veri durumu üzerinden yeniden üretilmeleri gerekir.
- Mevcut çalışma dalı `feature/climate-dashboard`, güncel `origin/main`’in 9 commit gerisinde ve 5 commit önünde. Bu plan main’e push/PR/merge içermez.

## Karar ve kapsam

1. İlk tamamlanacak dikey akış València’dır: şehir verisi → CEMS sel senaryosu → erişim kaybı → eşit koşullu müdahale kıyası → web eylem planı.
2. València akışı tek kaynaktan tutarlı biçimde üretildikten sonra ısı ve kuraklık girdileri iyileştirilir.
3. Manisa ikinci şehir olarak bundan sonra tamamlanır. Mevcut config’teki AOI ekipçe onaylanmadan sonuçlar kesin Manisa merkezi kapsamı diye sunulmaz.
4. Yeni risk modülü, yeni şehir veya görsel cilası; önceki kabul kapısı geçmeden başlanmaz.
5. TimesFM, LST/NDVI, baraj serisi ve resmî tesis durumu gibi opsiyonel/erişimi belirsiz veriler için sınırlı bir edinme denemesi yapılır. Erişim sağlanmazsa var olan baseline ve açık `MISSING/DEGRADED` açıklamasıyla teslim edilir.

## İş sırası

### Aşama 0 — Dalı güncel main ile hizala

**İş:** Güncel `origin/main` değişikliklerini mevcut özellik dalına kontrollü al; çakışmalarda kod ve üretilmiş verinin sahipliğini ayır. Yerel `data/raw` ve `data/processed` dosyalarını commit etme.

**Kabul:** Main’deki PR #12, #13, #14 değişiklikleri dalda bulunur; çalışma ağacı ve dal farkı kaydedilir; test paketi geçer.

**Bağımlılık:** Yok. Tüm sonraki işler bunun üstünde.

### Aşama 1 — València için tek doğru koşu üret

**İş:** Mevcut şehir paketinin manifest/checksum ve QC’sini doğrula. Aynı paketten `city_readiness → run_scenarios → export_web` çalıştır. Koşu raporu, readiness ve web export’un aynı koşudan geldiğini doğrula; eski/tutarsız durum dosyalarını yenile.

**Kabul:** Şehir ve sel `READY`; readiness tarihi ve export provenance son koşuyla eşleşir; sel önce/sonra/plan değerleri aynı senaryo, eşik ve bütçeye aittir; kaynak türleri görünür; web’de plan adımları ve baseline’lar hesap çıktısından okunur.

**Durdurma koşulu:** Gerçek CEMS/WorldPop/OSM girdisi yerelde yoksa indirme başarısızlığı loglanır; fixture gerçek València diye sunulmaz.

### Kontrol kapısı 1 — Ana demo çalışıyor

- [ ] València sel akışı ağdan bağımsız, kaydedilmiş veri paketiyle tekrar üretilebilir.
- [ ] Web export şema ve boyut kontrollerinden geçer.
- [ ] Kullanılan nüfus/OSM/CEMS tarihleri ve senaryo varsayımları ekranda/raporda açıklanır.
- [ ] Önceki koşu raporları ile güncel export arasında sayı veya durum uyuşmazlığı yoktur.

### Aşama 2 — València sıcak hava verisini tamamla

**İş:** Generalitat ve belediye kaynaklarındaki resmî merkezleri birleştir; kimlik tekrarlarını gider; açılış saati/sezon bilgisini koru; walk grafına snap edip mesafe/QC raporla. Ardından uygun geçmiş yaz için Landsat yüzey sıcaklığı ve Sentinel-2 NDVI girdilerinin AOI kapsamasını, bulut/nodata oranını ve lisans/atıf bilgisini ölç. Hava sıcaklığı tahmini ile yüzey sıcaklığını farklı katmanlar olarak tut.

**Kabul:** Resmî/aday tesis ayrımı, kaynak ve dönem görünür; unknown açıklık aktif tesis sayılmaz; ısı hücre ağırlıkları gerçek hücre girdisinden türetilir veya modül açıkça `DEGRADED` kalır; harita ve plan aynı tesis/ısı girdilerini kullanır.

**Bağımlılık:** Aşama 1.

### Aşama 3 — Kuraklık/su girdilerini yeterlilik kapısından geçir

**İş:** València için aylık yağış geçmişini indir/kaydet; yağış birimi, dönem ve kapsama kontrolü yap. Yerel su hizmetine gerçekten bağlı baraj/rezervuar ve zaman serisi bulunup bulunmadığını araştır. Yalnız ilişkisi belgelenmiş seriyi tahmin/backtest’e ver. Manisa için de DSİ/EPİAŞ kayıtlarının tarihsel olup olmadığını ve proje kullanım şartlarını doğrula.

**Kabul:** Tahmin varsa gerçek seriyle baseline karşılaştırması ve backtest aralığı raporlanır. Yalnız yağış varsa sonuç “SPI/yağış göstergesi” olur; su kesintisi, şehir su rezervi veya alarm tarihi iddia edilmez. Baraj serisi yoksa ilgili kriter `NOT MET`/`DEGRADED` olarak gerekçesiyle kalır.

**Bağımlılık:** Aşama 1. Aşama 2 ile bağımsız yürütülebilir.

### Aşama 4 — Manisa’yı gerçek ikinci şehir olarak kur

**İş:** Önce ekip mevcut bbox’ı onaylar veya düzeltir. Sonra WorldPop dosya URL’si katalog/API ile doğrulanır; nüfus ve OSM indirilir; `fetch → build → QC → readiness → web export` zinciri çalıştırılır. AFAD/USGS tarihsel katalog dosyası edinilir ve kaynak sorgusu, dönem, kapsama ve checksum belgelenir. Mevcut deprem senaryoları ayrı `SCENARIO` girdisi olarak tutulur; katalog, senaryo merkezini/şiddetini tek başına doğrulamış sayılmaz. Manisa taşkın haritası indirilebilir GIS katmanı olarak doğrulanamazsa sel modülü kapalı kalır.

**Kabul:** Şehir paketi manifest ve QC üretir; nüfus snap/unmapped, graf/topoloji ve tesis kapsaması raporlanır; deprem kataloğu `OBSERVED`, senaryo ayrı `SCENARIO` etiketlidir; kaynak olmayan risklerde `MISSING` doğru gösterilir.

**Bağımlılık:** Şehir paketinden önce AOI kararı; paket sonrası deprem kataloğu ve senaryo entegrasyonu.

### Aşama 5 — İki şehirli web teslimi ve demo

**İş:** Güncel València ve Manisa export’larını şehir seçicisine bağla; eylem planı özetini iki şehirde mevcut modül durumlarına göre üret. Kaynaklar/sınırlar sayfasında tarihler, veri türleri ve sınırlamaları göster. README ve iki dakikalık demo akışını gerçek çıktılarla güncelle.

**Kabul:** València sel akışı gerçek veride çalışır; Manisa yalnız gerçekten hazır olan modülleri gösterir; olmayan veri için sayı/placeholder gösterilmez; statik web sitesi ve Streamlit paneli aynı sözleşme ve provenance’ı kullanır.

**Bağımlılık:** Aşama 1 ve 4; ısı/kuraklık aşamalarının durumu açıkça gösterilebilir.

### Son kontrol kapısı — Teslim edilebilir

- [ ] Tam test paketi geçer; tiny_city sabit sözleşme değerleri korunur.
- [ ] Her gerçek şehir çıktısı indirilen dosya ve manifest/checksum’a dayanır.
- [ ] Web export şema doğrulaması, boyut sınırı ve offline tekrar koşusu geçer.
- [ ] README, readiness, rapor ve web görünümü birbiriyle tutarlıdır.
- [ ] `MET / PARTIAL / NOT MET` tablosu kanıt ve komutlarla güncellenmiştir.
- [ ] İki dakikalık demo, yalnız gerçek çalıştırılmış çıktıları kullanır.

## Açık dış girdiler

- **Ekip kararı:** Manisa merkez AOI bbox’ının onayı/düzeltmesi. Bu gelene kadar València üzerinde devam edilebilir.
- **Kullanıcıdan API anahtarı:** Şu an için gerekmiyor. Kurum hesabı/erişim şartı çıkarsa önce kaynağın public indirme alternatifi denenir; ücretli servis veya yeni hesap açılmaz.
- **Harici veri doğrulaması:** Manisa resmî taşkın GIS’i; belediye/DSİ’nin şehir su sistemiyle ilişkili, tarihsel baraj veya kaynak serisi; València merkezlerinin güncel sezon/saat durumu.

## Riskler ve sınırlar

| Risk | Karşılık |
|---|---|
| València readiness/export raporları farklı tarihlerden | Aşama 1’de hepsini aynı koşudan üret; kaynak veriyi checksum’la sabitle. |
| Manisa AOI ve WorldPop URL’si henüz doğrulanmadı | İndirmeden önce AOI kararı ve katalog kontrolü; başarısızlık loglanır. |
| AFAD kataloğu mevcut olsa bile deprem hasarı çıkarılamaz | Episantr geçmişi ile varsayımsal senaryo ayrılır; kalibre GMPE/fragility yoksa hasar tahmini iddiası yapılmaz. |
| Baraj doluluğu şehir musluk suyu göstergesi olmayabilir | Yalnız su sistemine bağlantı kanıtlanırsa şehir su planına girer; aksi halde bölgesel bağlam verisidir. |
| LST/NDVI mahalle ölçümü veya gelecek tahmini değildir | Tarih, çözünürlük, bulut maskesi ve yüzey/hava sıcaklığı farkı etiketlenir. |

