# Teslim işi kontrol listesi

Plan: [`plan.md`](plan.md)

## Önce

- [x] A0: `feature/climate-dashboard` dalını güncel `origin/main` ile kontrollü hizala; çakışmaları çözüp entegrasyon doğrulandı.
- [x] A1: València tek doğru koşusunu üret; readiness, senaryo raporu ve web export’u aynı veri paketinden doğrulandı.

## Kontrol kapısı 1

- [x] Gerçek València sel akışı tekrar üretilebilir.
- [x] Web export şema/boyut kontrollerini geçer.
- [x] Readiness raporu ve web modül durumları tutarlıdır; eski kuraklık dosyaları temizlendi.

## Sonra

- [ ] A2: València resmî merkezleri, sezon/saat durumu ve geçmiş yaz ısı girdilerini doğrula; ısı planını güncelle veya DEGRADED bırak.
- [ ] A3: Yağış ve ilgili rezervuar verisi yeterliliğini ölç; tahmin/backtest’i üret veya eksikliği açık raporla.
- [ ] A4: Manisa AOI kararını al; nüfus/OSM paketi, QC, deprem kataloğu ve kaynak etiketlerini üret.
- [ ] A5: İki şehirli web eylem planını, dokümanları ve demo akışını güncelle.

## Son kontrol

- [ ] Tam test paketi ve tiny_city sözleşmesi geçer.
- [ ] İki şehir export’ları şema/provenance kontrollerinden geçer.
- [ ] README, readiness, rapor ve web tutarlı.
- [ ] Kabul tablosu ve demo kanıtları tamam.

