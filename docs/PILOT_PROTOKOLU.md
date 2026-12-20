# Belediye pilotu protokolü (P2, I01–I07)

Bu adımlar kodla yapılamaz; kurum, saha ve yetkili kararı gerektirir. Aşağıdaki kayıt şablonları pilot sırasında
doldurulur. Sonuç gelene kadar gerçekleşmiş fayda veya parasal getiri iddiası yayımlanmaz.

| Madde | Kim | Kayıt | Kabul |
|---|---|---|---|
| I01 | Belediye birimi | İlçe, hizmet, karar sahibi; modeli görmeden kendi öncelik listesi (tarihli) | Liste model çıktısından önce imzalı |
| I02 | Saha ekibi | İlk beş aday için mülkiyet, yetki, saat, kapasite, personel, yaya engeli, ret gerekçesi | Beş adayın hepsi için satır var (panel yazdırma özetindeki kutular) |
| I03 | Veri ekibi | Önceki olayın kapanma, seyahat, tesis kayıtları; kalibrasyon ve ayrı olayda hata | Ayrı olayda hata ve eksik kapsama raporu |
| I04 | Operasyon | Depo, intikal, uzmanlık, güvenli çalışma kısıtları | Ulaşılamayan işe görev atanmıyor (tatbikat taslağı bunu henüz yapmıyor) |
| I05 | Mali birim | Yerel keşif, bakım, birim tarifeleri; bütçe aralığı ve dönemi | Tarife `economics.py`'ye kurum değeri olarak verilir (`tariff_status=USER_SUPPLIED`) |
| I06 | Hukuk / BT | Onay, veri izni, kayıt sürümü (`package_registry.json` data_version), güncellik, geri çekme, kesinti tatbikatı | Her madde tarihli ve sorumlu adlı |
| I07 | Belediye + ekip | Mevcut süreçle planlama süresi, uygulanabilir öneri oranı, uygulama sonrası ölçülen erişim | Uygulama yoksa “gerçekleşmiş fayda” alanı boş kalır |
