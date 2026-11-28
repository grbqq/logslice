# logslice

**Log ve Windows olaylarını (EVTX) SIEM'e beslenecek biçime çeviren CLI.**

Ham log’dan istediğin alanları seçer, zaman damgasını normalize eder, JSONL/CSV yazar.
Wazuh, Elastic, Splunk gibi sistemlere yüklemeden önce veriyi inceltmek için.

## Kurulum

```bash
pip install python-evtx    # yalnızca EVTX için gerekir
git clone https://github.com/grbqq/logslice.git
cd logslice
```

## Kullanım

```bash
# girişte hangi alanlar var?
python -m logslice.cli fields --in olay.evtx --top 15

# girdi sağlığı
python -m logslice.cli check --in olay.evtx

# alanları seç, JSONL yaz
python -m logslice.cli slice --in olay.evtx --fields Image,CommandLine,User

# CSV olarak dosyaya yaz
python -m logslice.cli slice --in olay.jsonl --fields Image,CommandLine \
    --format csv --out secilen.csv --limit 1000
```

## Desteklenen girdiler

| Uzantı | Biçim |
|---|---|
| `.evtx` | Windows olay günlüğü (python-evtx gerekir) |
| `.jsonl`, `.ndjson`, `.log`, `.txt` | her satırda bir JSON nesnesi |
| `.json` | tek nesne veya nesne dizisi |

## Zaman normalizasyonu

Her kayda `_ts` alanı eklenir (UTC, ISO 8601). Şu biçimler tanınır:

`UtcTime`, `SystemTime`, `TimeCreated`, `timestamp`, `ts`, `time`, `@timestamp`;
ISO 8601 (`Z` dahil), epoch saniye/milisaniye, `YYYY-MM-DD HH:MM:SS`, `DD/MM/YYYY`.

## Alan yolları

İç içe alanlar nokta ile düzleştirilir:

```json
{"a": {"b": 1}}  →  {"a.b": 1}
```

Alan adı verirken tam yol (`System.EventID`) veya kısa ad (`EventID`) kullanabilirsin —
kısa ad son parçaya bakar, `EventData.Image` ile `Image` ayrımını tolere eder.

## Test

```bash
python -m pytest tests/ -q      # 13 test
```

Gerçek bir EVTX ile doğrulandı:

```
kayıt       : 1
ayrıştırma h: 0
zamanı olan : 1 (100.0%)
```

## Lisans

MIT
