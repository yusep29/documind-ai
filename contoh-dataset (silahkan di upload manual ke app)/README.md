# YM-Payment Knowledge Base Dataset

Dataset sintetis untuk menguji DocuMind AI berbasis RAG.

## Isi paket
1. `01_ym_payment_company_profile.pdf` — profil perusahaan, layanan, definisi status, refund/reversal.
2. `02_ym_payment_qris_operational_manual.docx` — alur QRIS, investigasi timeout, kode error, checklist.
3. `03_ym_payment_incident_report.txt` — laporan insiden simulasi tanggal 10 Desember 2026.
4. `04_ym_payment_transaction_data.csv` — 200 baris transaksi sintetis.
5. `README.md` — panduan dan pertanyaan uji.

## Relasi antarfile
Insiden `INC-2026-1210-01` merujuk pada transaksi `YMP-20261210-001` sampai `YMP-20261210-030` pada CSV. Sebanyak 12 dari 30 transaksi dalam cohort tersebut memiliki error `SW-408`: 7 berstatus SUCCESS, 3 FAILED, dan 2 PENDING. Manual operasional menjelaskan arti timeout dan prosedur inquiry. Profil perusahaan mendefinisikan status, refund, dan reversal.

## Pertanyaan uji
- Apa perbedaan refund dan reversal di YM-Payment?
- Bagaimana alur normal transaksi QRIS?
- Apa penyebab insiden INC-2026-1210-01?
- Berapa transaksi cohort insiden yang mengalami SW-408?
- Dari transaksi SW-408, berapa yang SUCCESS, FAILED, dan PENDING?
- Mengapa timeout tidak otomatis berarti transaksi FAILED?
- Apa tindakan mitigasi dan pencegahan yang dilakukan?
- Jika transaksi SUCCESS tetapi pelanggan meminta pengembalian dana, prosedur apa yang relevan?

## Catatan
Seluruh perusahaan, merchant, reference ID, nominal, transaksi, dan insiden bersifat fiktif. Dataset ini hanya untuk demonstrasi dan pengujian retrieval lintas format.
