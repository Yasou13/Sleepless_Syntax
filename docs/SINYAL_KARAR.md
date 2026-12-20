# Hangi sinyal hangi kararı etkiler? (G04)

| Sinyal | Tür | Etkilediği karar | Etkilemediği karar |
|---|---|---|---|
| GloFAS akış + ERA5 kovaryatlı TimesFM / basit yöntemler (Manisa Gediz, València Júcar) | FORECAST | Su noktası ve menfez hazırlık penceresi (hazırlık kartı metni) | Yol kapanması, deprem veya sel onarım sırası |
| Cape Town Big-6 baraj doluluğu | OBSERVED + FORECAST | Kuraklık alarm eşiği ve talep tasarrufu politikası testi | Ağ erişimi |
| Landsat 9 LST + NDVI ısı önceliği (Barcelona) | OBSERVED → SCENARIO ağırlık | Isı hedefli serinleme planında aday sırası | Nüfus hedefli plan (ağırlık 1) |
| Meteocat istasyon Tmax eğilimi (Barcelona) | OBSERVED | Hazırlık kartı bağlamı | Aday seçimi |
| CEMS hasar sınıfı (València) | OBSERVED → SCENARIO | Sel senaryosunda yol kapanması ve onarım adayı | Öngörü |
| GMPE + kırılganlık (Manisa, İstanbul) | SCENARIO | Deprem senaryosunda kapanma olasılığı ve onarım adayı | Öngörü (deprem tahmin edilmez) |
| Open-Meteo / USGS anlık görüntü | OBSERVED (kayıtlı) | Yalnız bilgi şeridi | Hiçbir plan |

Örnek sınama: `tests/test_final_claims.py::test_g04_forecast_never_drives_road_closures` sel ve deprem yol
modüllerinin öngörü modülünü kullanmadığını ve akış alanı okumadığını doğrular. Doğrulanmış bir fiziksel ilişki
(akış → taşkın derinliği → yol kapanması) kurulmadan bu bağlantı eklenmemelidir.
