# Akilli_Bina_YZ — maket firmware'i

Maketin ışıklarını ve fanlarını yöneten ESP32 kodu. Backend bu cihazın `GET /veri` cevabını yalnızca okur, komut göndermez (V18).

## Derleme ve yükleme

- Arduino IDE 2, ESP32 çekirdeği 3.3.x (4.0 denenmedi), kart **ESP32 Dev Module**, Upload Speed **115200**.
- Kütüphane: Adafruit "DHT sensor library" (ve onun istediği "Adafruit Unified Sensor").
- İlk yükleme USB ile yapılır. Sonrakiler kablosuz (OTA): Tools → Port → `akillibina`. `OTA_SIFRE` boşsa şifre sorulmaz.

## Wi-Fi

- `WIFI_AD` boşsa ya da 10 sn içinde bağlanamazsa ESP32 kendi ağını kurar: **AkilliBina** / 12345678, panel http://192.168.4.1.
- Ağ, panelden kalıcı olarak değiştirilebilir: "Wi-Fi ayarı" (`/wifi`). Kayıt NVS'de tutulur ve koddaki değerin yerine geçer.
- Ağa bağlıyken adres: http://akillibina.local. ESP32 yalnızca 2,4 GHz ağları görür.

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
- Ortam: simüle okul haftası (5 gün × 08–16, 1 sim-saat = 20 sn) ya da amfideki gerçek sensörler.

## HTTP

| Yol | Açıklama |
| --- | --- |
| `/` | Cihazın kendi paneli |
| `/veri` | Anlık durum (JSON) |
| `/komut?c=` | `klasik`, `kural`, `yz`, `sim`, `gercek`, `baslat`, `durdur`, `egit`, `modelsifirla`, `sayacsifirla` |
| `/wifi`, `/wifikaydet` | Wi-Fi ayar sayfası |

`/veri` alanları: `mod`, `kontrol`, `ortam`, `calisiyor`, `gun`, `dk`, `ilerleme`, `bulut`, `simSaatSn`, `mA`, `V`, `W`, `egitim`, `oda[4]` (`dolu`, `gorunen`, `gun`, `isik`, `p`, `sic`), `fan[2]`, `kova[5]` (`wh`, `bosa`, `karanlik`, `dk`, `tamam`), `model[4][8]`, `s` (`hareket`, `isik`, `sic`, `nem`). Oda sırası amfi, koridor, sınıf, lab. Kova sırası manuel, klasik, kural, YZ öğrenmeden, YZ öğrendikten sonra. Sensör değeri yoksa `sic` ve `nem` `null` döner.

## Durum (2026-12-13)

- Cihazda çalıştı: hotspot bağlantısı, panel, Arduino IDE'nin ağ portunu bulması.
- Cihazda henüz denenmedi: OTA ile yükleme, Wi-Fi ayar sayfası, tam bir simülasyon haftası.
- Bilinen donanım sorunu: dört ışık birlikte açıkken INA toplamı ~280–350 mA. Tek tek ölçümlerin toplamı ~726 mA. 12 V dağıtımında voltaj kaybı olduğundan şüpheleniliyor, ölçümle doğrulanacak.
