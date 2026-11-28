"""logslice — log ve Windows olaylarını SIEM'e beslenecek biçime çevirir.

Ham log / EVTX dosyalarından seçili alanları çıkarıp JSONL veya CSV'ye yazar.
Her kayıtta zaman damgası normalize edilir, bozuk satırlar sayılır.
"""

__version__ = "0.1.0"
