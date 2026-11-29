# logslice

**Ham logları ve Windows EVTX'i temiz JSONL/CSV'ye çevirir — istediğin alanları seç, zaman damgalarını normalize et, tarihi bir daha tahmin etme.**

[![CI](https://github.com/grbqq/logslice/actions/workflows/ci.yml/badge.svg)](https://github.com/grbqq/logslice/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%20%7C%203.11%20%7C%203.12-blue.svg)](pyproject.toml)

English: [README.md](README.md)

## Neden?

Elinde bir EVTX dosyası, bir yığın JSONL veya log dökümü var. İçinden beş alan
alıp Wazuh, Elastic ya da Splunk'a yüklemek istiyorsun. İstemediğin şeyler:

- EVTX binary bir sarmalayıcı içinde XML olduğu için `xml.etree` betiğini beşinci
  kez yazmak;
- soruşturmanın ortasında `03/04/2026`'nın bir kişide 3 Nisan, diğerinde 4 Mart
  olarak okunduğunu fark etmek;
- logda saat dilimi yok diye zaman damgalarının sessizce üç saat kayması.

`logslice` tam olarak bu işi yapan küçük, bağımlılıksız bir CLI'dır.

### Önce / sonra

| logslice olmadan | logslice ile |
|---|---|
| Her log biçimi için 40 satırlık Python betiği | `logslice slice --in olay.evtx --fields Image,CommandLine` |
| `03/04/2026` sessizce tek anlama gelir | `uyarı: 1 kayıtta belirsiz tarih (GG/AA vs AA/GG) …` |
| Saat dilimsiz damgalar sessizce UTC sayılır | `--assume-tz +03:00` belgelenmiş ve açık |

## Hızlı başlangıç

```bash
pip install .
logslice check --in olay.evtx
logslice slice --in olay.evtx --fields Image,CommandLine --format jsonl
```

`python -m logslice.cli ...` kullanımı aynen çalışmaya devam eder.

## Ne yapar

```bash
# girişte hangi alanlar var?
logslice fields --in olay.evtx --top 15

# girdi sağlığı + belirsiz tarih raporu
logslice check --in olay.evtx

# alanları seç, JSONL yaz (varsayılan stdout)
logslice slice --in olay.evtx --fields Image,CommandLine,User

# CSV olarak dosyaya yaz, sınırlı
logslice slice --in olay.jsonl --fields Image,CommandLine \
    --format csv --out secilen.csv --limit 1000
```

### Gerçek çıktı (gerçek Windows EVTX, 7 kayıt)

Gerçek bir Sysmon file-event örneğinde `logslice check`:

```
kayıt       : 7
ayrıştırma h: 0
zamanı olan : 7 (100.0%)
belirsiz tarih: 0
saat dilimi : UTC (saat dilimi yoksa)
```

`logslice slice --fields Image,TargetFilename,EventID`:

```json
{"_ts": "2026-04-08T10:58:04.850+00:00", "Image": "C:\\Users\\xodih\\Downloads\\nxc-windows-latest\\nxc.exe", "TargetFilename": "C:\\Users\\xodih\\AppData\\Local\\Temp\\_MEI121842\\nxc\\data\\keepass_trigger_module\\RestartKeePass.ps1", "EventID": "11"}
```

İkinci gerçek örnek (6 kayıt):

```
kayıt       : 6
ayrıştırma h: 0
zamanı olan : 6 (100.0%)
belirsiz tarih: 5 (DMY yorumlandı)
```

Altı gerçek kaydın beşinde belirsiz sayısal tarih vardı — uyarı teorik değil.

## Tarih belirsizliği: `--date-order dmy|mdy`

`03/04/2026` Avrupa'nın çoğunda 3 Nisan, ABD'de 4 Mart. Windows olay günlükleri
ISO 8601 kullanır ama üçüncü taraf loglar sık sık kullanmaz.

- Varsayılan **`dmy`** (gün önce) — önceki davranışla aynı.
- `--date-order mdy` ay-önce yorumlar.
- Belirsiz kayıtlar sayılır ve stderr'e yazılır:

```
uyarı: 1 kayıtta belirsiz tarih (GG/AA vs AA/GG); GG/AA varsayıldı.
       Farklıysa --date-order mdy kullanın.
```

`25/04/2026` gibi tarihler belirsiz değildir (25 ay olamaz) ve iki sırada da aynı
sonucu verir.

## Saat dilimi: `--assume-tz`

Açık ofset taşımayan zaman damgaları naive'dir. `logslice` bunları
`--assume-tz` ile etiketleyip UTC'ye çevirir.

| Bayrak | Etkisi |
|---|---|
| *(varsayılan)* | naive damgalar **UTC** kabul edilir |
| `--assume-tz UTC` | varsayılanla aynı, açıkça |
| `--assume-tz +03:00` | `10:00` → `07:00Z` |
| `--assume-tz Europe/Istanbul` | `zoneinfo` ile IANA dilimi |

`Z` veya ofset taşıyan damgalar `--assume-tz` ile **asla** kaydırılmaz.

Her kayda `_ts` alanı eklenir (UTC, ISO 8601). Tanınan biçimler:
`UtcTime`, `SystemTime`, `TimeCreated`, `timestamp`, `ts`, `time`,
`@timestamp`; ISO 8601 (`Z` dahil), epoch saniye/milisaniye,
`YYYY-MM-DD HH:MM:SS`, `DD/MM/YYYY`, `MM/DD/YYYY` (`--date-order mdy` ile).

## Desteklenen girdiler

| Uzantı | Biçim |
|---|---|
| `.evtx` | Windows olay günlüğü (`python-evtx` gerekir) |
| `.jsonl`, `.ndjson`, `.log`, `.txt` | her satırda bir JSON nesnesi |
| `.json` | tek nesne veya nesne dizisi |

Alan yolları nokta ile düzleştirilir, kısa ad son parçaya bakar:

```json
{"a": {"b": 1}}  →  {"a.b": 1}
```

Yani `EventData.Image` ve `Image` ikisi de çalışır.

## Testler

```bash
python -m pytest tests/ -q          # 30 geçti, 1 atlandı
```

Atlanan test gerçek EVTX dosyaları gerektirir; bu dosyalar **repoda
dağıtılmıyor** (üçüncü taraf korusundan geliyor, kendi lisansları var). Gerçek
log dizinini göstererek açabilirsin:

```bash
LOGSLICE_EVTX_DIR=/yol/sigma/regression_data python -m pytest tests/ -q
# 31 geçti
```

Fixture varken test **birden çok gerçek, çok kayıtlı EVTX dosyasını** doğrular:
her kayıt ayrıştırılıyor, `System` var, dosya başına en az bir zaman damgası
çıkarılıyor. Yukarıdaki 7 ve 6 kayıtlı örnekler o çalıştırmadan geldi.

Geri kalan her şey kendi kendine yeten testlerle kapsanıyor: düzleştirme, alan
arama, zaman biçimleri, epoch saniye/ms, tarih sırası, saat dilimi çözümleme,
belirsiz tarih tespiti, çok kayıtlı XML ayrıştırma ve CLI bayrakları.

## Sınırlar

- **EVTX için `python-evtx` gerekir.** Yoksa `.evtx` okunamaz (stdlib binary
  biçimi ayrıştıramaz). JSONL/CSV yolu bağımlılıksız kalır.
- **Bozuk EVTX kayıtları sessizce atlanır** ki tek bozuk kayıt tüm dosyayı
  düşürmesin. `check` yalnızca görebildiği kayıt düzeyi hatalarını raporlar;
  dosya konteynerini doğrulamaz.
- **Çok büyük CSV çıktısında akış yok** — satırlar yazmadan önce biriktirilir,
  yani bellek çıktıyla orantılı büyür.
- **Tarih sezgiselleri sezgiseldir.** `--date-order` yaygın `DD/MM` vs `MM/DD`
  çatışmasını kapsar; egzotik biçimler (iki haneli yıl, yerel ay adları)
  ayrıştırılmaz ve `_ts: null` döner.
- `--assume-tz` dosyadaki *tüm* naive damgalara uygulanır. Karışık saat dilimli
  girdiler önce bölünmelidir.
- Zaman normalizasyonu ötesinde zenginleştirme (GeoIP, kullanıcı çözümleme, ECS
  eşleme) kapsam dışıdır.

## Lisans

MIT
