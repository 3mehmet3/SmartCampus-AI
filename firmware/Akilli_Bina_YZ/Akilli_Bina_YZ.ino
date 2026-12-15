// =====================================================================
//  IoT ve Yapay Zeka Tabanli Akilli Bina Enerji Yonetim Sistemi
// ---------------------------------------------------------------------
//  Anahtar O = MANUEL : 6 buton ac/kapa (akim olcumu ile)
//  Anahtar I = OTOMATIK : web panelinden kontrol tipi secilir
//     KLASIK      : isiklar okul saatinde hep acik (geleneksel bina)
//     KURAL       : sabit esikler (hareket yoksa 5 dk sonra sondur vb.)
//     YAPAY ZEKA  : 1) ders programini gozlemleyerek ogrenen doluluk
//                      tahmini (cevrimici ogrenme)
//                   2) bulanik mantik ile kademeli isik ve fan kontrolu
//     BACKEND     : sensor okumalari backend'e gider (POST /api/v1/ingest/readings),
//                   isik ve fanlari backend'in kural motoru acar/kapatir (V22).
//                   Backend'e ulasilamazsa o adimda YAPAY ZEKA calisir.
//  Ortam: SIMULASYON (secilen okul gunu: haftalik ders programi + gunluk hava) ya da
//         GERCEK SENSOR (amfideki PIR, isik ve sicaklik sensoru)
//  Panel: bilgisayardan http://192.168.4.1 (AkilliBina agi)
// =====================================================================

#include <Wire.h>
#include <DHT.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ESPmDNS.h>
#include <ArduinoOTA.h>
#include <Preferences.h>
#include <math.h>
#include <HTTPClient.h>
#include <time.h>

// ================= WIFI =================
// Telefon hotspot'u ya da ev agi: adi ve sifreyi birebir yaz (2,4 GHz olmali).
// Sonradan panelden (Wi-Fi ayari) degistirilebilir; panelden kaydedilen deger bunun yerine kullanilir.
// Bos birakirsan ESP32 kendi agini kurar (AkilliBina / 12345678 -> http://192.168.4.1).
const char* WIFI_AD    = "";
const char* WIFI_SIFRE = "";
const char* AP_AD      = "AkilliBina";
const char* AP_SIFRE   = "12345678";
const char* OTA_SIFRE  = "";            // kablosuz yukleme sifresi (bos = sifresiz)
WebServer server(80);
Preferences ayar;              // panelden girilen Wi-Fi bilgisi kalici olarak burada saklanir
String wifiAd, wifiSifre;
String backendUrl, cihazAnahtari;   // panelden (Wi-Fi ayari) girilir, NVS'de saklanir

// ================= AYARLAR =================
const float SIM_SAAT_SN = 20.0;          // 1 simule saat = 20 gercek saniye (1 okul gunu ~2,7 dk)
const int   KURAL_BEKLE_DK = 5;          // kural tabanli: 5 sim-dk hareket yoksa isik soner
const float KURAL_ISIK_ESIK = 0.60;      // kural tabanli: gun isigi bunun ustundeyse isik kapali
const float OGRENME_HIZI = 0.5;          // yapay zeka ogrenme orani (0-1)
const float BACKEND_SIM_SAAT_SN = 40.0;  // backend kontrolunde her sim-dakika bir istek: 1 gun ~5,3 dk
const unsigned long GERCEK_GONDER_MS = 5000;   // gercek sensorde backend'e gonderme araligi
// Gercek sensor modu
const unsigned long BOS_SURE_GERCEK = 15000;  // kural tabanli: 15 sn hareket yoksa soner
const int   ISIK_COK = 4080, ISIK_AZ = 4000;
const float FAN_AC = 29.0, FAN_KAPAT = 28.5;

// ================= DONANIM =================
const uint8_t PCF = 0x20, INA = 0x45;
const int PIR = 34, ISIK = 35;
DHT dht(25, DHT22);

const int N = 6;                                   // 0-3 isik, 4-5 fan
const uint8_t butonBit[N] = {5, 4, 3, 2, 1, 0};   // soldan saga P5..P0
const int     pin[N]      = {2, 23, 5, 17, 16, 15};
const char*   ad[N]       = {"Amfi isik", "Koridor isik", "Sinif isik",
                             "Lab isik", "Amfi fan", "Lab fan"};
// Backend'deki cihaz ve sensor kodlari (smartcore/campus.json)
const char*   cihazKod[N] = {"AMFI-LED-1", "KORIDOR-LED-1", "SINIF-LED-1",
                             "LAB-LED-1", "AMFI-FAN-1", "LAB-FAN-1"};

// ================= SIMULE OKUL =================
const int ODA = 4;                       // 0 amfi, 1 koridor, 2 sinif, 3 lab (pin sirasi ile ayni)
const char* ODA_KOD[ODA] = {"AMFI", "KORIDOR", "SINIF", "LAB"};
const int GUN_SAYISI = 5, SAAT_SAYISI = 8;
const int GUN_DK = SAAT_SAYISI * 60;     // 480 dk (08:00-16:00)
const char* GUN_AD[GUN_SAYISI] = {"Pazartesi", "Sali", "Carsamba", "Persembe", "Cuma"};

// Ders programi: her karakter bir saat (08:00 ... 15:00), '1' = ders var
const char* DERS[ODA][GUN_SAYISI] = {
  // Pazartesi   Sali        Carsamba    Persembe    Cuma
  {"11001100", "00111100", "11000011", "00110000", "11110000"},  // Amfi
  {"00000000", "00000000", "00000000", "00000000", "00000000"},  // Koridor (teneffuste dolar)
  {"11110011", "11001111", "00111100", "11111100", "00110011"},  // Sinif
  {"00111100", "11000011", "11110000", "00001111", "00111100"},  // Lab
};
const float BULUT[GUN_SAYISI]       = {0.10, 0.80, 0.45, 0.95, 0.20};  // 0 gunesli ... 1 yagmurlu
const float SICAK_TABAN[GUN_SAYISI] = {25.0, 26.5, 28.0, 24.5, 29.5};  // sabah sicakligi (C)
const float CEPHE[ODA]              = {0.90, 0.30, 1.00, 0.85};        // odaya giren gun isigi orani

// ================= DURUM =================
enum { KLASIK = 1, KURAL = 2, YZ = 3, BACKEND = 4 };
int  kontrol = YZ;
bool ortamSim = true;
bool simCalisiyor = false;
int  simGun = 0;                   // oynatilacak okul gunu (0 pazartesi ... 4 cuma)
int  simDakika = 0;                // gunun dakikasi (0 = 08:00)
unsigned long sonSimAdim = 0;

float model[ODA][GUN_SAYISI][SAAT_SAYISI];   // ogrenilen doluluk olasiligi
int   egitimHafta = 0;
int   sonHareketDk[ODA], hareketDk[ODA];
bool  simDolu[ODA], simGorunen[ODA], simHareket[ODA];
float simGunIsigi[ODA], simSic[ODA];
bool  klasikFan[2] = {false, false}, kuralFan[2] = {false, false};

// Sonuc kovalari: 0 manuel, 1 klasik, 2 kural, 3 YZ (ogrenmeden), 4 YZ (ogrendikten sonra), 5 backend
const int KOVA = 6;
double kovaWh[KOVA];
long   kovaBosa[KOVA], kovaKaranlik[KOVA], kovaDk[KOVA];
bool   kovaTamam[KOVA];
int    aktifKova = 4;

int   pwmDeger[N];
bool  istek[N];
float yukAkim[N] = {193, 295, 105, 133, 110, 105};   // 12 Aralik olcumu (mA)

bool  gHareket = false, gGorunen = false, isikAz = true;
unsigned long sonHareketMs = 0, sonDHT = 0;
int   gIsik = 0, dhtHata = 0;
float sicaklik = NAN, nem = NAN;

float sonAkim = 0, sonV = 0, sonW = 0;

// Backend baglantisi
time_t backendHafta = 0;          // simule haftanin pazartesi 08:00'i (UTC epoch), /api/v1/maket/week-start
bool  backendSonOk = false;
int   backendSonKod = 0;
long  backendHata = 0, backendIstek = 0;
unsigned long sonGercekGonder = 0;
bool  gercekHareketVar = false;   // son gonderimden beri PIR hareket gordu mu
int   gercekHedef[N];             // gercek sensorde backend'in son istedigi cikislar
unsigned long backendSonHataMs = 0;
const unsigned long BACKEND_BEKLE_MS = 1000;   // hatadan sonra bu kadar tekrar denenmez (simulasyon yavaslamasin)
const int BACKEND_ZAMAN_ASIMI_MS = 4000;       // hotspot'ta cevap 0,5 sn'yi gecebiliyor
WiFiClient httpIstemci;
HTTPClient http;                  // tek nesne: baglanti istekler arasinda acik kalir (keep-alive)
unsigned long sonGuc = 0, sonYazi = 0;
bool  otomatik = false, oncekiOto = false, ilk = true;
uint8_t oncekiPCF = 0xFF;

// ================= DONANIM YARDIMCILARI =================
void inaYaz(uint8_t reg, uint16_t v) {
  Wire.beginTransmission(INA);
  Wire.write(reg); Wire.write(v >> 8); Wire.write(v & 0xFF);
  Wire.endTransmission();
}

int16_t inaOku(uint8_t reg) {
  Wire.beginTransmission(INA); Wire.write(reg); Wire.endTransmission();
  Wire.requestFrom(INA, (uint8_t)2);
  uint8_t hi = Wire.read();
  uint8_t lo = Wire.read();
  return (int16_t)((hi << 8) | lo);
}

float akim_mA(int n = 10) {
  float t = 0;
  for (int i = 0; i < n; i++) { t += inaOku(0x01) * 0.1; delay(20); }
  return t / n;
}

float voltaj() { return (inaOku(0x02) >> 3) * 0.004; }

uint8_t pcfOku() {
  Wire.requestFrom(PCF, (uint8_t)1);
  return Wire.available() ? Wire.read() : 0xFF;
}

int isikOku() {
  long t = 0;
  for (int i = 0; i < 64; i++) { t += analogRead(ISIK); delayMicroseconds(300); }
  return t / 64;
}

void cikisYaz(int i, int deger) {
  if (deger < 0) deger = 0;
  if (deger > 255) deger = 255;
  if (pwmDeger[i] == deger) return;
  if (i >= 4 && pwmDeger[i] == 0 && deger > 0 && deger < 255) {  // fan: once tam guc ile kaldir
    analogWrite(pin[i], 255);
    delay(300);
  }
  pwmDeger[i] = deger;
  analogWrite(pin[i], deger);
}

void hepsiKapat() { for (int i = 0; i < N; i++) cikisYaz(i, 0); }

const char* kontrolAd() {
  return kontrol == KLASIK ? "KLASIK" : kontrol == KURAL ? "KURAL" : kontrol == YZ ? "YZ" : "BACKEND";
}

float simSaatSn() { return kontrol == BACKEND ? BACKEND_SIM_SAAT_SN : SIM_SAAT_SN; }

// ================= BACKEND =================
bool backendHazir() {
  return backendUrl.length() > 0 && cihazAnahtari.length() > 0 && WiFi.status() == WL_CONNECTED;
}

void backendSonuc(bool ok, int kod) {
  backendIstek++;
  if (!ok) { backendHata++; backendSonHataMs = millis(); }
  if (ok != backendSonOk || (!ok && kod != backendSonKod))
    Serial.printf(">> Backend %s (kod %d)\n", ok ? "baglandi" : "cevap vermiyor, YAPAY ZEKA devrede", kod);
  backendSonOk = ok;
  backendSonKod = kod;
}

void zamanYaz(char* buf, size_t n, time_t t) {
  struct tm u;
  gmtime_r(&t, &u);
  strftime(buf, n, "%Y-%m-%dT%H:%M:%SZ", &u);
}

void okumaEkle(String& j, const char* oda, const char* tur, const char* zaman, float deger) {
  if (isnan(deger)) return;
  if (j[j.length() - 1] != '[') j += ",";
  j += "{\"sensor_code\":\""; j += oda; j += "-"; j += tur; j += "-1\",\"measured_at\":\"";
  j += zaman; j += "\",\"value\":"; j += String(deger, 1); j += "}";
}

// Backend gun isigini lux olarak bekler (R05: 300 alti ac, 500 ustu kapat): 0-1 -> 0-1000 lux
float simLux(float gun) { return gun * 1000.0f; }

// Gercek TEMT6000: Enes'in esikleri R05'in varsayilan esiklerine eslenir (ISIK_AZ -> 300, ISIK_COK -> 500 lux)
float gercekLux(int ham) {
  float lux = 300.0f + (ham - ISIK_AZ) * 200.0f / (ISIK_COK - ISIK_AZ);
  return fminf(1000.0f, fmaxf(0.0f, lux));
}

// Paketi gonderir; cevaptaki desired_state'i hedef[]'e yazar (255 acik, 0 kapali, -1 cevapta yok)
bool backendGonder(const String& govde, int* hedef) {
  for (int i = 0; i < N; i++) hedef[i] = -1;
  if (!backendSonOk && backendSonHataMs && millis() - backendSonHataMs < BACKEND_BEKLE_MS) return false;
  if (!backendHazir()) { backendSonuc(false, 0); return false; }
  http.setReuse(true);
  http.setConnectTimeout(BACKEND_ZAMAN_ASIMI_MS);
  http.setTimeout(BACKEND_ZAMAN_ASIMI_MS);
  if (!http.begin(httpIstemci, backendUrl + "/api/v1/ingest/readings")) { backendSonuc(false, -1); return false; }
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", cihazAnahtari);
  int kod = http.POST(govde);
  String cevap = (kod == 202) ? http.getString() : String();
  http.end();
  bool ok = kod == 202;
  if (ok) {
    for (int i = 0; i < N; i++) {
      String anahtar = String("\"") + cihazKod[i] + "\":\"";
      int k = cevap.indexOf(anahtar);
      if (k < 0) continue;
      hedef[i] = cevap.startsWith("on", k + anahtar.length()) ? 255 : 0;
    }
  }
  backendSonuc(ok, kod);
  return ok;
}

time_t backendHaftaBaslangici() {
  if (!backendHazir()) return 0;
  http.setConnectTimeout(1500);
  http.setTimeout(1500);
  if (!http.begin(httpIstemci, backendUrl + "/api/v1/maket/week-start")) return 0;
  int kod = http.GET();
  String cevap = (kod == 200) ? http.getString() : String();
  http.end();
  int k = cevap.indexOf("\"start_epoch\":");
  if (k < 0) { Serial.printf(">> Backend hafta baslangici alinamadi (kod %d)\n", kod); return 0; }
  return (time_t)atoll(cevap.c_str() + k + 14);
}

// Simulasyonda bir adim: 4 odanin okumalari gider, cevaptaki istenen durumlar uygulanir
bool backendSimAdim(int d, int m) {
  if (backendHafta == 0) { backendSonuc(false, 0); return false; }
  char zaman[24];
  zamanYaz(zaman, sizeof(zaman), backendHafta + (time_t)d * 86400 + (time_t)m * 60);
  String j = "{\"source\":\"esp32\",\"readings\":[";
  for (int r = 0; r < ODA; r++) {
    okumaEkle(j, ODA_KOD[r], "PIR", zaman, simHareket[r] ? 1 : 0);
    okumaEkle(j, ODA_KOD[r], "LUX", zaman, simLux(simGunIsigi[r]));
    okumaEkle(j, ODA_KOD[r], "TEMP", zaman, simSic[r]);
    okumaEkle(j, ODA_KOD[r], "MODE", zaman, 1);
  }
  j += "]}";
  int hedef[N];
  if (!backendGonder(j, hedef)) return false;
  for (int i = 0; i < N; i++) if (hedef[i] >= 0) cikisYaz(i, hedef[i]);
  return true;
}

// Gercek sensorde: amfinin okumalari GERCEK_GONDER_MS'de bir gider; amfi isigi ve fani backend'den
bool backendGercek() {
  if (sonGercekGonder == 0 || millis() - sonGercekGonder >= GERCEK_GONDER_MS) {
    sonGercekGonder = millis();
    time_t simdi = time(nullptr);
    if (simdi < 1700000000) {      // NTP ile saat henuz alinmadi
      backendSonuc(false, 0);
    } else {
      char zaman[24];
      zamanYaz(zaman, sizeof(zaman), simdi);
      String j = "{\"source\":\"esp32\",\"readings\":[";
      okumaEkle(j, "AMFI", "PIR", zaman, gercekHareketVar ? 1 : 0);
      okumaEkle(j, "AMFI", "LUX", zaman, gercekLux(gIsik));
      okumaEkle(j, "AMFI", "TEMP", zaman, sicaklik);
      okumaEkle(j, "AMFI", "MODE", zaman, 1);
      j += "]}";
      if (backendGonder(j, gercekHedef)) gercekHareketVar = false;
    }
  }
  if (!backendSonOk) return false;
  gGorunen = gercekHedef[0] > 0;
  for (int i = 0; i < N; i++) cikisYaz(i, (i == 0 || i == 4) && gercekHedef[i] > 0 ? 255 : 0);
  return true;
}

// Manuel modda butonla degisim: akimi da olcer
void olcerekDegistir(int i, bool yeni) {
  float once = akim_mA();
  cikisYaz(i, yeni ? 255 : 0);
  delay(800);
  float sonra = akim_mA();
  float fark = yeni ? (sonra - once) : (once - sonra);
  if (yeni && fark > 3) yukAkim[i] = fark;
  Serial.printf("\n>> %s %s (buton)  ->  bu yukun akimi: %.0f mA   toplam: %.0f mA\n\n",
                ad[i], yeni ? "ACILDI" : "KAPANDI", fark, sonra);
}

// ================= SIMULE DUNYA =================
// Tekrarlanabilir rastgele sayi (ayni hafta her denemede ayni olsun)
float rnd(uint32_t a, uint32_t b, uint32_t c, uint32_t tuz) {
  uint32_t x = a * 73856093u ^ b * 19349663u ^ c * 83492791u ^ (tuz + 1u) * 2654435761u;
  x ^= x >> 13; x *= 0x5bd1e995u; x ^= x >> 15;
  return (x & 0xFFFF) / 65535.0f;
}

bool dersVar(int r, int d, int h) {
  if (h < 0 || h >= SAAT_SAYISI) return false;
  return DERS[r][d][h] == '1';
}

bool herhangiDers(int d, int h) { return dersVar(0, d, h) || dersVar(2, d, h) || dersVar(3, d, h); }

// Ders disinda kisa ziyaret (temizlik, ogrenci ugradi): 3 dk
bool ziyaret(int r, int d, int h, int mm, uint32_t tuz) {
  if (rnd(r, d, h * 7 + 1, tuz) >= 0.35f) return false;
  int bas = 5 + (int)(rnd(r, d, h * 7 + 2, tuz) * 45);
  return mm >= bas && mm < bas + 3;
}

bool dunyaDolu(int r, int d, int m, uint32_t tuz) {
  int h = m / 60, mm = m % 60;
  if (r == 1) {  // koridor: teneffuste kalabalik
    if (mm < 8 && (herhangiDers(d, h) || herhangiDers(d, h - 1))) return true;
    return ziyaret(r, d, h, mm, tuz);
  }
  if (dersVar(r, d, h)) return true;
  return ziyaret(r, d, h, mm, tuz);
}

// Hareket sensorunun gordugu: derste ogrenciler oturdugu icin her an hareket gorulmez
bool dunyaHareket(int r, int d, int m, uint32_t tuz) {
  if (!dunyaDolu(r, d, m, tuz)) return false;
  int h = m / 60, mm = m % 60;
  if (r != 1 && dersVar(r, d, h)) {
    int qBas  = 10 + (int)(rnd(r, d, h * 7 + 3, tuz) * 30);   // 6-10 dk sessiz bolum (sinav/okuma)
    int qUzun = 6 + (int)(rnd(r, d, h * 7 + 4, tuz) * 5);
    if (mm >= qBas && mm < qBas + qUzun) return false;
    return rnd(r, d, m, tuz + 100) < 0.6f;
  }
  return true;
}

float gunIsigiSim(int r, int d, int m) {
  float t = 8 + m / 60.0f;
  float gunes = sinf(3.14159265f * (t - 6) / 12);
  if (gunes < 0) gunes = 0;
  float g = gunes * (1 - 0.75f * BULUT[d]) * CEPHE[r] + (rnd(r, d, m, 500) - 0.5f) * 0.04f;
  return fminf(1.0f, fmaxf(0.0f, g));
}

float sicaklikSim(int d, int m, bool dolu) {
  return SICAK_TABAN[d] + 2.5f * m / GUN_DK + (dolu ? 1.0f : 0.0f);
}

// ================= BULANIK MANTIK =================
float ucgen(float x, float a, float b, float c) {
  if (x <= a || x >= c) return 0;
  return x < b ? (x - a) / (b - a) : (c - x) / (c - b);
}
float azalan(float x, float a, float b) { if (x <= a) return 1; if (x >= b) return 0; return (b - x) / (b - a); }
float artan(float x, float a, float b)  { if (x <= a) return 0; if (x >= b) return 1; return (x - a) / (b - a); }

// Gun isigi (0-1) -> LED parlakligi (0-255)
// Kurallar: karanlik -> tam, orta -> kisik, aydinlik -> kapali
int bulanikLed(float gun) {
  float karanlik = azalan(gun, 0.15, 0.45);
  float orta     = ucgen(gun, 0.20, 0.45, 0.70);
  float aydinlik = artan(gun, 0.50, 0.75);
  float payda = karanlik + orta + aydinlik;
  if (payda <= 0) return 0;
  return (int)((karanlik * 255 + orta * 110 + aydinlik * 0) / payda);
}

// Sicaklik (C) -> fan hizi (0-255)
// Kurallar: serin -> dur, ilik -> yavas, sicak -> hizli
int bulanikFan(float t) {
  if (isnan(t)) return 0;
  float serin = azalan(t, 25.0, 27.0);
  float ilik  = ucgen(t, 25.5, 27.5, 29.5);
  float sicak = artan(t, 28.0, 30.5);
  float payda = serin + ilik + sicak;
  if (payda <= 0) return 0;
  int v = (int)((serin * 0 + ilik * 150 + sicak * 255) / payda);
  return v < 110 ? 0 : v;   // cok dusuk hizda fan donmez
}

// ================= YAPAY ZEKA: OGRENME =================
void modelSifirla() {
  for (int r = 0; r < ODA; r++)
    for (int d = 0; d < GUN_SAYISI; d++)
      for (int h = 0; h < SAAT_SAYISI; h++) model[r][d][h] = 0.5;   // 0.5 = bilinmiyor
  egitimHafta = 0;
}

void ogren(int r, int d, int h, int hareketSayisi) {
  float gozlem = fminf(1.0f, hareketSayisi / 25.0f);
  model[r][d][h] += OGRENME_HIZI * (gozlem - model[r][d][h]);
}

// Gecmis haftalarin (farkli rastgele haftalar) verisiyle hizli egitim
void hizliEgit(int hafta) {
  for (int w = 1; w <= hafta; w++)
    for (int r = 0; r < ODA; r++)
      for (int d = 0; d < GUN_SAYISI; d++)
        for (int h = 0; h < SAAT_SAYISI; h++) {
          int say = 0;
          for (int mm = 0; mm < 60; mm++) if (dunyaHareket(r, d, h * 60 + mm, w)) say++;
          ogren(r, d, h, say);
        }
  egitimHafta += hafta;
  Serial.printf("\n>> Hizli egitim: %d hafta veri ogrenildi (toplam %d hafta)\n\n", hafta, egitimHafta);
}

// ================= SIMULASYON ADIMI (1 simule dakika) =================
int simGunNo()  { return simGun; }
int simDkGun()  { return simDakika >= GUN_DK ? GUN_DK - 1 : simDakika; }
int simSaatNo() { return simDkGun() / 60; }

void sayaclariSifirla() {
  for (int k = 0; k < KOVA; k++) { kovaWh[k] = 0; kovaBosa[k] = 0; kovaKaranlik[k] = 0; kovaDk[k] = 0; kovaTamam[k] = false; }
}

void gunuBaslat() {
  ortamSim = true;
  simDakika = 0;
  for (int r = 0; r < ODA; r++) { sonHareketDk[r] = -1000; hareketDk[r] = 0; }
  klasikFan[0] = klasikFan[1] = kuralFan[0] = kuralFan[1] = false;
  aktifKova = (kontrol == KLASIK) ? 1 : (kontrol == KURAL) ? 2 : (kontrol == BACKEND) ? 5
              : (egitimHafta == 0 ? 3 : 4);
  if (kontrol == BACKEND) {
    backendHafta = backendHaftaBaslangici();
    char zaman[24];
    zamanYaz(zaman, sizeof(zaman), backendHafta);
    Serial.printf(">> Backend haftasi: %s (gun %s)\n", backendHafta ? zaman : "alinamadi, YAPAY ZEKA devrede",
                  GUN_AD[simGun]);
  }
  kovaWh[aktifKova] = 0; kovaBosa[aktifKova] = 0; kovaKaranlik[aktifKova] = 0;
  kovaDk[aktifKova] = 0; kovaTamam[aktifKova] = false;
  simCalisiyor = true;
  sonSimAdim = millis();
  Serial.printf("\n>> %s basladi. Kontrol: %s\n\n", GUN_AD[simGun], kontrolAd());
}

void gunBitti() {
  simCalisiyor = false;
  kovaTamam[aktifKova] = true;
  egitimHafta++;                    // sistem bu gunu de gozlemledi
  hepsiKapat();
  Serial.printf("\n>> %s BITTI: %.3f Wh, bosa yanma %ld oda-dk, karanlikta kalma %ld oda-dk\n\n",
                GUN_AD[simGun], kovaWh[aktifKova], kovaBosa[aktifKova], kovaKaranlik[aktifKova]);
}

void simAdim() {
  int d = simGun, m = simDakika, h = m / 60, mm = m % 60;
  int k = aktifKova;

  if (m == 0) {                     // yeni gun
    for (int r = 0; r < ODA; r++) { sonHareketDk[r] = -1000; hareketDk[r] = 0; }
    klasikFan[0] = klasikFan[1] = false;
  }

  // 1) Dunya ve sensorler
  for (int r = 0; r < ODA; r++) {
    simDolu[r] = dunyaDolu(r, d, m, 0);
    bool har = dunyaHareket(r, d, m, 0);
    simHareket[r] = har;
    if (har) { sonHareketDk[r] = simDakika; hareketDk[r]++; }
    simGunIsigi[r] = gunIsigiSim(r, d, m);
    simSic[r] = sicaklikSim(d, m, simDolu[r]);
    // Yapay zeka: ders saatinde (tahmin yuksek) uzun bekler, bos saatte hemen sondurur
    float pr = model[r][d][h];
    int bekle = (kontrol == YZ || kontrol == BACKEND) ? (int)(2 + 13 * pr * pr + 0.5f) : KURAL_BEKLE_DK;
    simGorunen[r] = (simDakika - sonHareketDk[r]) < bekle;
  }

  // 2) Backend kontrolunde kararlari backend verir; ulasilamazsa bu adimda YAPAY ZEKA karar verir
  bool backendKarar = (kontrol == BACKEND) && backendSimAdim(d, m);
  int  yerel = (kontrol == BACKEND) ? YZ : kontrol;

  // 3) Isik kararlari
  for (int r = 0; r < ODA && !backendKarar; r++) {
    int deger;
    if (yerel == KLASIK)     deger = 255;
    else if (yerel == KURAL) deger = (simGorunen[r] && simGunIsigi[r] < KURAL_ISIK_ESIK) ? 255 : 0;
    else                     deger = simGorunen[r] ? bulanikLed(simGunIsigi[r]) : 0;
    cikisYaz(r, deger);
  }

  // 4) Fan kararlari (amfi fani -> oda 0, lab fani -> oda 3)
  const int fanOda[2] = {0, 3};
  for (int j = 0; j < 2 && !backendKarar; j++) {
    int r = fanOda[j];
    float t = simSic[r];
    int deger;
    if (yerel == KLASIK) {                     // biri acar, gun sonuna kadar acik kalir
      if (t > FAN_AC) klasikFan[j] = true;
      deger = klasikFan[j] ? 255 : 0;
    } else if (yerel == KURAL) {
      if (t > FAN_AC) kuralFan[j] = true; else if (t < FAN_KAPAT) kuralFan[j] = false;
      deger = (simGorunen[r] && kuralFan[j]) ? 255 : 0;
    } else {
      deger = simGorunen[r] ? bulanikFan(t) : 0;
    }
    cikisYaz(4 + j, deger);
  }

  // 5) Olcutler
  for (int r = 0; r < ODA; r++) {
    if (pwmDeger[r] > 0 && !simDolu[r]) kovaBosa[k]++;                                  // bos odada isik
    if (simDolu[r] && pwmDeger[r] < 60 && simGunIsigi[r] < 0.45f) kovaKaranlik[k]++;   // dolu oda karanlik
  }
  kovaDk[k]++;

  // 6) Saat sonunda ogren
  if (mm == 59) {
    for (int r = 0; r < ODA; r++) { ogren(r, d, h, hareketDk[r]); hareketDk[r] = 0; }
  }

  simDakika++;
  if (simDakika >= GUN_DK) gunBitti();
}

// ================= GERCEK SENSORLER =================
void gercekSensorOku() {
  gHareket = digitalRead(PIR) == HIGH;
  if (gHareket) { sonHareketMs = millis(); gercekHareketVar = true; }
  gIsik = isikOku();
  if (gIsik > ISIK_COK)     isikAz = false;
  else if (gIsik < ISIK_AZ) isikAz = true;
  if (millis() - sonDHT >= 2000) {
    sonDHT = millis();
    float t = dht.readTemperature();
    float h = dht.readHumidity();
    if (isnan(t) || isnan(h)) dhtHata++;
    else { sicaklik = t; nem = h; }
  }
}

void gercekKontrol() {
  unsigned long gecen = millis() - sonHareketMs;
  bool hicHareket = (sonHareketMs == 0);
  float p = model[0][simGunNo()][simSaatNo()];
  bool fanSicak = false;
  if (!isnan(sicaklik)) {
    if (sicaklik > FAN_AC) kuralFan[0] = true; else if (sicaklik < FAN_KAPAT) kuralFan[0] = false;
    fanSicak = kuralFan[0];
  }

  if (kontrol == BACKEND && backendGercek()) return;

  if (kontrol == KLASIK) {
    gGorunen = true;
    for (int r = 0; r < ODA; r++) cikisYaz(r, 255);
    for (int j = 0; j < 2; j++) cikisYaz(4 + j, fanSicak ? 255 : 0);
  } else if (kontrol == KURAL) {
    gGorunen = !hicHareket && gecen < BOS_SURE_GERCEK;
    for (int r = 0; r < ODA; r++) cikisYaz(r, (gGorunen && isikAz) ? 255 : 0);
    for (int j = 0; j < 2; j++) cikisYaz(4 + j, (gGorunen && fanSicak) ? 255 : 0);
  } else {
    unsigned long bekle = 5000 + (unsigned long)(25000 * p * p);   // ogrenilen tahmine gore
    gGorunen = !hicHareket && gecen < bekle;
    int led = gGorunen ? bulanikLed(gIsik / 4095.0f) : 0;
    int fan = gGorunen ? bulanikFan(sicaklik) : 0;
    for (int r = 0; r < ODA; r++) cikisYaz(r, led);
    for (int j = 0; j < 2; j++) cikisYaz(4 + j, fan);
  }
}

// ================= KOMUTLAR =================
void komutUygula(const String& c) {
  if (c == "klasik" || c == "kural" || c == "yz" || c == "backend") {
    kontrol = (c == "klasik") ? KLASIK : (c == "kural") ? KURAL : (c == "yz") ? YZ : BACKEND;
    if (simCalisiyor) { simCalisiyor = false; Serial.println(">> Kontrol degisti, gun durduruldu."); }
  }
  else if (c.length() == 4 && c.startsWith("gun") && c[3] >= '0' && c[3] < '0' + GUN_SAYISI) {
    if (simCalisiyor) { simCalisiyor = false; Serial.println(">> Gun degisti, simulasyon durduruldu."); }
    simGun = c[3] - '0';
    simDakika = 0;
  }
  else if (c == "sim")          ortamSim = true;
  else if (c == "gercek")       { ortamSim = false; simCalisiyor = false; }
  else if (c == "baslat")       gunuBaslat();
  else if (c == "durdur")       simCalisiyor = false;
  else if (c == "egit")         hizliEgit(3);
  else if (c == "modelsifirla") { modelSifirla(); Serial.println(">> Model sifirlandi (hicbir sey bilmiyor)"); }
  else if (c == "sayacsifirla") sayaclariSifirla();
  else return;
  Serial.printf(">> Komut: %s\n", c.c_str());
}

void seriKomut() {
  if (!Serial.available()) return;
  char c = Serial.read();
  switch (c) {
    case '1': komutUygula("klasik"); break;
    case '2': komutUygula("kural"); break;
    case '3': komutUygula("yz"); break;
    case '4': komutUygula("backend"); break;
    case 'b': komutUygula("baslat"); break;
    case 'd': komutUygula("durdur"); break;
    case 'e': komutUygula("egit"); break;
    case 'm': komutUygula("modelsifirla"); break;
    case 's': komutUygula("sayacsifirla"); break;
    case 'g': komutUygula(ortamSim ? "gercek" : "sim"); break;
    case 'p': komutUygula("gun0"); break;
    case 't': komutUygula("gun1"); break;
    case 'c': komutUygula("gun2"); break;
    case 'r': komutUygula("gun3"); break;
    case 'u': komutUygula("gun4"); break;
    case 'h':
      Serial.println("Komutlar: 1 klasik, 2 kural, 3 yapay zeka, 4 backend, b gunu baslat, d durdur,");
      Serial.println("          e hizli egit, m modeli sifirla, s sonuclari sifirla, g sim/gercek,");
      Serial.println("          p/t/c/r/u gun sec (pazartesi, sali, carsamba, persembe, cuma)");
      break;
  }
}

// ================= WEB SAYFASI =================
const char SAYFA[] = R"rawliteral(
<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Akıllı Bina – Yapay Zekâ</title>
<style>
body{font-family:system-ui,Arial,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:14px}
h1{font-size:19px;margin:0 0 10px}h2{font-size:15px;margin:18px 0 8px;color:#cbd5e1}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px}
.kart{background:#1e293b;border-radius:10px;padding:10px}
.e{font-size:12px;color:#94a3b8}.d{font-size:20px;font-weight:600;margin-top:3px}
table{width:100%;border-collapse:collapse;background:#1e293b;border-radius:10px;overflow:hidden;font-size:14px}
th,td{padding:7px 8px;text-align:left;border-bottom:1px solid #334155}th{color:#94a3b8;font-weight:500}
.btn{background:#334155;color:#e2e8f0;border:0;border-radius:8px;padding:8px 11px;margin:3px;cursor:pointer;font-size:14px}
.btn.on{background:#2563eb}
.bar{height:8px;background:#334155;border-radius:4px;overflow:hidden;margin-top:4px}.bar i{display:block;height:100%;background:#facc15}
canvas{width:100%;height:150px;background:#1e293b;border-radius:10px}
.hm td{text-align:center;font-size:12px;font-weight:600}
</style></head><body>
<h1>IoT ve Yapay Zekâ Tabanlı Akıllı Bina Enerji Yönetimi</h1>
<div class="grid">
 <div class="kart"><div class="e">Mod (anahtar)</div><div class="d" id="mod">-</div></div>
 <div class="kart"><div class="e">Kontrol</div><div class="d" id="kontrol">-</div></div>
 <div class="kart"><div class="e">Ortam</div><div class="d" id="ortam">-</div></div>
 <div class="kart"><div class="e">Simüle zaman</div><div class="d" id="zaman">-</div><div class="bar"><i id="ilerleme" style="width:0"></i></div></div>
 <div class="kart"><div class="e">Hava</div><div class="d" id="hava">-</div></div>
 <div class="kart"><div class="e">Güç (INA219)</div><div class="d" id="guc">-</div><div class="e" id="akim"></div></div>
</div>
<h2>Kontrol</h2>
<div>
 <button class="btn" data-c="klasik">Klasik</button>
 <button class="btn" data-c="kural">Kural tabanlı</button>
 <button class="btn" data-c="yz">Yapay zekâ</button>
 <button class="btn" data-c="backend">Backend</button>
 &nbsp;|&nbsp;
 <button class="btn" data-c="sim">Simülasyon</button>
 <button class="btn" data-c="gercek">Gerçek sensör</button>
 <br>
 <button class="btn" data-c="gun0">Pazartesi</button>
 <button class="btn" data-c="gun1">Salı</button>
 <button class="btn" data-c="gun2">Çarşamba</button>
 <button class="btn" data-c="gun3">Perşembe</button>
 <button class="btn" data-c="gun4">Cuma</button>
 <br>
 <button class="btn" data-c="baslat">▶ Günü başlat</button>
 <button class="btn" data-c="durdur">■ Durdur</button>
 <button class="btn" data-c="egit">Hızlı eğit (3 hafta)</button>
 <button class="btn" data-c="modelsifirla">Modeli sıfırla</button>
 <button class="btn" data-c="sayacsifirla">Sonuçları sıfırla</button>
 <a class="btn" href="/wifi" style="text-decoration:none;display:inline-block">Wi-Fi ayarı</a>
</div>
<h2>Odalar</h2>
<table><thead><tr><th>Oda</th><th>Gerçekte</th><th>Sistem görüyor</th><th>Gün ışığı</th><th>Işık</th><th>YZ tahmini</th><th>Sıcaklık</th></tr></thead><tbody id="odalar"></tbody></table>
<div class="e" id="fanlar" style="margin-top:6px"></div>
<h2>Deney sonuçları (aynı simüle gün)</h2>
<table><thead><tr><th>Kontrol</th><th>Enerji (maket)</th><th>Okul gününe karşılık</th><th>Boşa yanma</th><th>Karanlıkta kalma</th><th>Durum</th></tr></thead><tbody id="sonuc"></tbody></table>
<h2>Yapay zekânın öğrendiği doluluk (<span id="mgun"></span>)</h2>
<table class="hm"><thead id="mbas"></thead><tbody id="model"></tbody></table>
<h2>Güç (son 2 dk)</h2>
<canvas id="grafik" width="800" height="150"></canvas>
<h2>Amfi gerçek sensörleri</h2>
<div class="kart" id="sensor"></div>
<script>
const $=id=>document.getElementById(id);
const GUN=['Pazartesi','Salı','Çarşamba','Perşembe','Cuma'];
const ODA=['Amfi','Koridor','Sınıf','Lab'];
const KAD=['Manuel (butonlar)','Klasik (ışıklar gün boyu açık)','Kural tabanlı','Yapay zekâ – öğrenmeden','Yapay zekâ – öğrendikten sonra','Backend (kural motoru)'];
const HAVA=b=>b<0.3?'Güneşli':b<0.6?'Parçalı bulutlu':b<0.9?'Bulutlu':'Yağmurlu';
document.querySelectorAll('[data-c]').forEach(b=>b.onclick=()=>fetch('/komut?c='+b.dataset.c).then(guncelle));
const g=[];
function ciz(){
 const c=$('grafik'),x=c.getContext('2d'),W=c.width,H=c.height;
 x.clearRect(0,0,W,H);const m=Math.max(1,...g)*1.2;
 x.strokeStyle='#334155';x.fillStyle='#94a3b8';x.font='12px sans-serif';x.lineWidth=1;
 for(let i=0;i<=4;i++){const y=H-H*i/4;x.beginPath();x.moveTo(0,y);x.lineTo(W,y);x.stroke();x.fillText((m*i/4).toFixed(1)+' W',4,Math.max(12,y-2));}
 x.strokeStyle='#38bdf8';x.lineWidth=2;x.beginPath();
 g.forEach((v,i)=>{const px=W*i/119,py=H-H*v/m;i?x.lineTo(px,py):x.moveTo(px,py);});x.stroke();
}
function renk(p){return `rgb(${Math.round(30+215*p)},${Math.round(41+160*p)},${Math.round(59-30*p)})`;}
async function guncelle(){try{
 const d=await (await fetch('/veri')).json();
 $('mod').textContent=d.mod;
 $('kontrol').textContent={KLASIK:'Klasik',KURAL:'Kural tabanlı',YZ:'Yapay zekâ',BACKEND:'Backend'}[d.kontrol]+(d.kontrol==='BACKEND'?(d.backend.ok?' ✓':' ✗ (YZ devrede)'):'');
 $('ortam').textContent=d.ortam==='SIM'?'Simülasyon':'Gerçek sensör';
 document.querySelectorAll('[data-c]').forEach(b=>b.classList.toggle('on',
   b.dataset.c===d.kontrol.toLowerCase()||(b.dataset.c==='sim'&&d.ortam==='SIM')||(b.dataset.c==='gercek'&&d.ortam!=='SIM')||b.dataset.c==='gun'+d.gun));
 const hh=8+Math.floor(d.dk/60),mm=d.dk%60;
 $('zaman').textContent=GUN[d.gun]+' '+String(hh).padStart(2,'0')+':'+String(mm).padStart(2,'0')+(d.calisiyor?'':' ⏸');
 $('ilerleme').style.width=d.ilerleme+'%';
 $('hava').textContent=HAVA(d.bulut);
 $('guc').textContent=d.W.toFixed(2)+' W';$('akim').textContent=d.mA+' mA · '+d.V.toFixed(2)+' V';
 $('odalar').innerHTML=d.oda.map((o,i)=>`<tr><td>${ODA[i]}</td><td>${o.dolu?'dolu':'boş'}</td><td>${o.gorunen?'dolu':'boş'}</td><td>${Math.round(o.gun*100)}%</td><td>${o.isik}%<div class="bar"><i style="width:${o.isik}%"></i></div></td><td>${Math.round(o.p*100)}%</td><td>${o.sic==null?'-':o.sic.toFixed(1)+' °C'}</td></tr>`).join('');
 $('fanlar').textContent='Amfi fanı: %'+d.fan[0]+'   ·   Lab fanı: %'+d.fan[1]+'   ·   Yapay zekânın gördüğü veri: '+d.egitim+' hafta';
 $('sonuc').innerHTML=d.kova.map((k,i)=>`<tr><td>${KAD[i]}</td><td>${k.wh.toFixed(3)} Wh</td><td>${i?(k.wh*3600/d.simSaatSn).toFixed(0)+' Wh':'-'}</td><td>${i?k.bosa+' oda·dk':'-'}</td><td>${i?k.karanlik+' oda·dk':'-'}</td><td>${k.tamam?'✓ tamamlandı':(k.dk>0?'yarım':'-')}</td></tr>`).join('');
 $('mgun').textContent=GUN[d.gun];
 $('mbas').innerHTML='<tr><th>Oda</th>'+[8,9,10,11,12,13,14,15].map(h=>`<th>${h}:00</th>`).join('')+'</tr>';
 $('model').innerHTML=d.model.map((row,r)=>`<tr><td style="text-align:left">${ODA[r]}</td>`+row.map(p=>`<td style="background:${renk(p)};color:${p>0.5?'#0f172a':'#e2e8f0'}">${Math.round(p*100)}</td>`).join('')+'</tr>').join('');
 $('sensor').innerHTML=`Hareket: ${d.s.hareket?'VAR':'yok'} · Işık: ${d.s.isik} · Sıcaklık: ${d.s.sic==null?'-':d.s.sic.toFixed(1)+' °C'} · Nem: %${d.s.nem==null?'-':Math.round(d.s.nem)}`;
 g.push(d.W);if(g.length>120)g.shift();ciz();
}catch(e){}}
setInterval(guncelle,1000);guncelle();
</script></body></html>
)rawliteral";

// ================= WEB =================
String sayiVeyaNull(float x, int ondalik) { return isnan(x) ? String("null") : String(x, ondalik); }

void veriGonder() {
  int d = simGunNo(), h = simSaatNo();
  String j = "{";
  j += "\"mod\":\"";      j += otomatik ? "OTOMATIK" : "MANUEL"; j += "\",";
  j += "\"kontrol\":\"";  j += kontrolAd(); j += "\",";
  j += "\"ortam\":\"";    j += ortamSim ? "SIM" : "GERCEK"; j += "\",";
  j += "\"calisiyor\":";  j += simCalisiyor ? "true" : "false"; j += ",";
  j += "\"gun\":";        j += String(d); j += ",";
  j += "\"dk\":";         j += String(simDkGun()); j += ",";
  j += "\"ilerleme\":";   j += String(simDakika * 100.0f / GUN_DK, 1); j += ",";
  j += "\"bulut\":";      j += String(BULUT[d], 2); j += ",";
  j += "\"simSaatSn\":";  j += String(simSaatSn(), 1); j += ",";
  j += "\"backend\":{\"ok\":"; j += backendSonOk ? "true" : "false";
  j += ",\"kod\":";        j += String(backendSonKod);
  j += ",\"istek\":";      j += String(backendIstek);
  j += ",\"hata\":";       j += String(backendHata);
  j += ",\"rssi\":";      j += String(WiFi.status() == WL_CONNECTED ? WiFi.RSSI() : 0);
  j += ",\"adres\":\"";   j += backendUrl; j += "\"},";
  j += "\"mA\":";         j += String(sonAkim, 0); j += ",";
  j += "\"V\":";          j += String(sonV, 2); j += ",";
  j += "\"W\":";          j += String(sonW, 2); j += ",";
  j += "\"egitim\":";     j += String(egitimHafta); j += ",";

  j += "\"oda\":[";
  for (int r = 0; r < ODA; r++) {
    bool dolu, gor; float gun, sic;
    if (ortamSim) { dolu = simDolu[r]; gor = simGorunen[r]; gun = simGunIsigi[r]; sic = simSic[r]; }
    else          { dolu = gGorunen; gor = gGorunen; gun = gIsik / 4095.0f; sic = (r == 0) ? sicaklik : NAN; }
    if (r) j += ",";
    j += "{\"dolu\":";   j += dolu ? "true" : "false";
    j += ",\"gorunen\":"; j += gor ? "true" : "false";
    j += ",\"gun\":";    j += String(gun, 2);
    j += ",\"isik\":";   j += String(pwmDeger[r] * 100 / 255);
    j += ",\"p\":";      j += String(model[r][d][h], 2);
    j += ",\"sic\":";    j += sayiVeyaNull(sic, 1);
    j += "}";
  }
  j += "],";

  j += "\"fan\":[";  j += String(pwmDeger[4] * 100 / 255); j += ","; j += String(pwmDeger[5] * 100 / 255); j += "],";

  j += "\"kova\":[";
  for (int k = 0; k < KOVA; k++) {
    if (k) j += ",";
    j += "{\"wh\":";       j += String(kovaWh[k], 4);
    j += ",\"bosa\":";     j += String(kovaBosa[k]);
    j += ",\"karanlik\":"; j += String(kovaKaranlik[k]);
    j += ",\"dk\":";       j += String(kovaDk[k]);
    j += ",\"tamam\":";    j += kovaTamam[k] ? "true" : "false";
    j += "}";
  }
  j += "],";

  j += "\"model\":[";
  for (int r = 0; r < ODA; r++) {
    if (r) j += ",";
    j += "[";
    for (int hh = 0; hh < SAAT_SAYISI; hh++) { if (hh) j += ","; j += String(model[r][d][hh], 2); }
    j += "]";
  }
  j += "],";

  j += "\"s\":{\"hareket\":"; j += gHareket ? "true" : "false";
  j += ",\"isik\":";          j += String(gIsik);
  j += ",\"sic\":";           j += sayiVeyaNull(sicaklik, 1);
  j += ",\"nem\":";           j += sayiVeyaNull(nem, 0);
  j += "}}";
  server.send(200, "application/json", j);
}

void wifiBaslat() {
  ayar.begin("wifi", true);
  wifiAd    = ayar.getString("ad", WIFI_AD);      // panelden kaydedilen yoksa koddaki deger
  wifiSifre = ayar.getString("sifre", WIFI_SIFRE);
  backendUrl = ayar.getString("backend", "");
  cihazAnahtari = ayar.getString("anahtar", "");
  ayar.end();
  while (backendUrl.endsWith("/")) backendUrl.remove(backendUrl.length() - 1);

  if (wifiAd.length() > 0) {
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);            // modem uykusu hotspot'ta istekleri geciktirip kopariyordu
    WiFi.begin(wifiAd.c_str(), wifiSifre.c_str());
    Serial.printf("WiFi'ye baglaniyor (%s)", wifiAd.c_str());
    for (int i = 0; i < 20 && WiFi.status() != WL_CONNECTED; i++) { delay(500); Serial.print("."); }
    Serial.println();
    if (WiFi.status() == WL_CONNECTED) {
      Serial.print(">> Baglandi. Bilgisayarda tarayiciya yaz: http://");
      Serial.println(WiFi.localIP());
      Serial.println(">> Ayrica: http://akillibina.local");
      configTime(0, 0, "pool.ntp.org", "time.google.com");   // gercek sensorde backend'e UTC zaman
      Serial.printf(">> Backend: %s\n", backendUrl.length() ? backendUrl.c_str() : "(ayarlanmadi, /wifi)");
      return;
    }
    Serial.println(">> Baglanamadi, kendi agimi kuruyorum.");
  }
  WiFi.mode(WIFI_AP);
  WiFi.softAP(AP_AD, AP_SIFRE);
  Serial.printf(">> Bilgisayari '%s' agina bagla (sifre: %s), tarayiciya yaz: http://", AP_AD, AP_SIFRE);
  Serial.println(WiFi.softAPIP());
  Serial.println(">> Yeni hotspot tanitmak icin: http://192.168.4.1/wifi");
}

// ---- Wi-Fi ayar sayfasi: yeni hotspot adi/sifresi panelden girilir, kalici kaydedilir ----
const char WIFI_SAYFA[] = R"rawliteral(
<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Wi-Fi ayarı</title><style>body{font-family:system-ui,Arial,sans-serif;background:#0f172a;color:#e2e8f0;padding:20px}
input{display:block;margin:6px 0 14px;padding:9px;width:260px;border-radius:8px;border:0;font-size:15px}
button{background:#2563eb;color:#fff;border:0;border-radius:8px;padding:9px 14px;font-size:15px;cursor:pointer}a{color:#93c5fd}</style></head>
<body><h2>Wi-Fi ayarı</h2><p>Kayıtlı ağ: <b>%AD%</b></p>
<form method="POST" action="/wifikaydet">Hotspot adı (birebir aynı)<input name="ad" value="%AD%">Şifre (boş bırakılırsa eskisi kalır)<input name="sifre" type="password">
Backend adresi (ör. http://172.20.10.4:8000)<input name="backend" value="%BACKEND%">Cihaz anahtarı (INGEST_API_KEY; boş bırakılırsa eskisi kalır)<input name="anahtar" type="password">
<button>Kaydet ve yeniden başlat</button></form>
<p style="color:#94a3b8;font-size:13px">ESP32 yeniden başlar ve yeni ağa bağlanır. Bağlanamazsa 10 sn sonra AkilliBina ağını kurar, buradan tekrar deneyebilirsin.</p>
<p><a href="/">← Panele dön</a></p></body></html>
)rawliteral";

void wifiSayfa() {
  String sayfa = WIFI_SAYFA;
  sayfa.replace("%AD%", wifiAd);
  sayfa.replace("%BACKEND%", backendUrl);
  server.send(200, "text/html; charset=utf-8", sayfa);
}

void wifiKaydet() {
  if (!server.hasArg("ad")) { server.send(400, "text/plain", "ad eksik"); return; }
  ayar.begin("wifi", false);
  ayar.putString("ad", server.arg("ad"));
  if (server.arg("sifre").length() > 0) ayar.putString("sifre", server.arg("sifre"));
  ayar.putString("backend", server.arg("backend"));
  if (server.arg("anahtar").length() > 0) ayar.putString("anahtar", server.arg("anahtar"));
  ayar.end();
  server.send(200, "text/html; charset=utf-8",
              "<meta charset='utf-8'><body style='font-family:system-ui;background:#0f172a;color:#e2e8f0;padding:20px'>"
              "<h3>Kaydedildi. ESP32 yeniden başlıyor...</h3><p>Bilgisayarını da yeni hotspot'a bağla, sonra <b>akillibina.local</b> adresini aç.</p></body>");
  Serial.printf("\n>> Yeni Wi-Fi kaydedildi: %s. Yeniden baslatiliyor...\n", server.arg("ad").c_str());
  delay(1500);
  ESP.restart();
}

// Kablosuz kod yukleme (OTA): Arduino IDE -> Tools -> Port -> "akillibina" ag portu
void otaBaslat() {
  ArduinoOTA.setHostname("akillibina");   // akillibina.local adresini de bu saglar
  if (strlen(OTA_SIFRE) > 0) ArduinoOTA.setPassword(OTA_SIFRE);   // IDE yuklerken bu sifreyi sorar
  ArduinoOTA.onStart([]() { hepsiKapat(); Serial.println(">> Kablosuz yukleme basladi, yukler kapatildi"); });
  ArduinoOTA.onEnd([]() { Serial.println(">> Kablosuz yukleme bitti, yeniden baslatiliyor"); });
  ArduinoOTA.onError([](ota_error_t e) { Serial.printf(">> Kablosuz yukleme hatasi: %u\n", e); });
  ArduinoOTA.begin();
}

// ================= KURULUM =================
void setup() {
  Serial.begin(115200);
  for (int i = 0; i < N; i++) { pinMode(pin[i], OUTPUT); analogWrite(pin[i], 0); pwmDeger[i] = 0; istek[i] = false; }
  Wire.begin(21, 22);
  Wire.beginTransmission(PCF); Wire.write(0xFF); Wire.endTransmission();
  inaYaz(0x00, 0x3FFF);
  analogReadResolution(12);
  pinMode(PIR, INPUT);
  dht.begin();
  modelSifirla();
  sayaclariSifirla();
  for (int i = 0; i < N; i++) gercekHedef[i] = -1;

  wifiBaslat();
  otaBaslat();
  server.on("/", []() { server.send(200, "text/html; charset=utf-8", SAYFA); });
  server.on("/veri", veriGonder);
  server.on("/wifi", wifiSayfa);
  server.on("/wifikaydet", wifiKaydet);
  server.on("/komut", []() { komutUygula(server.arg("c")); server.send(200, "text/plain", "ok"); });
  server.begin();

  delay(500);
  oncekiPCF = pcfOku();
  sonGuc = sonYazi = millis();
  Serial.println("Hazir. Anahtar O = MANUEL, I = OTOMATIK. Komut listesi icin 'h' yaz.");
}

// ================= ANA DONGU =================
void loop() {
  ArduinoOTA.handle();
  server.handleClient();
  seriKomut();

  uint8_t p = pcfOku();
  otomatik = !(p & 0x40);                          // P6 = mod anahtari (I = otomatik)

  if (ilk || otomatik != oncekiOto) {
    Serial.printf("\n========== %s MOD ==========\n\n", otomatik ? "OTOMATIK" : "MANUEL");
    if (!otomatik) { simCalisiyor = false; for (int i = 0; i < N; i++) cikisYaz(i, istek[i] ? 255 : 0); }
    oncekiOto = otomatik; ilk = false;
  }

  // 1) Butonlar (sadece manuel modda)
  for (int i = 0; i < N; i++) {
    uint8_t m = 1 << butonBit[i];
    if (!((oncekiPCF & m) && !(p & m))) continue;
    delay(30);
    if (pcfOku() & m) continue;
    if (otomatik) { Serial.println("\n>> Otomatik modda butonlar kapali (manuel icin anahtari O yap)\n"); continue; }
    istek[i] = !istek[i];
    olcerekDegistir(i, istek[i]);
  }
  oncekiPCF = p;

  // 2) Gercek sensorler her zaman okunur
  gercekSensorOku();

  // 3) Otomatik kontrol
  if (otomatik) {
    if (ortamSim) {
      if (simCalisiyor) {
        unsigned long adim = (unsigned long)(simSaatSn() * 1000 / 60);
        int say = 0;
        while (simCalisiyor && millis() - sonSimAdim >= adim && say < 5) { simAdim(); sonSimAdim += adim; say++; }
        if (say == 5) sonSimAdim = millis();
      } else {
        hepsiKapat();
      }
    } else {
      gercekKontrol();
    }
  }

  // 4) Her saniye: guc ve enerji
  if (millis() - sonGuc >= 1000) {
    unsigned long simdi = millis();
    double dt = (simdi - sonGuc) / 3600000.0;
    sonGuc = simdi;
    float a = akim_mA(5);
    if (a < 3) a = 0;                              // INA'nin kucuk sifir hatasi
    float v = voltaj(), w = a * v / 1000;
    sonAkim = a; sonV = v; sonW = w;
    if (!otomatik) kovaWh[0] += w * dt;
    else if (ortamSim && simCalisiyor) kovaWh[aktifKova] += w * dt;
  }

  // 5) Her 2 saniyede Serial ozet
  if (millis() - sonYazi >= 2000) {
    sonYazi = millis();
    if (!otomatik) {
      Serial.printf("[MANUEL] %4.0f mA  %.2f W | Acik:", sonAkim, sonW);
      for (int i = 0; i < N; i++) if (pwmDeger[i]) Serial.printf(" %s", ad[i]);
      Serial.println();
    } else {
      int dk = simDkGun();
      Serial.printf("[%s | %s] %s %02d:%02d | %.2f W | Isik %%: %d %d %d %d | Fan %%: %d %d\n",
                    kontrolAd(),
                    ortamSim ? (simCalisiyor ? "SIM" : "SIM durdu") : "GERCEK",
                    GUN_AD[simGunNo()], 8 + dk / 60, dk % 60, sonW,
                    pwmDeger[0] * 100 / 255, pwmDeger[1] * 100 / 255, pwmDeger[2] * 100 / 255,
                    pwmDeger[3] * 100 / 255, pwmDeger[4] * 100 / 255, pwmDeger[5] * 100 / 255);
    }
  }
  delay(10);
}
