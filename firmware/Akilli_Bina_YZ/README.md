# Akilli_Bina_YZ — maket firmware'i

Maketin ESP32 kodu. **Backend** kontrolünde (V22) sensör okumalarını backend'e gönderir, ışık ve fanları backend'in kural motorunun kararıyla açıp kapatır. Diğer kontrol tiplerinde kararı kendisi verir. Backend her durumda `GET /veri`'yi okur.

## Derleme ve yükleme

- Arduino IDE 2, ESP32 çekirdeği 3.3.x (4.0 denenmedi), kart **ESP32 Dev Module**, Upload Speed **115200**.
- Kütüphane: Adafruit "DHT sensor library" (ve onun istediği "Adafruit Unified Sensor").
- İlk yükleme USB ile yapılır. Sonrakiler kablosuz (OTA): Tools → Port → `akillibina`. `OTA_SIFRE` boşsa şifre sorulmaz.
- "Erase All Flash Before Sketch Upload" kapalı kalmalı; yoksa panelden kaydedilen Wi-Fi, backend adresi ve anahtar silinir.
- Arduino IDE yerine `arduino-cli` ile (core `esp32:esp32@3.3.13`, kökten):

  ```sh
  arduino-cli compile --fqbn esp32:esp32:esp32 --output-dir /tmp/akillibina-build firmware/Akilli_Bina_YZ
  # USB:
  arduino-cli upload -p /dev/cu.usbserial-XXXX --fqbn esp32:esp32:esp32:UploadSpeed=115200 --input-dir /tmp/akillibina-build firmware/Akilli_Bina_YZ
  # Kablosuz (Mac ile ESP32 aynı hotspot'ta):
  python3 ~/Library/Arduino15/packages/esp32/hardware/esp32/3.3.13/tools/espota.py -i 172.20.10.2 -f /tmp/akillibina-build/Akilli_Bina_YZ.ino.bin
  ```

## Wi-Fi

- `WIFI_AD` boşsa ya da 10 sn içinde bağlanamazsa ESP32 kendi ağını kurar: **AkilliBina** / 12345678, panel http://192.168.4.1.
- Ağ, panelden kalıcı olarak değiştirilebilir: "Wi-Fi ayarı" (`/wifi`). Kayıt NVS'de tutulur ve koddaki değerin yerine geçer.
- Ağa bağlıyken adres: http://akillibina.local. ESP32 yalnızca 2,4 GHz ağları görür.
- Aynı sayfada **Backend adresi** (ör. `http://172.20.10.4:8000`, Mac'in hotspot'taki IP'si) ve **Cihaz anahtarı** (`.env`'deki `INGEST_API_KEY`) girilir. Şifre ve anahtar alanları boş bırakılırsa kayıtlı değer korunur. Anahtar repoya girmez, yalnızca NVS'de durur.

## Pinler

| Görev | Pin |
| --- | --- |
| Işık: amfi, koridor, sınıf, lab (PWM) | D2, D23, D5, D17 |
| Fan: amfi, lab (PWM) | D16, D15 |
| PIR (amfi) | D34 |
| DHT22 (amfi) | D25 |
| TEMT6000 (amfi) | D35 |
| I2C: PCF8574 0x20 (butonlar, P6 mod anahtarı), INA219 0x45 | SDA D21, SCL D22 |

## Modlar

- Anahtar **O**: manuel. Altı buton yükleri aç/kapa yapar.
- Anahtar **I**: otomatik. Kontrol tipi panelden seçilir:
  - **Klasik:** okul saatinde ışıklar hep açık.
  - **Kural tabanlı:** 5 dk hareketsizlikte söner, gün ışığı eşiği 0,6.
  - **Yapay zekâ:** öğrenen doluluk tahmini (bekleme = 2 + 13·p² sim-dk) ve bulanık mantık.
  - **Backend:** her adımda okumalar `POST /api/v1/ingest/readings`'e gider, cevaptaki `desired_state` çıkışlara uygulanır (açık = tam güç). Backend'e ulaşılamazsa o adımda Yapay zekâ karar verir; istek 4 sn bekler, hatadan sonra 1 sn yeniden denenmez.
    - Simülasyonda: 4 odanın hareket, gün ışığı (0–1 → 0–1000 lux), sıcaklık ve mod okuması her sim-dakikada bir gider. Gün başlarken `GET /api/v1/maket/week-start` simüle haftanın takvimdeki yerini verir (2027-01-04'ten itibaren; backend aynı ders programını kullanır), seçilen gün o haftanın günü olur. Bu kontrolde 1 sim-saat = 40 sn, bir gün ~5,3 dk. Backend YZ önerilerini, ölçümleri ve karşılaştırmayı son koşulan günden üretir.
    - Gerçek sensörde: amfinin okumaları 5 sn'de bir NTP saatiyle gider; yalnızca amfi ışığı ve amfi fanı backend'den sürülür. Işık: `ISIK_AZ` 300 lux'e, `ISIK_COK` 500 lux'e eşlenir (R05'in varsayılan eşikleri).
- Ortam: simüle okul günü (Pazartesi–Cuma arasından seçilen gün, 08–16, 1 sim-saat = 20 sn, bir gün ~2,7 dk) ya da amfideki gerçek sensörler. Gün panelden, dashboard'dan ya da Seri Monitör'den (`p`, `t`, `c`, `r`, `u`) seçilir; günü değiştirmek çalışan simülasyonu durdurur.

## HTTP

| Yol | Açıklama |
| --- | --- |
| `/` | Cihazın kendi paneli |
| `/veri` | Anlık durum (JSON) |
| `/komut?c=` | `klasik`, `kural`, `yz`, `backend`, `sim`, `gercek`, `gun0`–`gun4` (Pazartesi–Cuma), `baslat` (seçilen günü oynatır), `durdur`, `egit`, `modelsifirla`, `sayacsifirla` |
| `/wifi`, `/wifikaydet` | Wi-Fi ayar sayfası |

`/veri` alanları: `mod`, `kontrol` (`KLASIK`, `KURAL`, `YZ`, `BACKEND`), `ortam`, `calisiyor`, `gun`, `dk`, `ilerleme`, `bulut`, `simSaatSn`, `backend` (`ok`, `kod`, `istek`, `hata`, `rssi` (dBm, 0 = bağlı değil), `adres`), `mA`, `V`, `W`, `egitim`, `oda[4]` (`dolu`, `gorunen`, `gun`, `isik`, `p`, `sic`), `fan[2]`, `kova[6]` (`wh`, `bosa`, `karanlik`, `dk`, `tamam`), `model[4][8]`, `s` (`hareket`, `isik`, `sic`, `nem`). Oda sırası amfi, koridor, sınıf, lab. Kova sırası manuel, klasik, kural, YZ öğrenmeden, YZ öğrendikten sonra, backend. `gun` seçilen gündür (0 Pazartesi), `ilerleme` o günün yüzdesidir. Sensör değeri yoksa `sic` ve `nem` `null` döner.

Firmware ile backend arasındaki sözleşmeyi `backend/tests/unit/test_maket_week.py` korur: ders programı (`DERS`), cihaz ve sensör kodları `campus.json` ile aynı olmalı.

## Durum (2026-12-13)

- Cihazda çalıştı: hotspot bağlantısı, panel, Arduino IDE'nin ağ portunu bulması.
- ESP32 çekirdeği 3.3.13 ile uyarısız derlendi (2026-12-15, `--warnings all`; program alanının %85'i).
- Cihazda henüz denenmedi: OTA ile yükleme, Wi-Fi ayar sayfası, tam bir simülasyon günü.
- Bilinen donanım sorunu: dört ışık birlikte açıkken INA toplamı ~280–350 mA. Tek tek ölçümlerin toplamı ~726 mA. 12 V dağıtımında voltaj kaybı olduğundan şüpheleniliyor, ölçümle doğrulanacak.
