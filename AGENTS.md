# AGENTS.md — Resilience Atlas

> Bu repoda çalışan her kodlama ajanı için kalıcı kurallar. Kısa tutulur; ayrıntılı plan `MVP.md`'dedir.

## Proje

**Resilience Atlas:** Bir şehrin afet ve iklim senaryolarında (sel, deprem, sıcak hava, kuraklık/su) temel
hizmetlere (hastane, serinleme, su) kimin ulaşamayacağını ölçen ve sınırlı bütçeyle hangi müdahalenin hangi
sırayla yapılacağını gösteren bir **şehir eylem planı** çıkaran karar destek prototipi. Operasyonel acil durum
navigasyonu değildir. Hedef kullanıcı: belediye afet/iklim planlama ekibi, insani yardım lojistiği, araştırmacı.
BM SKA: ana 11.5 ve 13.1; destekleyici 3, 6, 10.

## Okuma sırası ve öncelik

1. **`MVP.md`** — ne yapılacak, finalde ne olacak, fazlar. Ana talimat budur.
2. Bu dosya — her zaman geçerli kurallar.
3. `resilience/schema.py` — veri sözleşmesi v2 (en yüksek öncelik; çelişkide kazanır).
4. `README.md`, `reports/*/evidence.md`, `reports/*/assumptions.md` — mevcut durum ve varsayımlar.
5. `docs/archive/` — **yalnız başvuru** (kaynak kataloğu, literatür, eski rol dosyaları). Oradaki rol sahipliği,
   paralel branch ve "başka dosyaya dokunma" kuralları geçersizdir.

Öncelik: `schema.py` > `MVP.md` > `AGENTS.md` > `docs/archive/`.

## Kalıcı kurallar

### Veri dürüstlüğü
- Her veri katmanı ve çıktı şu türlerden biriyle etiketlenir: `OBSERVED`, `MODEL_ESTIMATE`, `FORECAST`, `SCENARIO`, `SYNTHETIC`. Çıktılar hangi girdi türlerinden türediğini (`source_kinds`) taşır.
- Eksik gerçek veriyi uydurma. İndirilemeyen veri `failed` diye loglanır; gerçek veri yoksa ilgili kriter **NOT MET** ve modül **MISSING/DEGRADED** gösterilir. Sentetik veri yalnız `data/fixtures/` veya `tests/` altında, `SYNTHETIC` etiketli, gerçek şehir adı taşımadan.
- Kaynak sayfası var diye dosya indirilmiş/çalışmış sayılmaz. Manifestte: URL, sürüm/tarih, birim, çözünürlük, CRS, lisans, sha256, durum, sınırlamalar.
- Farklı veri yılları açıkça yazılır (ör. 2025 nüfus + güncel OSM + 2024 sel = retrospektif senaryo, olay anındaki gerçek erişim kaybı değil).

### İddia sınırları
- "Kurtarılan kişi", "önlenen ölüm", "hizmet garantisi", "güvenli rota" yok. Doğru ifade: *"senaryoda ek erişim kazanan tahmini nüfus"*.
- Deprem tahmin edilmez; yalnız "olursa" senaryosu. Afet alanı ≠ yol kapanması. Yağış/baraj tahmini ≠ su kesintisi. Hava tahmini ≠ mahalle ölçümü. Fiyat anomalisi ≠ açlık. Öncelik ağırlığı ≠ kişi sayısı.
- Etiketli veri olmadan model eğitme. Tahmin için hazır model (Google TimesFM) kullanılır ve basit baseline'larla sınanır; kazanmazsa açıkça yazılır.
- Kapasite bilinmiyorsa "karşılanamayan gerçek talep" hesaplanmaz; erişim proxy'si kullanılır ve `uncapacitated` etiketlenir. Litre/kişi, yatak ihtiyacı gibi sayılar uydurulmaz.

### Coğrafi ve hesap kuralları
- Harita/export EPSG:4326; mesafe/alan/snap yerel metrik CRS'te (València EPSG:25830, Manisa EPSG:32635).
- Nüfus kişi/hücre model tahminidir; NoData ≠ 0; agregasyonda kütle korunur ve loglanır. Metrikler yalnız core AOI nüfusuna; yol ve tesisler buffer'dan da alınır.
- Graf yönlü `MultiDiGraph`; one-way, paralel kenar ve key korunur; kopuk bileşenler silinmez. Orijinal graf senaryo uygulanırken değişmez.
- Bir fiziksel segmentin tüm yön/key kayıtları tek müdahaledir; maliyet bir kez sayılır. Snap limiti dışındaki nüfus erişilemez değil **unmapped** sayılır.
- Adil kıyas: tüm yöntemler aynı aday havuzu, maliyet, başlangıç grafı, eşik, nüfus ve bütçeyle; random en az 10 seed (ortalama + aralık). Shortlist kullanılırsa politika kayıtlı ve tüm yöntemlerde aynı. Greedy optimum iddiası yok.
- JSON'da NaN/Infinity yok (`resilience.schema.dumps_strict`).

### Arayüz ve çıktı
- Arayüz ve web sitesindeki her sayı gerçek hesap çıktısından okunur; hardcode/placeholder sayı yok. Veri yoksa "unknown / MISSING + neden".
- Her KPI "senaryo altında tahmin" veya "sentetik gösterim" bağlamını taşır. Türkçe arayüz; renk tek başına anlam taşımaz (etiket/simge). Harita atfı: © OpenStreetMap contributors (ODbL) ve diğer kaynak lisansları.

### Gizlilik, lisans, güvenlik
- Kişisel veri, kişisel konum, hassas sağlık verisi toplanmaz. Anahtarlar `.env`'de; git'e girmez.
- Lisans ve kullanım şartları kontrol edilir (OSM ODbL, WorldPop CC BY 4.0, Copernicus EMS atfı, Open-Meteo CC BY 4.0 ve ticari olmayan kullanım, CHIRPS, TimesFM lisansı).
- API/erişim engelleri aşılmaz; fallback'e geçilir. Ücretli servis, hesap açma, deploy veya public yayın açık izin olmadan yapılmaz.

### Kod, test, git
- Çalışan kodu gereksiz yeniden yazma; mevcut modülleri genişlet. Sözleşme v2'nin zorunlu alanları değişmez; yalnız opsiyonel alan eklenir ve `MVP.md` + ilgili `reports/` dosyasında belgelenir.
- Her yeni modül testli. Her anlamlı adımda `pytest -q` tamamı geçer. tiny_city sözleşme değerleri korunur: toplam 360, mapped 350, unmapped 10; 300 sn'de erişen 250 → sel sonrası 170 → `BC` ile 250.
- `data/raw/`, `data/cache/`, `data/processed/` commit edilmez; > 5 MB dosya yok.
- Ajan yalnız kendisine verilen branch'te çalışır; `main`'e push, force-push, PR açma/merge ve deploy yok. Küçük, anlamlı, Türkçe mesajlı commit'ler.
- Her aşama sonunda: yapılan / yapılmayan / kanıt (komut + test çıktısı) / sıradaki.
