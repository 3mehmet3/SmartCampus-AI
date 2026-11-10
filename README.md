# SmartCampus AI

Üç farklı büyüklükte sınıfı olan bir okul binası için enerji yönetim sistemi. Proje, ders programına göre cihaz çalıştırmayı sensörle algılanan doluluğa göre çalıştırmayla karşılaştırır. Teslimde yazılım simülasyonu ve fiziksel maket hedeflenir.

## Sınıflar

| Sınıf | Alan | Cihazlar |
| --- | --- | --- |
| A-101 | 30 m² | LED aydınlatma, duvar tipi klima |
| B-201 | 55 m² | LED panel, tavan tipi klima, projeksiyon |
| C-301 | 85 m² | LED armatür grubu, salon tipi klima, akıllı tahta, havalandırma |

Alanlar, cihazlar ve elektrik güçleri rapor çalışması için örnek varsayımlardır. Maket ekipmanı seçildiğinde envanter güncellenir.

## İlk simülasyonu çalıştırma

Python 3 ile ek paket kurmadan çalışır.

```sh
python3 simulate.py
```

Simülasyon üç saatlik aynı ders aralığında boş, kısmen dolu ve tamamen dolu üç sınıfı karşılaştırır. İlk hesapta her cihazın açık olduğu süre boyunca sabit güç çektiği ve doluluk senaryosunda sınıftaki tüm cihazların doluluk süresince açık olduğu varsayılır. Hesap cihaz gücü (kW) × çalışma süresi (saat) üzerinden yapılır. Çıktılar varsayımsal enerji tahminidir.

## Planlanan mimari

- Maket, doluluk ve ortam sensörlerini okuyup LED ve fanı yerel kurallarla kontrol eder.
- Backend, ders programını, sensör kayıtlarını ve cihaz kararlarını saklar. Tüketim hesaplarını yapar.
- Panel, sınıf durumlarını ve senaryo karşılaştırmasını gösterir.
- Backend, OpenRouter üzerinden LLM'e yalnızca soruyla ilgili kayıtları gönderir. İlk demo sorusu “Ders varken klima neden açılmadı?” olur. API anahtarı backend ortam değişkeninde tutulur. LLM cihaz kontrol döngüsünün dışında çalışır.

## İlk geliştirme adımları

1. Üç sınıfın alanını, cihazlarını ve güç değerlerini ekipçe doğrula.
2. Simülasyona sıcaklık ve aydınlık eşiklerini ekle. Eksik sensör verisini boş sınıftan ayrı ele al.
3. Tek sınıfta sensör → karar → LED/fan akışını doğrula.
4. Karar kayıtları üzerinden OpenRouter destekli Türkçe soru-cevap demosunu kur.
5. Varsayımları, senaryoları ve kWh karşılaştırmasını rapora aktar.
