# ClubHub • Bilet yönetimi

Öğrenci **Events** ekranında bilet satın alır. **My Tickets** ekranında kendi biletlerini görür, aktif bir bileti e-posta adresiyle başka bir öğrenciye devreder veya onay vererek iptal eder. Ödeme simüle edilir. Uygulamanın geri kalanıyla uyum için ekranlar İngilizcedir.

## Yerel kurulum

PostgreSQL çalışırken proje kökünde aşağıdaki komutları kullanın. Örnek, yerel PostgreSQL hesabınızın veritabanı oluşturabildiğini varsayar. Testte PostgreSQL 18.7, Streamlit 1.69.0 ve Psycopg 3.3.11 kullanıldı.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
createdb clubhub_tickets
psql -d clubhub_tickets -v ON_ERROR_STOP=1 -f sql/schema.sql -f sql/tickets.sql -f sql/sample_test_data.sql
export database_url=postgresql:///clubhub_tickets
streamlit run app.py
```

Parola gerektiren kurulumlarda bağlantı adresini kendi hesabınıza göre ayarlayın. Mevcut veritabanında şemayı veya örnek veriyi tekrar yüklemeyin. Şema hazırsa sadece `sql/tickets.sql` yüklenir. Eski örnek verideki kontenjanlar ve devir geçmişi kendiliğinden düzelmez. Demo için boş veritabanı kullanın.

**Deneme akışı** — Sign up ile iki farklı öğrenci hesabı açın. İlk öğrenciyle oturum açıp ilk etkinliğe iki bilet alın. Birini ikinci öğrenciye gönderin, diğerini iptal edin. Account üzerinden çıkış yapıp ikinci hesapta devralınan biletin aktif olduğunu doğrulayın. Örnek kullanıcıların parola alanları yer tutucudur. Kayıtlı alıcı olarak `stu1@clubhub.local` da kullanılabilir.

## Entegrasyon

- [app.py](../../app.py) öğrenci menüsünden [bilet modülünü](../../modules/tickets.py) çağırır. İkinci kişinin `modules/events.py` dosyası eklendiğinde geçici liste kendiliğinden devreden çıkar. O dosyadaki `render_events_student()` içinde seçilen etkinlik için şu çağrıyı ekleyin.

```python
from modules.tickets import render_purchase_form
render_purchase_form(event_id)
```

- Kimlik ve rol oturumdan gelir. Sorgular parametrelidir. İptal sorgusu hem sahipliği hem aktif durumu kontrol eder. Stok ve fiyat [PostgreSQL tarafında](../../sql/tickets.sql) doğrulanır. Satış ve iptal aynı sırayla önce etkinlik sonra bilet türü satırını kilitler.
- Transferde `owner_id` değişir, bilet aktif kalır. Devir geçmişi `ticket_transfers` tablosundadır. Raporlarda geçerli katılım için aktif biletleri, satış tutarı için satın alma anındaki `unit_price` değerini kullanın. Transferi yeni satış olarak saymayın.
- Yeni örnek veride etkinlik tarihleri yükleme gününe göre belirlenir. Tam kapasiteden başlanır. On satış, bir iptal ve on devir çalıştırılır.

## Rapor kanıtları

### Kriter 8 • Otomatik bilet numarası

`tickets.id` varsayılan değerini `tickets_id_seq` dizisinden alır. Satış sorgusu kimlik göndermeden çalışır.

```sql
INSERT INTO tickets (owner_id, type_id, unit_price, status)
VALUES (%s, %s, %s, 'active') RETURNING id;
```

Tarayıcı denemesinde ilk 10 örnek biletten sonra 11 ve 12 numaralı biletler oluştu.

![11 numaralı biletin satın alınması](01-purchase.png)

### Kriter 11 • Parametreli transfer fonksiyonu

Öğrenci alıcının e-postasını girer. Python oturumdan göndereni alır. PostgreSQL bilet sahibini ve alıcıyı doğrular, devir kaydı ile sahiplik değişimini tek işlemde tamamlar.

```sql
SELECT transfer_ticket(%s, %s, (SELECT id FROM users WHERE email = %s));
```

![Transfer ve iptal formları](02-actions.png)
![Transfer sonrası gönderenin listesi](03-transfer.png)

### Kriter 12 • Satış ve iptal trigger’ları

Satışta `BEFORE INSERT` iki kontenjanı azaltır. İptalde aşağıdaki koşul aynı bilet için ikinci kez yer açılmasını engeller.

```sql
AFTER UPDATE OF status ON tickets
FOR EACH ROW WHEN (OLD.status = 'active' AND NEW.status = 'cancelled')
EXECUTE FUNCTION restore_ticket_capacity();
```

Psycopg bildirimleri işlem boyunca toplar. Başarı mesajı commit sonrasında gösterilir. Hata halinde bağlantı işlemi geri alır ve arayüz hata gösterir.

![12 numaralı biletin iptali](04-cancel.png)

### Tarayıcı denemesinin veritabanı sonucu

| Bilet | Son sahibi | Durum | Fiyat | Devir |
|---|---:|---|---:|---|
| 11 | 4 | active | 50,00 TL | 11 → 4 |
| 12 | 11 | cancelled | 50,00 TL | Yok |

Örnek veride ilk etkinlikte 57, standart türde 38 yer kalır. İki satın alma, bir transfer ve bir iptal sonrasında sorgu 56 ve 37 döndürdü.

```sql
SELECT b.id, b.owner_id, b.status, b.unit_price, h.sender_id, h.recipient_id
FROM tickets b LEFT JOIN ticket_transfers h ON h.ticket_id = b.id
WHERE b.id IN (11, 12);

SELECT e.remaining, t.remaining FROM events e
JOIN ticket_types t ON t.event_id = e.id WHERE t.id = 1;
```

## Otomatik testler

[Test dosyası](../../tests/test_tickets.py) her test için ayrı bir geçici şema oluşturur ve test sonunda kaldırır. Test hesabının şema oluşturma yetkisi gerekir.

```bash
TEST_DATABASE_URL="$database_url" python -m unittest discover -s tests -v
```

| Test grubu | Doğrulanan sonuç |
|---|---|
| Son koltuk | İki eşzamanlı bağlantıdan yalnızca biri satın aldı. |
| Uygunluk | Değişen fiyat, dolu tür, dolu etkinlik, geçmiş tarih ve yönetici hesabı engellendi. |
| Fiyat ve iptal | Satın alma fiyatı korundu. Tekrar iptal yer açmadı. İptal edilmiş bilet devredilemedi. |
| Geri alma | Trigger sonrasında zorlanan kısıt hatası bilet ve kontenjan değişikliklerini geri aldı. |
| Devir | Kendine, yöneticiye ve bulunmayan hesaba devir engellendi. Eski sahip işlem yapamadı. Yeni sahip iptal edebildi. |
